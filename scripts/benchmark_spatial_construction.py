"""Compare complete photobased exterior hypotheses with fixed views and finite cuts."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from brickhouse.render_inspection import Camera, MeshObject, render_views, scene_sha256
from brickhouse.spatial_sections import section_edges
from brickhouse import spatial_stairs as stairs, spatial_terraces as terraces
from brickhouse.spatial_terrain import GroundSample, investigate_terrain, review_raster_cue
from scripts import benchmark_decomposed_massing as decomp
from scripts import benchmark_independent_house as ref
from scripts import benchmark_learned_architecture as learned
from scripts import reconstruct_constructive_house as build


VARIANTS = {
    "reference": "Référence e862db2",
    "straight": "Volée droite",
    "right-angle": "Virage à 90°",
    "right-angle-revised": "Virage : recul de la volée",
    "return": "Retour à 180°",
    "chamfer": "Retour + angle coupé",
    "ground": "Retour + rue par niveaux",
    "return-supported": "Retour : appui et sol prolongés",
}
FONT = "DejaVuSans.ttf"
INK = "#263239"
PAPER = "#f5f6f8"
TREAD_HYPOTHESES = {"straight": (12,), "right-angle": (6, 6),
                    "right-angle-revised": (6, 6), "return": (6, 6)}
TURNING_MEMBERS = ("stair-lower", "stair-upper", "stair-turn-landing", "stair-turn-support")
REVIEW_QUESTIONS = {
    "P2": "Le bord de trottoir, la bande peinte et le poteau ont-ils des orientations 3D connues ?",
    "P3": "L’extrémité visible du bois est-elle un retour orthogonal ou un pan coupé ?",
    "P4": "Le vide sombre est-il un passage continu ou une ouverture vers un espace couvert ?",
    "P5": "Les deux parapets sont-ils séparés par un palier ou appartiennent-ils à une seule volée ?",
}


@dataclass(frozen=True)
class Hypothesis:
    mesh: tuple
    runs: tuple
    landing: tuple
    deck: tuple


def xy_rect(x0,x1,y0,y1):
    return ((x0,y0),(x1,y0),(x1,y1),(x0,y1))


def position(mesh, name):
    return decomp.bounds(next(o for o in mesh if o.object_id == name))


def rectangle_for(mesh, name):
    lo, hi = position(mesh, name)
    return xy_rect(lo[0],hi[0],lo[1],hi[1]), hi[2]


def prism(dst, name, poly, low, high, color):
    # This constructor is restricted to the convex experiment variants.
    cap = [tuple((x,y,z) for x,y in (poly[0],poly[i],poly[i+1]))
           for z in (low,high) for i in range(1,len(poly)-1)]
    walls = [t for (a,b) in zip(poly,poly[1:]+poly[:1],strict=True) for t in
             build._quad((*a,low),(*b,low),(*b,high),(*a,high))]
    dst.append(MeshObject(name,tuple(cap+walls),color))


def _rail_add(dst, n, a,b,deck,rail_z):
    build._beam_between(dst,f"guardrail-rail-{n}",(*a,rail_z),(*b,rail_z),.012,build.WOOD)
    count=max(2,int(round(np.linalg.norm(np.subtract(a,b))/.033)))
    for i,t in enumerate(np.linspace(0,1,count)):
        x,y=np.asarray(a)*(1-t)+np.asarray(b)*t
        build._beam_between(dst,f"guardrail-post-{n}-{i}",(x,y,deck),(x,y,rail_z),.008,build.WOOD)


def chamfer_wood(old, poly, deck_z):
    a,b,c,d=poly
    cut = ( (a[0],a[1]+.067), (a[0]+.062,a[1]), b,c,d )
    # Keep wall-side threshold and the observed post/diagonal braces, and
    # miter deck, fascia and rail together instead of clipping the display.
    mesh=[o for o in old if not o.object_id.startswith(("timber-deck","guardrail-"))]
    prism(mesh,"timber-deck",cut,deck_z-.026,deck_z,build.WOOD)
    rail_hi=position(old,"guardrail-rail-0")[1][2]-.006
    # Outer run and front return; shared vertices on the new chamfer.
    perimeter=((d,cut[0]),(cut[0],cut[1]),(cut[1],b))
    for k,(p,q) in enumerate(perimeter):
        build._beam_between(mesh,f"timber-deck-fascia-{k}",(*p,deck_z-.027),(*q,deck_z-.027),.013,build.WOOD)
        _rail_add(mesh,k,p,q,deck_z,rail_hi)
    return tuple(mesh), cut


def terraced_street(old):
    # Two distinct traversable strips with an explicit seam. A hypothesis
    # about roadway topography, not an observed new height or grade.
    lo,hi=position(old,"terrain-street")
    x0,y0,z0=lo; x1,y1,z1=hi
    mid=y0+(y1-y0)*.43
    corner=z0+.48*(z1-z0)
    curb_tone=(132,127,116)
    out=[o for o in old if o.object_id!="terrain-street"]
    for i,(l,r,a,b) in enumerate(((y0,mid,z0,corner),(mid,y1,corner-.021,z1-.021))):
        out.append(MeshObject(f"terrain-street-{i}",build._quad((x0,l,a),(x1,l,a-.002),(x1,r,b-.002),(x0,r,b)),build.GRADE))
    out.append(MeshObject("terrain-street-seam",build._quad((x0,mid,corner-.021),(x1,mid,corner-.023),
                          (x1,mid,corner-.002),(x0,mid,corner)),curb_tone))
    return tuple(out)


def fixtures(paths):
    variants, geometry, _ = decomp.build(paths)
    original=variants["relief"]
    _, provenance=build.build(paths,"constructive",miter_landing=True,open_landing_access=True)
    s,t,e=map(tuple,provenance["geometry"]["stair"]["flight_points"])
    deck,_=rectangle_for(original,"timber-deck")
    turn0,tz=rectangle_for(original,"stair-turn-landing")
    base=Hypothesis(original,((s,t,.103,6),(t,e,.097,6)),(turn0,tz),deck)
    result={"reference":base}
    z=t[2]
    bx,by,bz=e
    # Each candidate aims at the same doorway and terrain. Stair widths and
    # tread counts remain symbolic, not converted from owner measurements.
    lateral=s[0]+.062
    # The second L is generated only when the first modeled approach is
    # blocked. Move the turn rather than cutting into the existing lintel.
    trial_radius=.042
    l_limit=trial_radius*(6+1)
    paths_by_kind={
        "straight": (((bx,by+.383,s[2]),e),None),
        "right-angle": ((s,(bx, s[1],z), (bx,s[1],z),e),
                        xy_rect(bx-.068,bx+.068,s[1]-.061,s[1]+.073)),
        "return": (((lateral,by+.046,s[2]),(lateral,by+.259,z),(bx,by+.259,z),e),
                   xy_rect(lateral-.071,bx+.071,by+.254,by+.416)),
    }
    for kind in ("straight","right-angle","right-angle-revised","return"):
        if kind=="right-angle-revised":
            audit=inspect(result["right-angle"],"right-angle")["stair"][str(trial_radius)]
            if not any(i.get("obstacle")=="portal-lintel" for i in audit["issues"]):
                continue
            ty=by+l_limit
            turn=xy_rect(bx-.068,bx+.068,ty-.061,ty+.073)
            knots=((*s[:1],ty,s[2]),(bx,ty,z),(bx,ty,z),e)
        else:
            knots,turn=paths_by_kind[kind]
        nt=TREAD_HYPOTHESES[kind]
        widths=(.097,) if len(nt)==1 else (.103,.097)
        runs=tuple((a,b,w,n) for a,b,w,n in zip(knots[0::2],knots[1::2],widths,nt,strict=True))
        mesh=[o for o in original if not o.object_id.startswith(TURNING_MEMBERS)]
        if turn:
            # A deck at the turn level only; do not model unobserved spandrels
            # or footing volumes as facts.
            prism(mesh,"stair-turn-landing-provisional",turn,z-.016,z,build.CONCRETE)
            # One visible solid parapet hypothesis on the non-access side.
            _,_,b,a=turn
            build._block(mesh,"stair-turn-landing-rear-parapet",(a[0],b[0],a[1]-.017,a[1],z,z+.079),build.CONCRETE)
        for i,(a,b,w,n) in enumerate(runs):
            build._flight(mesh,f"stair-alternative-{i}",a,b,w,n)
        result[kind]=Hypothesis(tuple(mesh),runs,(turn,z),deck)
    u=result["return"]
    wood_z=position(original,"timber-deck")[1][2]
    mm,poly=chamfer_wood(u.mesh,u.deck,wood_z)
    result["chamfer"]=Hypothesis(mm,u.runs,u.landing,poly)
    result["ground"]=Hypothesis(terraced_street(u.mesh),u.runs,u.landing,u.deck)

    # Reinspection exposes a floating turn slab and unobserved ground. Try a
    # finite supporting strip plus separate, visibly provisional ground infill.
    ul,uz=u.landing
    xmin,ymax=ul[-1]
    xmax=ul[-2][0]
    gy=position(u.mesh,"terrain-garden")[1][1]
    low=footprint_height(u.mesh,(xmin,gy))
    alt=list(u.mesh)
    crest=uz-.016
    build._block(alt,"stair-turn-support-provisional",(xmin+.018,xmax-.018,ymax-.046,ymax-.017,low,crest),build.CONCRETE)
    alt.append(MeshObject("terrain-garden-unobserved-extension",build._quad((xmin-.02,gy,low),(xmax+.02,gy,low),
               (xmax+.02,ymax+.03,low),(xmin-.02,ymax+.03,low)),(161,170,152)))
    result["return-supported"]=Hypothesis(tuple(alt),u.runs,u.landing,u.deck)
    group=("reference","straight","right-angle","right-angle-revised","return","chamfer","ground","return-supported")
    return {k:result[k] for k in group if k in result}, geometry


def footprint_height(mesh,xy):
    p=np.asarray(xy,dtype=float)
    values=[]
    for o in mesh:
        if not o.object_id.startswith("terrain-"):
            continue
        for t in o.triangles:
            a,b,c=np.array(t,dtype=float)
            mat=np.stack((b[:2]-a[:2],c[:2]-a[:2]),axis=1)
            if abs(np.linalg.det(mat))<1e-10:
                continue
            u,v=np.linalg.solve(mat,p-a[:2])
            if min(u,v,1-u-v)>=-1e-9:
                values.append(a[2]+u*(b[2]-a[2])+v*(c[2]-a[2]))
    return float(max(values)) if values else None


def inspect(item,name):
    mesh=item.mesh
    stair_args=tuple(stairs.Flight(*r) for r in item.runs)
    landing,z=item.landing
    landings=(stairs.Landing(landing,z,.016),) if landing else ()
    obstacles=[]
    for o in mesh:
        if o.object_id.startswith(("portal-","stair-turn-landing-rear-parapet")):
            lo,hi=decomp.bounds(o)
            obstacles.append(stairs.Obstacle(o.object_id,tuple(lo),tuple(hi)))
    bds=[]
    for i,(start,end,_,_) in enumerate(item.runs):
        length=float(np.linalg.norm(np.subtract(start[:2],end[:2])))
        bds.extend(stairs.Boundary(i,side,0.,length,0.,"parapet") for side in ("left","right"))
    end=item.runs[-1][1]
    arrival=(end[0],end[1]-.041,end[2])
    lower=item.runs[0][0]
    h=footprint_height(mesh,lower[:2])
    profiles={}
    for radius in (.022,.031,.042):
        m=stairs.inspect_stairs(stair_args,landings,tuple(obstacles),tuple(bds),radius=radius,
            headroom=.18,tolerance=.012,min_tread=.024,max_riser=.032,
            endpoints_connected=(abs(lower[2]-h)<=.012 if h is not None else None,None))
        arrival_clear=stairs._clear(end,arrival,obstacles,radius,.18)
        same_level=abs(position(mesh,"landing-deck")[1][2]-end[2])<.001
        m["exit_path_at_floor_level_clear"]=bool(arrival_clear and same_level)
        profiles[str(radius)]=m
    deck_z=position(mesh,"timber-deck")[1][2]
    porch_poly,porch_z=rectangle_for(mesh,"landing-deck")
    wall_x=0.
    ys=sorted({v[1] for v in item.deck})
    d=terraces.Deck("timber",item.deck,deck_z,.026,"appearance: wood")
    l=terraces.Deck("landing",porch_poly,porch_z,.043,"appearance: masonry")
    if len(item.deck)==4:
        a,b,c,g=item.deck
        rails=((g,a),(a,b))
    else:
        a,e,b,c,g=item.deck
        rails=((g,a),(a,e),(e,b))
    ps,pt=position(mesh,"timber-post-witness")
    x,y=(ps+pt)[:2]/2
    deck_audit=terraces.analyze_terrace(d,
        supports=(terraces.Support("visible-post-hypothesis",(x,y),pt[2]),),
        walls=(terraces.WallContact("facade",(wall_x,ys[0]),(wall_x,ys[-1]),-.05,.8),),
        rails=tuple(terraces.Rail(f"rail-{i}",a,b,deck_z) for i,(a,b) in enumerate(rails)),
        underside_probes=(terraces.UndersideProbe("timber-interior",(-.11,(ys[0]+ys[-1])/2),-.044),
                          terraces.UndersideProbe("occluded-rear",(-.1,ys[-1]-.02),None)),
        tolerance=.009)
    passage_x=(porch_poly[0][0]+porch_poly[1][0])/2
    passage_y=(porch_poly[0][1]+porch_poly[2][1])/2
    porch_audit=terraces.analyze_terrace(l,
        underside_probes=(terraces.UndersideProbe("open-mouth-axis",(passage_x,passage_y),-.046),),
        tolerance=.009)
    below=position(mesh,"landing-deck")[0][2]
    undercroft=[]
    for dx in (-.033,-.016,0.,.016,.033):
        for dz in (.018,.04,.063):
            sample_z=min(.001,below-.10)+dz
            x=end[0]+dx
            lower_point=(x,end[1]+.015,sample_z)
            upper_point=(x,end[1]-.041,sample_z)
            undercroft.append(stairs._clear(lower_point,upper_point,obstacles,.001,.001))
    support_parts=[]
    if landing:
        for obj in mesh:
            if not obj.object_id.startswith("stair-turn-support"):
                continue
            lo,hi=decomp.bounds(obj)
            ground=footprint_height(mesh,((lo[0]+hi[0])/2,(lo[1]+hi[1])/2))
            support_parts.append({"id":obj.object_id,"top_separation":float(z-.016-hi[2]),
                                  "foot_separation":float(lo[2]-ground) if ground is not None else None,
                                  "observed_contact":False})
    return {
        "stair":profiles,
        "lower_contact_diagnostic":{"modeled_floor":h,"foot":float(lower[2]),
                                    "in_sampled_surface":h is not None},
        "local_undercroft_crossing":{"clear":sum(undercroft),"total":len(undercroft),
                                   "scope":"fifteen small paths across the modeled mouth, not passage completeness"},

        "terrace":deck_audit,"landing":porch_audit,
        "terrace_landing":terraces.analyze_deck_joint(d,l,tolerance=.009),
        "stair_turn_support":support_parts,
        "section_plane_policy":"identical absolute coordinates across hypotheses; blue route projected",
    }


def draw_section(mesh, *, axis, level, dims=(880,480), route=()):
    width,height=dims
    im=Image.new("RGB",dims,PAPER)
    d=ImageDraw.Draw(im)
    horizontal=1-axis
    # Same world scale and origin for all variants; dashed datum is only z=0.
    xmin,xmax=(-.76,1.46) if axis==1 else (-.22,1.53)
    xform=lambda q:(28+(q[horizontal]-xmin)/(xmax-xmin)*(width-56),height-62-q[2]*335)
    y0=xform((0,0,0))[1]
    for x in range(28,width-28,16):
        d.line((x,y0,x+6,y0),fill="#cad2d5",width=1)
    cuts=section_edges(mesh,axis=axis,level=level)
    for edge in cuts:
        tone=tuple(int(c*.65) for c in edge.rgb)
        d.line((xform(edge.a),xform(edge.b)),fill=tone,width=3)
    # The route is a projection for explanation, not evidence that these
    # ends lie on the exact section plane.
    for a,b,_,_ in route:
        d.line((xform(a),xform(b)),fill="#4b9ea5",width=2)
    d.text((24,height-30),f"Coupe {'X' if axis==0 else 'Y'} = {level:.2f}  ·  bleu : parcours projeté",
           font=ImageFont.truetype(FONT,21),fill=INK)
    return im,len(cuts)


def view_image(frame):
    return Image.open(BytesIO(frame.image_png)).convert("RGB")


def review_board(variants, out):
    """Fixed top/perspective views of whole scenes and two exact vertical cuts."""
    across=2
    selected=tuple(variants)
    card=(880,480)
    for page in range(0,len(selected),across):
        group=selected[page:page+across]
        board=Image.new("RGB",(880*len(group),1980),PAPER)
        d=ImageDraw.Draw(board)
        d.text((20,12),"BOLDÜNGO   ·   Escaliers, terrasse et terrain",font=ImageFont.truetype(FONT,32),fill=INK)
        for col,name in enumerate(group):
            item=variants[name]
            cameras=(
                Camera("jardin",( -1.6,3.54,.99),(.23,.60,.39),1.85,focal_px=1020),
                Camera("plan",(.23,.58,5),(.23,.58,0),2.95,up=(0,1,0)),
            )
            frames=render_views(item.mesh,cameras,width=card[0],height=card[1])
            sha=scene_sha256(item.mesh)
            if any(f.scene_sha256 != sha for f in frames):
                raise ValueError("Views do not share the same scene")
            d.text((col*880+20,61),VARIANTS[name],font=ImageFont.truetype(FONT,26),fill=INK)
            for i,f in enumerate(frames):
                board.paste(view_image(f),(col*880,95+i*480))
            for i,(axis,level) in enumerate(((0,-.158),(1,1.060))):
                cut,_=draw_section(item.mesh,axis=axis,level=level,dims=(880,432),route=item.runs)
                board.paste(cut,(col*880,1060+i*432))
        board.save(out/f"spatial-review-{page//across+1}.webp",quality=92)


def _forbid_owner_data(photo_root):
    root=ref.PHOTOS.resolve()
    allowed={str(p.resolve()) for p in photo_root.glob("??-original.jpg")}
    def audit(event,args):
        if event != "open" or isinstance(args[0],int):
            return
        path=Path(args[0]).resolve()
        if path.is_relative_to(root) and str(path) not in allowed:
            raise PermissionError("Autonomous experiment cannot open benchmark sidecars")
    sys.addaudithook(audit)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,default=ref.PHOTOS)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="boldungo-photo-only-") as tmp:
        isolated=Path(tmp)
        for i in range(1,6):
            name=f"{i:02d}-original.jpg"
            shutil.copyfile(args.photos/name,isolated/name)
        _forbid_owner_data(isolated)
        paths=ref.validate_photos(isolated)
        options, geometry=fixtures(paths)
        review_board(options,args.output)
        rows={}
        for name,item in options.items():
            rows[name]={"scene_sha256":scene_sha256(item.mesh),
                        "aperture_only_control":learned.probe_access(item.mesh,geometry["arrival"]),
                        "inspection":inspect(item,name),
                        "appearance":ref.proxy_scores(item.mesh,args.output,name)[0],
                        "section_edge_counts":{str(axis):len(section_edges(item.mesh,axis=axis,level=level))
                                             for axis,level in ((0,-.158),(1,1.060))}}
        # No common gravity/street datum spans P2 and garden in the available
        # reconstruction. Record roles without fabricating XYZ or using a
        # color stripe / pole as a ruler.
        roles=("curb","sidewalk","threshold","paint","plinth","pole")
        local=investigate_terrain(tuple(GroundSample(None,"P2",role=role) for role in roles),())
        local["raster_direction_examples_without_vanishing_frame"]=[
            review_raster_cue((27,779),(384,601),"curb"),
            review_raster_cue((127,466),(349,499),"paint"),
            review_raster_cue((362,83),(362,589),"pole")]
        ref.write_json(args.output/"report.json",{"variants":rows,"street_photo_inquiry":local,
                      "architecture_promoted":False,
                      "owner_data_input":"copy of five SHA-verified images, no JSON sidecars",
                      "lego_changed":False})


if __name__=="__main__":
    main()
