"""Finite timber assemblies with held photographic witness segments.

The platform, bearing beam, post and haunches are distinct solid members.
The beam under the deck and ground level are constructive hypotheses, not
observed joints or statements about load capacity. No owner data enters.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from brickhouse.constructive_assembly import Interface, Member, StairAssembly, inspect_assembly
from brickhouse.render_inspection import Camera, MeshObject, render_views, scene_sha256
from brickhouse.spatial_sections import section_edges
from scripts.benchmark_independent_house import PHOTOS, validate_photos, write_json
from scripts.benchmark_independent_timber_module import (
    RASTER3, RASTER4, TimberSpec, _quad, build_timber, outline,
)
from scripts.benchmark_surface_timber import (
    P3, P4, P5, CONFIGS, _detect, _link, angle_delta, held_face_check,
    line_intersection, trace_corridor,
)


@dataclass(frozen=True)
class Layout:
    name: str
    deck: TimberSpec
    gap: float = 0.
    arms_width: float = .026


def _inside(xy, bounds):
    return cv.pointPolygonTest(np.asarray(bounds, np.float32), tuple(map(float, xy)), False) >= 0.


def _box_mesh(member, color):
    x,y,z = member.lo
    X,Y,Z = member.hi
    b = ((x,y,z),(X,y,z),(X,Y,z),(x,Y,z))
    t = ((x,y,Z),(X,y,Z),(X,Y,Z),(x,Y,Z))
    triangles = list(_quad(*b[::-1])) + list(_quad(*t))
    for k in range(4):
        n = (k+1)%4
        triangles.extend(_quad(b[k],b[n],t[n],t[k]))
    return MeshObject(member.id,tuple(triangles),color)


def _brace_prism(name, foot, head, half_y, thickness):
    """Prism with vertical post end and horizontal beam end, not point joints."""
    x,y,z=foot
    X,Y,Z=head
    sign = np.sign(X-x)
    if abs(X-x)<=thickness or Z-z<=thickness or y!=Y:
        raise ValueError("Degenerate haunch")
    section=((x,z-thickness/2),(X+sign*thickness/2,Z),
             (X-sign*thickness/2,Z),(x,z+thickness/2))
    b=tuple((u,y-half_y,v) for u,v in section)
    t=tuple((u,y+half_y,v) for u,v in section)
    triangles=list(_quad(*b[::-1]))+list(_quad(*t))
    for k in range(4):
        n=(k+1)%4
        triangles.extend(_quad(b[k],b[n],t[n],t[k]))
    return MeshObject(name,tuple(triangles),(111,77,51))


def assemble(layout):
    s=layout.deck
    corners=outline(s)
    if not 0<=layout.gap<.15 or not .007<=layout.arms_width<=.045:
        raise ValueError("Invalid joint allowance")
    x,y=s.post_x,s.depth*s.post_depth
    # Finite beam region, tested at all four corners rather than a slab bbox.
    soffit=s.height-s.deck_thickness
    fascia_width=.036
    ends=(.057,min(.947,1-s.bevel_x*.65))
    beam=Member("bearing-beam","beam",(ends[0],y-fascia_width/2,soffit-.035),
                (ends[1],y+fascia_width/2,soffit),"wood")
    if not all(_inside((i,j),corners) for i in ends for j in (beam.lo[1],beam.hi[1])):
        raise ValueError("Bearing beam footprint breaches the deck polygon")
    # Use only the exact beam-footprint prism inside the deck for face-contact test.
    core=Member("deck-bearing-patch","deck",(*beam.lo[:2],soffit),
                (*beam.hi[:2],s.height),"wood")
    post=Member("post","pier",(x-.019,y-.019,0.),(x+.019,y+.019,beam.lo[2]-layout.gap),"wood")
    ground=Member("ground-datum","ground",(x-.065,y-.065,-.022),(x+.065,y+.065,0.))
    base=inspect_assembly((core,beam,post,ground),
        interfaces=(Interface(core.id,beam.id,"bear"),Interface(beam.id,post.id,"bear"),
                    Interface(post.id,ground.id,"bear")),
        grounds=(ground.id,),assemblies=(StairAssembly("timber-bearing",(core.id,)),),tolerance=.002)
    parts=[m for m in build_timber(s) if not (
        m.object_id in {"timber-module-load-line","timber-module-post"}
        or m.object_id.startswith("timber-module-Y-arm"))]
    parts.extend((_box_mesh(beam,(100,72,48)),_box_mesh(post,(124,86,57))))
    centerlines={"post":np.array(((x,y,0.),(x,y,post.hi[2])))}
    haunches=[]
    for name,side in (("brace_left",-1),("brace_right",1)):
        foot=(x+side*.019,y,beam.lo[2]-.125)
        head=(x+side*.143,y,beam.lo[2]-layout.gap)
        d=layout.arms_width
        parts.append(_brace_prism(name,foot,head,d/2,d))
        foot_ok=post.lo[2]<=foot[2]-d/2 and foot[2]+d/2<=post.hi[2] and d<=post.hi[1]-post.lo[1]
        head_ok=(beam.lo[0]<=head[0]-d/2 and head[0]+d/2<=beam.hi[0]
                 and beam.lo[1]<=y-d/2 and y+d/2<=beam.hi[1])
        haunches.append({"id":name,"post_contact_area":d*d if foot_ok else 0.,
                         "bearing_beam_contact_area":d*d if head_ok and layout.gap==0 else 0.,
                         "gap_to_beam":layout.gap,"within_deck_polygon":_inside(head[:2],corners)})
        centerlines[name]=np.asarray((foot,head))
    railFront=(corners[-1],corners[-2])
    railReturn=(corners[-2],corners[-3])
    rail_chain=tuple(zip(corners[1:], (*corners[2:],corners[0]), strict=True))
    rail_joints=tuple({"vertex":after[0],"end_gap":float(np.linalg.norm(np.subtract(before[1],after[0]))),
                       "role":"guard_centerline_continuity_constructive_hypothesis"}
                      for before,after in zip(rail_chain,rail_chain[1:]))
    return {"mesh":tuple(parts),"outline":corners,"bearing":base,"brace_interfaces":haunches,
            "centerlines":centerlines,"outer_rail_edges":(railFront,railReturn),
            "bearing_axis_to_visible_bend_ratio":x/corners[-2][0],
            "modelled_rail_joints":rail_joints,
            "support_plan":(x,y),"soffit":soffit}


def _line_fit_points(detected):
    """Six photo anchors, all on the guard/fascia, not on the support."""
    if any(detected[k] is None for k in ("guard_front","guard_return","fascia_front","fascia_return")):
        return None
    gf,gr,ff,fr=(detected[k] for k in ("guard_front","guard_return","fascia_front","fascia_return"))
    creases=(line_intersection(gf,gr),line_intersection(ff,fr))
    if any(p is None for p in creases):
        return None
    return np.asarray((gf.a,creases[0],gr.b,ff.a,creases[1],fr.b),float)


def _seg_residual(model, trace):
    """Direction and offset, scored on the independent trace midpoint."""
    p,q=model
    m=(np.asarray(trace.a)+trace.b)/2
    v=q-p
    if np.linalg.norm(v)<1e-8:
        return None
    off=float(abs(np.linalg.det(np.asarray([v,m-p])))/np.linalg.norm(v))
    t=float((m-p)@v/(v@v))
    return {"angle_deg":angle_delta(v,trace.axis),"line_offset_px":off,
            "beyond_finite_axis_px":max(0.,-t,t-1)*float(np.linalg.norm(v))}


def predict_support(layout,assembly,traces):
    """Fit deck edges only; reserve the Y and post, across a focal bracket.

    Segments are image edge cues. A trace endpoint need not be a physical
    corner and a member centerline need not coincide with a visible edge.
    """
    refs=_line_fit_points(traces)
    if refs is None:
        return []
    p,q = assembly["outer_rail_edges"]
    anchors=(*p,q[1])
    s=layout.deck
    # Trace starts and ends of rails/fascia are biased by occlusion; permit
    # at most the fixed, explicit endpoint-fraction alternatives below.
    out=[]
    # The normalized visible x-axis increases left to right in P3.
    # Reflect x when passing to OpenCV's physical right-handed camera.
    mirror=np.array((-1.,1.,1.))
    for focal in (720.,880.,1040.,1200.,1440.):
        k=np.array(((focal,0.,479.5),(0.,focal,215.5),(0.,0.,1.)))
        for start,end in ((0.,1.),(.06,.84),(.10,.68)):
            a,b,c=np.array(anchors)
            bases=(a+(b-a)*start,b,b+(c-b)*end)
            world=np.array([(*v,h) for h in (s.height+s.guard_height,s.height-.006) for v in bases])*mirror
            ok,r,t=cv.solvePnP(world,refs,k,None,flags=cv.SOLVEPNP_SQPNP)
            if not ok:
                continue
            R=cv.Rodrigues(r)[0]
            camera=(-R.T@t).ravel()
            if camera[1]<=s.depth or min((world@R.T+t.ravel())[:,2])<=0:
                continue
            def project(points):
                return cv.projectPoints(points,r,t,k,None)[0].reshape(-1,2)
            rms=float(np.sqrt(np.mean(np.sum((project(world)-refs)**2,axis=1))))
            pred={}
            for name in ("brace_left","brace_right","post"):
                if traces.get(name) is not None:
                    seg=project(assembly["centerlines"][name]*mirror)
                    row=_seg_residual(seg,traces[name])
                    if row is not None:
                        pred[name]=row
            out.append({"focal_px":focal,"assumed_endpoint_fractions":[start,end],
                        "fit_guard_fascia_rms_px":rms,"held_support":pred,
                        "held_support_projected":{n:project(v*mirror).tolist() for n,v in assembly["centerlines"].items()}})
    return sorted(out,key=lambda a:a["fit_guard_fascia_rms_px"])


def variants():
    return (Layout("angle-droit-décentré",TimberSpec(post_x=.72)),
            Layout("pan-coupé-décentré",TimberSpec(post_x=.69,bevel_x=.04,bevel_y=.16)),
            Layout("pan-coupé-reculé",TimberSpec(post_x=.69,post_depth=.72,bevel_x=.04,bevel_y=.16)),
            Layout("contre-test-poteau-centré",TimberSpec(post_x=.5,bevel_x=.04,bevel_y=.16)),
            Layout("contre-test-jeu-aux-assemblages",TimberSpec(post_x=.69,bevel_x=.04,bevel_y=.16),.026))


def _private_board(output, images, traces, models, rows):
    canvas=Image.new("RGB",(2000,1930),"#eff2f5")
    draw=ImageDraw.Draw(canvas)
    normal=ImageFont.truetype("DejaVuSans.ttf",25)
    title=ImageFont.truetype("DejaVuSans.ttf",46)
    note=ImageFont.truetype("DejaVuSans.ttf",20)
    draw.text((34,20),"Terrasse : assemblages provisoires et témoins photographiques",font=title,fill="#18333f")
    palette={"guard":"#46fff3","fascia":"#ffdf31","underside":"#ff884e","brace":"#ff67ac","post":"#aeed5c","occluder":"#77b3ff"}
    for i,crop,x,w in ((3,(350,195,665,410),34,780),(4,(300,410,390,605),835,445),(5,(345,399,390,509),1310,390)):
        im=Image.fromarray(images[i])
        d=ImageDraw.Draw(im)
        for key,f in traces[i].items():
            if f:
                d.line((f.a,f.b),palette[key.split("_")[0]],width=2)
        im=im.crop(crop);sc=min(w/im.width,405/im.height)
        im=im.resize((int(sc*im.width),int(sc*im.height)),Image.Resampling.NEAREST)
        canvas.paste(im,(x,125))
        draw.text((x,90),f"P{i} · arêtes visibles uniquement",font=normal,fill="#18333f")
    draw.text((34,545),"Perspective et plan d’un même assemblage ; coupe longitudinale dans le plan des renforts et du poteau.",font=normal,fill="#18333f")
    cameras=(Camera("perspective",(2.22,2.1,1.08),(.52,.22,.33),1.26),
             Camera("plan",(.5,.2,2.2),(.5,.2,0),1.27,up=(0,1,0)))
    for j,key in enumerate((list(models)[0],list(models)[1],list(models)[4])):
        model=models[key]; x=34+j*652
        draw.text((x,603),key.replace("-"," ").capitalize(),font=normal,fill="#18333f")
        mesh=model["mesh"]
        a=render_views(mesh,cameras,width=630,height=396)
        for k,r in enumerate(a):
            with Image.open(BytesIO(r.image_png)) as pic:
                canvas.paste(pic,(x,645+k*410))
        xy=(model["support_plan"])
        draw.rectangle((x,1490,x+630,1840),fill="#f9fafc",outline="#d5dde3")
        draw.text((x+14,1503),"Coupe longitudinale",font=note,fill="#18333f")
        for edge in section_edges(mesh,axis=1,level=xy[1]):
            p,q=edge.a,edge.b
            draw.line(((x+18+580*p[0],1807-402*p[2]),(x+18+580*q[0],1807-402*q[2])),fill=edge.rgb,width=3)
        ok=sum(h["bearing_beam_contact_area"]>0 for h in model["brace_interfaces"])
        draw.text((x+15,1860),f"Liaisons renfort–poutre : {ok}/2 dans ce modèle",font=note,fill="#18333f")
    canvas.save(output,quality=91)


def _projection_board(output, image, rows, traces):
    names=tuple(rows)[1:4]
    crop=(360,196,664,404)
    board=Image.new("RGB",(1620,583),"#eff2f5")
    draw=ImageDraw.Draw(board)
    large=ImageFont.truetype("DejaVuSans.ttf",29)
    small=ImageFont.truetype("DejaVuSans.ttf",20)
    draw.text((22,20),"P3 · Les renforts et le poteau n’ont pas servi au choix de la caméra",font=large,fill="#18333f")
    for j,key in enumerate(names):
        x=22+534*j
        pane=Image.fromarray(image)
        d=ImageDraw.Draw(pane)
        witness=rows[key]["p3_support_challenge"][0]["best_anchor_camera"]
        if witness:
            for name,points in witness["held_support_projected"].items():
                d.line(tuple(map(tuple,points)),fill="#00ffeb",width=2)
                if (tr:=traces[name]) is not None:
                    d.line((tr.a,tr.b),fill="#ffdf31",width=2)
        board.paste(pane.crop(crop).resize((510,349)),(x,112))
        draw.text((x,78),key.replace("-"," ").capitalize(),font=small,fill="#18333f")
    draw.text((22,483),"Jaune : bord détecté sur la photo. Turquoise : axe du modèle, pas le contour du bois.",font=small,fill="#18333f")
    draw.text((22,521),"Le recul rapproche le poteau mais éloigne le bras droit. La position du vrai point d’appui reste à vérifier.",font=small,fill="#18333f")
    board.save(output,quality=91)



def run(photos,private_board=None,private_projection_board=None):
    images={}
    for i in (3,4,5):
        with Image.open(photos[i]) as im:
            images[i]=np.asarray(ImageOps.exif_transpose(im).convert("RGB").resize(
                RASTER3 if i==3 else RASTER4,Image.Resampling.LANCZOS))
    profiles=[]
    for scale,flip,contrast in CONFIGS:
        traces={}
        for i,corridors in ((3,P3),(4,P4),(5,P5)):
            lines=_detect(images[i],scale,flip,contrast)
            traces[i]={name:trace_corridor(lines,c) for name,c in corridors.items()}
        profiles.append(traces)
    rows,models={},{}
    for spec in variants():
        model=assemble(spec);models[spec.name]=model
        rows[spec.name]={"bearing":model["bearing"],"brace_interfaces":model["brace_interfaces"],
                         "bearing_axis_to_visible_bend_ratio":model["bearing_axis_to_visible_bend_ratio"],
                         "outline":model["outline"],"modelled_rail_joints":model["modelled_rail_joints"],
                         "scene_sha256":scene_sha256(model["mesh"]),
                         "p3_support_challenge":[]}
        for traces in profiles:
            proposals=predict_support(spec,model,traces[3])
            # Select by anchors only, never by held-out brace alignment.
            rows[spec.name]["p3_support_challenge"].append(
                {"feasible_camera_count":len(proposals),"best_anchor_camera":proposals[0] if proposals else None})
    auxiliary=[{"p3_return":held_face_check(t[3]),
                "p4_post_cheek":_link(t[4]["brace"],t[4]["post"],max_extrapolation_px=12),
                "p4_underside_cheek":_link(t[4]["brace"],t[4]["underside"],max_extrapolation_px=12),
                "p5_rail_visually_interrupted":_link(t[5]["guard"],t[5]["occluder"],max_extrapolation_px=22)}
               for t in profiles]
    if private_board:
        _private_board(private_board,images,profiles[0],models,rows)
    if private_projection_board:
        _projection_board(private_projection_board,images[3],rows,profiles[0][3])
    return {"scope":"modelled constructive contacts and photographic image hypotheses, not structural capacity",
            "owner_inputs":0,"local_only":True,"absolute_geometry_confirmed":False,
            "latent_connections_unverified":["post foundation","rear bearing or fixing","hidden rail termination"],
            "hypotheses":rows,"auxiliary_witnesses":auxiliary}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos",type=Path,default=PHOTOS)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--private-board",type=Path)
    p.add_argument("--private-projection-board",type=Path)
    a=p.parse_args()
    write_json(a.output,run(validate_photos(a.photos),a.private_board,a.private_projection_board))
