"""Generate and inspect photo-only alternatives for the same exterior work."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from io import BytesIO
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from brickhouse import constructive_assembly as ca, spatial_stairs as st
from brickhouse.constructive_stairs import local_l_repairs
from brickhouse.render_inspection import Camera, MeshObject, render_views, scene_sha256
from brickhouse.spatial_sections import section_edges
from scripts import benchmark_spatial_construction as old


RISE_LIMIT=.032
RADII=(.022,.031,.042)
PAPER="#f5f6f8"
INK="#263239"
FONT="DejaVuSans.ttf"
PREVIOUS=old.build
LABELS={
    "prior-L":"L précédent",
    "repaired-L":"L : palier et marches réorganisés",
    "piers":"L : dalle sur appuis ponctuels",
    "masonry":"L : flanc maçonné sur sol",
    "prior-U":"U : variante précédente",
    "filled-control":"Contrôle négatif : vide bouché",
}


@dataclass(frozen=True)
class Variant:
    mesh: tuple
    runs: tuple
    turn: tuple


def _bounds(mesh,name):
    a,b=old.position(mesh,name)
    return tuple(map(float,a)),tuple(map(float,b))


def _box_members(mesh,prefix):
    return [(o.object_id,*_bounds(mesh,o.object_id)) for o in mesh if o.object_id.startswith(prefix)]


def _portal_obstacles(mesh):
    return tuple(st.Obstacle(name,a,b) for name,a,b in _box_members(mesh,"portal-"))


def _guard_wall(mesh,name,a,b,z0,z1,*,thick=.010):
    PREVIOUS._beam_between(mesh,name,(*a,z0+.041),(*b,z1+.041),thick,PREVIOUS.CONCRETE)
    mesh.append(MeshObject(name+"-skin",PREVIOUS._quad((*a,z0),(*b,z1),(*b,z1+.079),(*a,z0+.079)),
                           PREVIOUS.CONCRETE))


def _lower_masonry(mesh,flight,ground_ref):
    a,b=flight.start,flight.end
    y=a[1]+flight.width/2
    for i in range(flight.steps):
        xa=a[0]+(b[0]-a[0])*i/flight.steps
        xb=a[0]+(b[0]-a[0])*(i+1)/flight.steps
        za=a[2]+(b[2]-a[2])*i/flight.steps
        zb=a[2]+(b[2]-a[2])*(i+1)/flight.steps
        # The cheek follows the underside of the actual sloped parapet. It
        # remains a side wall: do not fill under the stair or the portal.
        ga=old.footprint_height(ground_ref,(xa,y))
        gb=old.footprint_height(ground_ref,(xb,y))
        if ga is None or gb is None:
            raise ValueError("Masonry proposal requires a modeled ground beneath the cheek")
        if min(za-ga,zb-gb)<-1e-8:
            raise ValueError("Masonry would descend into modeled ground")
        ga,gb=min(ga,za-1e-6),min(gb,zb-1e-6)
        o=[]
        for yy in (y,y+.014):
            o.extend(PREVIOUS._quad((xa,yy,ga),(xb,yy,gb),(xb,yy,zb),(xa,yy,za)))
        o.extend(PREVIOUS._quad((xa,y,za),(xb,y,zb),(xb,y+.014,zb),(xa,y+.014,za)))
        o.extend(PREVIOUS._quad((xa,y,ga),(xa,y,za),(xa,y+.014,za),(xa,y+.014,ga)))
        o.extend(PREVIOUS._quad((xb,y,gb),(xb,y+.014,gb),(xb,y+.014,zb),(xb,y,zb)))
        mesh.append(MeshObject(f"ouvrage-cheek-{i}",tuple(o),PREVIOUS.CONCRETE))
        # Add an inside piece under the tread, which supplies a real bearing
        # patch rather than inferring a load path from the exterior cheek.
        roof=zb-.008
        top_ground=max(ga,gb)
        if roof>top_ground+.004:
            PREVIOUS._block(mesh,f"ouvrage-web-bearing-{i}",(xa,xb,y-.016,y+.004,
                            top_ground,roof),PREVIOUS.CONCRETE)


def _rebuild(reference,repair):
    mesh=[o for o in reference.mesh if not o.object_id.startswith(("stair-","ouvrage-"))]
    for i,f in enumerate((repair.lower,repair.upper)):
        PREVIOUS._flight(mesh,f"ouvrage-flight-{i}",f.start,f.end,f.width,f.steps)
        a,b=np.array(f.start),np.array(f.end)
        for j in range(f.steps):
            p=a+(b-a)*j/f.steps
            q=a+(b-a)*(j+1)/f.steps
            x0,x1=sorted((p[0],q[0]))
            y0,y1=sorted((p[1],q[1]))
            if i==0:
                y0,y1=y0-f.width/2,y1+f.width/2
            else:
                x0,x1=x0-f.width/2,x1+f.width/2
            PREVIOUS._block(mesh,f"ouvrage-tread-{i}-{j}",
                            (x0,x1,y0,y1,q[2]-.008,q[2]),PREVIOUS.CONCRETE)
    x,y,z=repair.lower.end
    # Solid landing follows the proposed envelope. Extend the railing on the
    # side opposite each arrival; keep the incoming and outgoing spans open.
    p=repair.turn.polygon
    old.prism(mesh,"ouvrage-turn",p,z-.016,z,PREVIOUS.CONCRETE)
    a=(x,y+repair.lower.width/2)
    b=(p[2][0],a[1])
    c=(b[0],p[1][1])
    d=(x+repair.upper.width/2,c[1])
    # Cast the outer guard as a welded skin; terminals of each segment are
    # shared exactly. Diagonal intrusions into the walking path are forbidden.
    upper=repair.upper
    dz=(upper.end[2]-z)*(d[1]-y)/(upper.end[1]-y)
    for i,(f,g,z0,z1) in enumerate(((a,b,z,z),(b,c,z,z),(c,d,z,z+dz))):
        if np.linalg.norm(np.subtract(f,g))>1.e-6:
            _guard_wall(mesh,f"ouvrage-guard-{i}",f,g,z0,z1)
    return tuple(mesh)


def _guard_evidence(variant):
    runs=tuple(o for o in variant.mesh if o.object_id.startswith("ouvrage-guard-") and o.object_id.endswith("-skin"))
    if not runs:
        return {"status":"not_checked_on_legacy_detail"}
    ends=[]
    for o in runs:
        a,b=o.triangles[0][:2]
        ends.append((np.asarray(a),np.asarray(b)))
    gaps=[float(np.linalg.norm(a[1]-b[0])) for a,b in zip(ends,ends[1:])]
    # Known flight profiles are straight centerlines with an authored lateral
    # edge, not photographic evidence that any guard attaches to the house.
    f,g=variant.runs
    q=ends[-1][1]
    expected=np.array((g.start[0]+g.width/2,q[1],
              g.start[2]+(q[1]-g.start[1])/(g.end[1]-g.start[1])*(g.end[2]-g.start[2])))
    start=np.array((f.end[0],f.end[1]+f.width/2,f.end[2]))
    return {"status":"modeled_outer_guard_path",
            "internal_seam_gaps":gaps,
            "lower_end_gap":float(np.linalg.norm(ends[0][0]-start)),
            "upper_end_gap":float(np.linalg.norm(q-expected)),
            "contact_with_facade":"not established; do not extend a guard to meet the wall by styling",
            "outer_guard_axis_distance_to_nominal_facade":float(-max(p[0] for pair in ends for p in pair)),
            "scope":"Exterior chain only. The opposite side and actual fixings are not verified."}


def _posts(mesh, repair, ground_ref):
    a,b=repair.lower.start,repair.lower.end
    for i,j in enumerate((.33,.68)):
        x=a[0]+(b[0]-a[0])*j
        y=a[1]+.021
        h=old.footprint_height(ground_ref,(x,y))
        z=a[2]+(b[2]-a[2])*np.ceil(j*repair.lower.steps)/repair.lower.steps-.008
        PREVIOUS._block(mesh,f"ouvrage-pier-{i}",(x-.009,x+.009,y-.009,y+.009,h,z),PREVIOUS.CONCRETE)


def _pad_support(mesh,repair,ground_ref):
    x,y,z=repair.lower.end
    y+=.029
    ground=old.footprint_height(ground_ref,(x,y))
    PREVIOUS._block(mesh,"ouvrage-turn-pier",(x-.017,x+.017,y-.014,y+.014,ground,z-.016),
                    PREVIOUS.CONCRETE)


def _mouth(mesh):
    left,_=_bounds(mesh,"portal-side-return")
    _,right=_bounds(mesh,"portal-wall-jamb")
    low,high=_bounds(mesh,"portal-lintel")
    # Use the known portal mouth only, never infer a complete passage.
    return ((left[0]+.03, low[1]-.02, low[2]-.11),
            (right[0]-.048, high[1]+.02, low[2]-.007))


def _void_fill(mesh):
    a,b=_mouth(mesh)
    PREVIOUS._block(mesh,"ouvrage-negative-fill",(a[0],b[0],a[1],b[1],a[2],b[2]),PREVIOUS.CONCRETE)


def _constructive_inventory(variant, *, repair=None):
    """Use only exact occupied box witnesses or marked inscribed parts."""
    members=[]
    known={"portal-lintel":"lintel","portal-side-return":"wall","portal-wall-jamb":"pier",
           "landing-deck":"landing","ouvrage-turn-pier":"pier","ouvrage-negative-fill":"fill"}
    for o in variant.mesh:
        name=o.object_id
        if name in known or name.startswith(("ouvrage-pier-","ouvrage-web-bearing-","ouvrage-tread-")):
            a,b=_bounds(variant.mesh,name)
            role=known.get(name,"masonry_web" if name.startswith("ouvrage-web-bearing-") else
                           "stair_flight" if name.startswith("ouvrage-tread-") else "pier")
            members.append(ca.Member(name,role,a,b,"masonry_like"))
    interfaces=[]
    ground_ids=[]
    assemblies=[]
    boxes={m.id:m for m in members}
    if repair:
        p=repair.turn.polygon
        z=repair.turn.z
        a,b=(*p[0],z-.016),(*p[2],z)
        members.append(ca.Member("ouvrage-turn","landing",a,b,"masonry_like"))
        # Candidate load paths with explicit adjacent ground samples. These
        # small prisms approximate only the terrain at the pier foot.
        for m in tuple(members):
            if m.id.startswith(("ouvrage-turn-pier","ouvrage-pier-","ouvrage-web-bearing-")):
                gid="grade-under-"+m.id
                members.append(ca.Member(gid,"ground",(m.lo[0],m.lo[1],m.lo[2]-.016),
                                         (m.hi[0],m.hi[1],m.lo[2]),None))
                ground_ids.append(gid)
                interfaces.append(ca.Interface(m.id,gid,"bear"))
                if not m.id.startswith("ouvrage-turn-pier"):
                    for t in (p for p in members if p.id.startswith("ouvrage-tread-0-")):
                        if min(t.hi[0],m.hi[0])-max(t.lo[0],m.lo[0])>.005 and abs(t.lo[2]-m.hi[2])<1e-8:
                            interfaces.append(ca.Interface(t.id,m.id,"bear"))
        if "ouvrage-turn-pier" in boxes:
            interfaces.append(ca.Interface("ouvrage-turn","ouvrage-turn-pier","bear"))
        carriers=("ouvrage-turn-pier",) if "ouvrage-turn-pier" in boxes else ()
        assemblies.append(ca.StairAssembly("turn-only",("ouvrage-turn",),carriers))
        treads=tuple(m.id for m in members if m.id.startswith("ouvrage-tread-0-"))
        assemblies.append(ca.StairAssembly("individual-lower-tread-witnesses",treads))
    interfaces.extend((ca.Interface("portal-lintel","portal-wall-jamb","side"),
                       ca.Interface("portal-lintel","portal-side-return","side")))
    a,b=_mouth(variant.mesh)
    return ca.inspect_assembly(members,interfaces=interfaces,grounds=ground_ids,assemblies=assemblies,
                               voids=(ca.ReservedVoid("visible-mouth",a,b),),tolerance=.005)


def _local_photo_review(paths):
    # Raster witnesses intentionally remote from owner markups. We do not
    # convert gray or white into a proof of masonry or a selected structure.
    marks={
        3: {"lower-cheek":(.115,.64,.19,.85),"under-timber":(.50,.68,.62,.79)},
        4: {"covered-mouth":(.36,.57,.53,.74),"portal-face":(.60,.54,.73,.68)},
        5: {"lower-cheek":(.13,.62,.47,.77),"covered-mouth":(.61,.60,.78,.72)},
    }
    out={}
    for i,rs in marks.items():
        with Image.open(paths[i]) as im:
            im=ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1440,1440))
            rgb=np.asarray(im)
        h,w=rgb.shape[:2]
        out[f"P{i}"]={}
        for name,(a,b,c,d) in rs.items():
            raw=rgb[round(b*h):round(d*h),round(a*w):round(c*w)]
            gray=cv.cvtColor(raw,cv.COLOR_RGB2GRAY)
            yy=cv.cvtColor(raw,cv.COLOR_RGB2LAB)[:,:,1:].astype(float)-128
            # A dark void can be a shadow/occlusion rather than empty space.
            out[f"P{i}"][name]={
                "median_lightness_8bit":float(np.median(gray)),
                "relative_mid50_lightness_8bit":float(np.subtract(*np.percentile(gray,[75,25]))),
                "median_chroma_8bit":float(np.median(np.linalg.norm(yy,axis=2))),
                "screened_as":"visible region, possible occlusion and illumination effects",
            }
    return out


def _route(v,obstacles):
    pad,z=v.turn
    return tuple(st.inspect_stairs(v.runs,(st.Landing(pad,z),),obstacles,radius=r,
                 headroom=.18,tolerance=.012,min_tread=.024,max_riser=RISE_LIMIT,
                 endpoints_connected=(None,None)) for r in RADII)


def build_variants(paths):
    sources, _=old.fixtures(paths)
    l=sources["right-angle"]
    a,b=tuple(st.Flight(*r) for r in l.runs)
    old_l=Variant(l.mesh,(a,b),l.landing)
    u=sources["return-supported"]
    variants={"prior-L":old_l,"prior-U":Variant(u.mesh,tuple(st.Flight(*r) for r in u.runs),u.landing)}
    ground=lambda p: old.footprint_height(l.mesh,p)
    top=_bounds(l.mesh,"terrain-garden")[1][1]
    obst=_portal_obstacles(l.mesh)
    y_grid=np.linspace(a.end[1],top-.055,12)
    z_grid=np.linspace(a.end[2],b.end[2]-.052,23)
    counts=tuple((n,m) for n in range(5,11) for m in range(2,7))
    base_options=dict(ground_at=ground,obstacles=obst,body_radii=RADII,headroom=.18,
                      tread_min=.024,riser_max=RISE_LIMIT,pad_half_size=.053,tolerance=.012)
    strategies={
        "counts_only": ((a.end[1],),(a.end[2],),counts),
        "position_only": (y_grid,(a.end[2],),((a.steps,b.steps),)),
        "level_only": ((a.end[1],),z_grid,((a.steps,b.steps),)),
        "position_and_level_fixed_counts": (y_grid,z_grid,((a.steps,b.steps),)),
        "joint":(y_grid,z_grid,counts),
    }
    results={name:local_l_repairs(a,b,approach_positions=y,turning_levels=z,tread_counts=n,**base_options)
             for name,(y,z,n) in strategies.items()}
    ranked=results["joint"]
    if not ranked or not all(ranked[0].profile_collision_free):
        raise ValueError("No provisional L repair behind the fixed exit")
    pick=ranked[0]
    common=_rebuild(old_l,pick)
    runs=(pick.lower,pick.upper)
    turn=(pick.turn.polygon,pick.turn.z)
    variants["repaired-L"]=Variant(common,runs,turn)
    piers=list(common)
    _posts(piers,pick,l.mesh)
    _pad_support(piers,pick,l.mesh)
    variants["piers"]=Variant(tuple(piers),runs,turn)
    mason=list(common)
    _lower_masonry(mason,pick.lower,l.mesh)
    _pad_support(mason,pick,l.mesh)
    variants["masonry"]=Variant(tuple(mason),runs,turn)
    negative=list(mason)
    _void_fill(negative)
    variants["filled-control"]=Variant(tuple(negative),runs,turn)
    return variants,pick,results


def _close_section(mesh,level):
    # Cut the support cheek itself. All variants share the same world plane.
    im=Image.new("RGB",(900,390),PAPER)
    d=ImageDraw.Draw(im)
    transform=lambda p:(50+(p[0]+.65)*1150,302-p[2]*690)
    for edge in section_edges(mesh,axis=1,level=level):
        d.line((transform(edge.a),transform(edge.b)),fill=tuple(int(c*.65) for c in edge.rgb),width=4)
    d.text((24,338),"Coupe transversale du flanc et du palier",font=ImageFont.truetype(FONT,23),fill=INK)
    return im


def render_board(variants,path,choice):
    garden=Camera("jardin",(-2.25,3.22,1.08),(.22,.62,.44),1.85,focal_px=815)
    top=Camera("dessus",(.23,.59,5),(.23,.59,0),1.83,up=(0,1,0))
    eye=Camera("sol",(-.88,2.02,.18),(-.28,1.13,.17),1.85,focal_px=650)
    close=Camera("raccord",(-.73,1.84,.77),(-.33,1.17,.145),1.85,focal_px=625)
    mouth=Camera("sous-le-palier",(-.19,1.40,.10),(-.159,1.04,.118),.42,focal_px=425)
    sections_y=choice.lower.end[1]+choice.lower.width/2+.006
    full=[]
    for idx,group in enumerate((("prior-L","repaired-L"),("piers","masonry"),("prior-U","filled-control")),1):
        board=Image.new("RGB",(1800,2240),PAPER)
        d=ImageDraw.Draw(board)
        d.text((25,14),"BOLDÜNGO   ·   Escalier, soubassement et passage",font=ImageFont.truetype(FONT,34),fill=INK)
        for column,name in enumerate(group):
            v=variants[name]
            x=column*900
            d.text((x+25,68),LABELS[name],font=ImageFont.truetype(FONT,26),fill=INK)
            cameras=(garden,top,eye,close,mouth)
            frames=render_views(v.mesh,cameras,width=900,height=346)
            if any(f.scene_sha256!=scene_sha256(v.mesh) for f in frames):
                raise ValueError("Mixed incompatible scenes")
            for j,(f,label) in enumerate(zip(frames,("Perspective","Dessus","Au niveau du sol","Gros plan","Ouverture sous le palier"),strict=True)):
                y=103+j*345
                board.paste(Image.open(BytesIO(f.image_png)).convert("RGB"),(x,y))
                d.text((x+25,y+9),label,font=ImageFont.truetype(FONT,19),fill=INK)
            board.paste(_close_section(v.mesh,sections_y),(x,1828))
        im=path/f"ouvrage-{idx}.webp"
        board.save(im,quality=91)
        full.append(board)
    full[0].save(path/"BOLDUNGO-ouvrage-et-raccordements.pdf",save_all=True,append_images=full[1:],
                 resolution=156,quality=95)


def run(photos,output):
    output.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="ouvrage-photos-only-") as tmp:
        isolated=Path(tmp)
        for i in range(1,6):
            name=f"{i:02d}-original.jpg"
            shutil.copyfile(photos/name,isolated/name)
        old._forbid_owner_data(isolated)
        paths=old.ref.validate_photos(isolated)
        variations,pick,exam=build_variants(paths)
        render_board(variations,output,pick)
        audits={}
        for name,v in variations.items():
            obs=list(_portal_obstacles(v.mesh))
            if name=="filled-control":
                obs.append(st.Obstacle("added-fill",*_mouth(v.mesh)))
            raw=_route(v,tuple(obs))
            audits[name]={
                "scene":scene_sha256(v.mesh),
                "guard_chain":_guard_evidence(v),
                "constructive":_constructive_inventory(v,repair=pick if name not in ("prior-L","prior-U") else None),
                "stairs":[{"status":q["status"],"issues":q["issues"]} for q in raw],
                "photo_proxies":old.ref.proxy_scores(v.mesh,output,name)[0],
            }
        result={
            "variations":audits,
            "photo_review":_local_photo_review(paths),
            "repair":asdict(pick),
            "strategy_comparison":{k:{"surviving_bounds_candidates":len(v),
                "clear_all_three":sum(all(i.profile_collision_free) for i in v),
                "clear_all_three_within_modeled_pad":sum(all(i.profile_collision_free) and i.pad_corners_over_modeled_ground==4 for i in v)}
                for k,v in exam.items()},
            "gates":{"promoted":False,"owner_sidecars_used":0,"lego_changed":False,
                     "floor_sources":"Modeled garden shape, not independent proof of terrain.",
                     "circulation_sources":"Local stair path and portal solids; unmodeled extensions explicitly unknown.",
                     "view_sources":"Five isolated frozen originals plus fixed pre-existing P1/P3 approximate projections."},
        }
        old.ref.write_json(output/"ouvrage-results.json",result)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos",type=Path,default=old.ref.PHOTOS)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    run(a.photos,a.output)


if __name__=="__main__":
    main()
