"""Reconstruct local stair + covered landing without importing a house mesh.

The opening plane fixes a dimensionless scale. Local photographs, approximate
image landmarks and predeclared candidate families are the only fit inputs.
No selected 3D house scene, owner sidecar or reference dimensions are read.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from io import BytesIO
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from brickhouse.independent_ouvrage import OuvrageSpec, build_ouvrage
from brickhouse.render_inspection import Camera, MeshObject, render_views, scene_sha256, _camera_basis
from brickhouse.spatial_sections import section_edges
from scripts.audit_relative_stair_photos import run as audit_stair_edges, TRACKS
from scripts.benchmark_independent_house import PHOTOS, validate_photos, write_json

FONT="DejaVuSans.ttf"
PAPER="#f3f5f7"
INK="#27343a"
W,H=405,900

# Withheld tests never feed the pose fit. The left foot of the mouth may be
# occluded. Removing it in the light model tests this effect independently.
MOUTHS={
    4: ((140,464),(238,463),(232,704),(131,695)),
    5: ((260,500),(344,496),(342,642),(259,651)),
}
# Stationary right mouth side witnessed in both images, outside the lower
# step hypothesis. The foot marks on the lower run are deliberately excluded.
VISIBLE_TARGETS={"P4-lower":56.50,"P5-lower":43.21,
                 "P5-lower-opposite":39.42,"P5-upper-partial":-36.37}


@dataclass(frozen=True)
class LocalPose:
    camera: Camera
    mouth_upper_in_error: float
    held_left_foot_error_px: float | None
    fit_kind: str
    frame: tuple[int,int] = (W,H)


def _screen(points, cam):
    eye,_,forward,right,up=_camera_basis(cam)
    p=np.asarray(points)-eye
    z=p@forward
    if np.any(z<=.025):
        return None
    f=cam.focal_px
    return np.c_[(p@right)*f/z+W/2,-(p@up)*f/z+H/2]


def _shape(width,height):
    return np.array(((-width/2,0,height),(width/2,0,height),(width/2,0,0),(-width/2,0,0)),
                    dtype=np.float64)


def portal_poses(view,height, *, mode):
    """Pose family from mouth only. The limb isn't used to orient the camera."""
    planar=_shape(1.,height)
    pix=np.asarray(MOUTHS[view],dtype=np.float64)
    fit=np.array((0,1,2)) if mode=="left_foot_reserved" else np.arange(4)
    solutions=[]
    for focal in (495.,585.,675.,765.,855.,945.,1080.,1260.):
        k=np.array(((focal,0,W/2),(0,focal,H/2),(0,0,1.)),dtype=np.float64)
        # 3-point SQPnP enumerates pose hypotheses; do not make a best fit
        # of the point we set aside.
        try:
            ok,rot,trs,_=cv.solvePnPGeneric(planar[fit],pix[fit],k,None,flags=cv.SOLVEPNP_SQPNP)
        except cv.error:
            continue
        if not ok:
            continue
        for ri,ti in zip(rot,trs,strict=True):
            r=cv.Rodrigues(ri)[0]
            eye=-(r.T@ti).ravel()
            up=r.T@np.array((0.,-1.,0.))
            forward=r.T@np.array((0.,0.,1.))
            if eye[1]>=-.2 or up[2]<.70 or not .08<eye[2]<4.:
                continue
            cam=Camera(f"P{view}",tuple(eye),tuple(eye+forward),1.,tuple(up),focal_px=focal)
            p=_screen(planar,cam)
            if p is None:
                continue
            e=np.linalg.norm(p-pix,axis=1)
            solutions.append(LocalPose(cam,float(np.median(e[fit])),
                float(e[3]) if mode=="left_foot_reserved" else None,mode))
    candidates=sorted(solutions,key=lambda f:(round(f.mouth_upper_in_error,7),abs(f.camera.focal_px-765.)))
    if not candidates:
        return ()
    first=candidates[0]
    # Four fitted corners give a conditional constrained geometry. Held-out
    # foot (3-point) is much less stable; keep multiple plausible solutions.
    far=next((x for x in candidates[1:] if abs(x.camera.focal_px-first.camera.focal_px)>=170),None)
    return (first,far) if far else (first,)


def _angle(p):
    vec=np.subtract(*p)
    return float((np.degrees(np.arctan2(vec[1],vec[0]))+90)%180-90)


def _angular_gap(a,b):
    return float(abs((a-b+90)%180-90))


def _guards(flight,lift):
    lower=np.asarray(flight.start)
    upper=np.asarray(flight.end)
    delta=upper-lower
    normal=flight.width/2*np.array((-delta[1],delta[0],0.))/np.linalg.norm(delta[:2])
    z=np.array((0.,0.,lift))
    return [(lower+z+i*normal,upper+z+i*normal) for i in (-1,1)]


def _distance_to_segment(points,s):
    a,b=np.asarray(s)
    v=b-a
    delta=points-a
    t=np.clip((delta@v)/max(v@v,1e-10),0,1)
    return np.linalg.norm(delta-t[:,None]*v,axis=1)


def _corridor_mid(view,key):
    return np.asarray(TRACKS[view][key],dtype=float)*(H/800)


def readout(module,spec,view,pose,cues):
    # Test the modeled fly line (finite); corridor boundaries are not meant
    # as endpoints of actual stair objects. An angle alone is not enough.
    expected=[("lower","lower_near_clipped" if view==4 else "lower_near",0),
              ("lower-opposite","lower_far",0),("upper-partial","upper_apparent",1)]
    values={}
    for role,track,idx in expected:
        data=cues["views"][f"P{view}"]["edge_tracks"].get(track)
        if not data or data["angle_median_deg"] is None or idx>=len(module.flights):
            continue
        witness=_corridor_mid(view,track)
        possibilities=[]
        for side,points in enumerate(_guards(module.flights[idx],spec.parapet_height)):
            pix=_screen(points,pose.camera)
            if pix is None:
                continue
            angle=_angular_gap(_angle(pix),data["angle_median_deg"])
            mid=float(_distance_to_segment(np.asarray([witness.mean(axis=0)]),pix)[0])
            possibilities.append((angle/45+mid/130,side,angle,mid))
        if possibilities:
            _,side,angle,mid=min(possibilities)
            values[role]={"angle_error_deg":angle,"corridor_mid_distance_px":mid,"branch_side":side,
                          "scope":"observed short trace, not full physical endpoints"}
    # A missing second flight is an absent prediction against a visible
    # candidate trace, not an automatic claim that a straight stair is false.
    if len(module.flights)==1 and view==5:
        values["upper-partial"]={"state":"no_distinct_upper_flight","angle_error_deg":None,
                                  "corridor_mid_distance_px":None}
    return values


def compare_sides(module,spec,poses,cues):
    data={}
    for view,profiles in poses.items():
        data[f"P{view}"]=[readout(module,spec,view,p,cues) for p in profiles]
    return data


def bracket(cues):
    # Independent facade module families: use wide hypotheses, no old mesh
    # scale or accepted handedness. Counts are alternatives, not estimates.
    unknown_marches=cues["riser_count"].startswith("undetermined")
    if not unknown_marches:
        raise ValueError("This benchmark requires explicit handling of new count evidence")
    from dataclasses import replace
    alternatives={
        "straight":OuvrageSpec(configuration="straight",opening_height=1.62,lower_run=2.28,lower_steps=11),
        "left-long-lower":OuvrageSpec(configuration="left",opening_height=1.62,lower_run=1.88,
            upper_run=.84,lower_steps=8,upper_steps=4,lower_rise_fraction=.67),
        "left-balanced":OuvrageSpec(configuration="left",opening_height=1.62,lower_run=1.36,
            upper_run=1.31,lower_steps=6,upper_steps=6,lower_rise_fraction=.52),
        "right-long-lower":OuvrageSpec(configuration="right",opening_height=1.62,lower_run=1.88,
            upper_run=.84,lower_steps=8,upper_steps=4,lower_rise_fraction=.67),
        "return":OuvrageSpec(configuration="return",opening_height=1.62,lower_run=1.64,
            upper_run=1.40,lower_steps=6,upper_steps=6),
        "left-open-cheek":OuvrageSpec(configuration="left",opening_height=1.62,lower_run=1.88,
            upper_run=.84,lower_steps=8,upper_steps=4,lower_rise_fraction=.67,cheek="open"),
    }
    # Keep stepped crowns as a negative visual control. Smooth parapet
    # profiles are a new competing geometry, not an image recoloring.
    if "guard_profile" in OuvrageSpec.__dataclass_fields__:
        alternatives["return-raked"]=replace(alternatives["return"],guard_profile="raked")
        alternatives["left-raked"]=replace(alternatives["left-long-lower"],guard_profile="raked")
    return alternatives


def _label(name):
    return {"return-raked":"Retour en U, parapets en pente",
            "left-raked":"L, parapets en pente","straight":"Volée droite","left-long-lower":"L gauche, volée basse longue",
            "left-balanced":"L gauche, deux volées proches","right-long-lower":"L droit",
            "return":"Retour en U","left-open-cheek":"L avec flanc ajouré"}.get(name,name)


def _reverse_pixels(camera,pixels,origin,normal):
    eye,_,forward,right,up=_camera_basis(camera)
    p=np.asarray(pixels,dtype=float)
    f=camera.focal_px
    rays=forward+(p[:,0:1]-W/2)*right/f-(p[:,1:2]-H/2)*up/f
    den=rays@normal
    if np.min(np.abs(den))<.04:
        return None
    depth=((origin-eye)@normal)/den
    if np.min(depth)<=.025:
        return None
    return eye+rays*depth[:,None]


def cheek_transfer(poses):
    """Alternative: inverse-project a P5 cheek onto candidate vertical planes.

    This yields plane families rather than a stair count or a reconstructed
    landing. The P4 clipped lower edge challenges each candidate without being
    used in backprojection.
    """
    rows=[]
    source_line=_corridor_mid(5,"lower_near")
    # Rectified screen top and ground witnesses on the visible near wall;
    # neither trace is taken to be the entire face.
    foot=np.array((102.,680.))
    for mode,cameras in poses.items():
        p5=cameras[5][0]
        if not cameras[4]:
            continue
        p4=cameras[4][0]
        for plane_deg in (-20.,0.,20.,40.,60.,80.):
            a=np.deg2rad(plane_deg)
            normal=np.array((-np.sin(a),np.cos(a),0.))
            for offset in (-.35,-.65,-.95):
                # Search several front/side relative extents; no inverse
                # result is inserted into complete module geometry.
                xyz=_reverse_pixels(p5.camera,(*source_line,foot),np.array((-.9,offset,0)),normal)
                if xyz is None:
                    continue
                pix=_screen(xyz[:2],p4.camera)
                if pix is None:
                    continue
                z=xyz[:,2]
                angle=_angular_gap(_angle(pix),VISIBLE_TARGETS["P4-lower"])
                mid=float(_distance_to_segment(np.asarray([_corridor_mid(4,"lower_near_clipped").mean(axis=0)]),pix)[0])
                valid=float(np.max(z[:2]))>float(z[2]) and abs(float(z[2]))<=.32 and np.max(np.abs(xyz))<=5.
                rows.append({"calibration_mode":mode,"plane_yaw_deg":plane_deg,"plane_offset":offset,
                             "P4_held_edge_error_deg":angle,"P4_held_corridor_distance_px":mid,
                             "plausible_ground_contact_in_local_frame":bool(valid)})
    return rows


def _img(frame):
    return Image.open(BytesIO(frame.image_png)).convert("RGB")


def _photo(path):
    with Image.open(path) as i:
        return ImageOps.exif_transpose(i).convert("RGB").resize((W,H),Image.Resampling.LANCZOS)


def _title(board,text):
    ImageDraw.Draw(board).text((22,12),text,fill=INK,font=ImageFont.truetype(FONT,26))


def _photo_board(paths,view,modules,selected,pose, *, private):
    crop={4:(0,308,405,820),5:(5,375,400,810)}[view]
    names=tuple(selected)
    tile=450
    width=tile*(len(names)+int(private))
    board=Image.new("RGB",(width,716),PAPER)
    _title(board,f"BOLDÜNGO · P{view} · Reconstruction de l’ouvrage seul")
    d=ImageDraw.Draw(board)
    series=[("Photo originale",_photo(paths[view]))] if private else []
    for n in names:
        data=modules[n]
        r,=render_views(data.mesh,(pose.camera,),width=W,height=H)
        if r.scene_sha256!=scene_sha256(data.mesh):
            raise ValueError("Unexpected rendering revision")
        series.append((_label(n),_img(r)))
    for j,(label,im) in enumerate(series):
        pane=ImageOps.contain(im.crop(crop),(tile-24,580),Image.Resampling.LANCZOS)
        d.text((j*tile+15,62),label,fill=INK,font=ImageFont.truetype(FONT,19))
        board.paste(pane,(j*tile+(tile-pane.width)//2,105))
    d.text((20,678),"Vues approchées : angle ajusté sur la bouche, escaliers réservés au contrôle.",
           fill=INK,font=ImageFont.truetype(FONT,19))
    return board


def _draw_section(mesh,level):
    out=Image.new("RGB",(720,295),PAPER)
    d=ImageDraw.Draw(out)
    def pix(p):
        return 175+177*p[1],245-93*p[2]
    for e in section_edges(mesh,axis=0,level=level):
        d.line((pix(e.a),pix(e.b)),fill=tuple(int(a*.62) for a in e.rgb),width=4)
    d.text((20,265),"Coupe axiale du passage · les parties en dehors du plan ne sont pas projetées",
           fill=INK,font=ImageFont.truetype(FONT,15))
    return out


def _construction_board(modules,names):
    board=Image.new("RGB",(720*len(names),1115),PAPER)
    _title(board,"BOLDÜNGO · Modules proposés, plan et coupe")
    d=ImageDraw.Draw(board)
    cameras=(
        Camera("detail",(3.4,-5.1,3.8),(-.95,.15,.80),4.4),
        Camera("plan",(-1.0,.2,9),(-1,.2,0),4.5,up=(0,1,0)),
    )
    for k,n in enumerate(names):
        x=k*720
        d.text((x+15,62),_label(n),fill=INK,font=ImageFont.truetype(FONT,22))
        module=modules[n]
        images=render_views(module.mesh,cameras,width=720,height=355)
        for j,r in enumerate(images):
            board.paste(_img(r),(x,103+j*355))
        board.paste(_draw_section(module.mesh,0),(x,821))
    return board


def _timber_board(paths):
    from scripts import benchmark_independent_timber_module as wood
    report=wood.run(paths)
    names=("centered_control","offcenter_rectangle","offcenter_bevel")
    labels=("Témoin centré","Décalé, plan rectangle","Décalé, pan coupé")
    board=Image.new("RGB",(1620,1010),PAPER)
    _title(board,"BOLDÜNGO · Terrasse bois : poteau, bras en Y et garde-corps")
    d=ImageDraw.Draw(board)
    with Image.open(paths[3]) as original:
        native=ImageOps.exif_transpose(original).convert("RGB").resize((960,432))
    crop=native.crop((336,183,673,402))
    crop=ImageOps.contain(crop,(555,310))
    board.paste(crop,(15,70))
    d.text((25,400),"P3 · détail de la photo originale",fill=INK,font=ImageFont.truetype(FONT,20))
    d.text((625,100),"Aucun calage absolu : positions relatives uniquement.",
           fill=INK,font=ImageFont.truetype(FONT,25))
    d.text((625,157),"Le retour est visible. L’angle réel et le recul du poteau restent inconnus.",
           fill=INK,font=ImageFont.truetype(FONT,22))
    d.text((625,214),"Le témoin centré ne couvre pas l’intervalle observé.",
           fill=INK,font=ImageFont.truetype(FONT,22))
    # Put the trial terrace outward toward negative Y in the display frame.
    # X still increases from the masonry side to the visible returning edge;
    # using the native module with this eye would compare its back side.
    cameras=(Camera("wood-oblique",(1.40,-2.4,.91),(.5,-.18,.28),.90),
             Camera("wood-plan",(.5,-.18,4),(.5,-.18,0),.63,up=(0,1,0)))
    for i,(name,label) in enumerate(zip(names,labels,strict=True)):
        x=i*540
        meshes=wood.build_timber(wood.TimberSpec(**report["hypotheses"][name]["geometry"]))
        display=tuple(MeshObject(o.object_id,tuple(tuple((x,-y,z) for x,y,z in t)
                             for t in o.triangles),o.rgb) for o in meshes)
        views=render_views(display,cameras,width=540,height=260)
        d.text((x+15,438),label,fill=INK,font=ImageFont.truetype(FONT,20))
        for j,q in enumerate(views):
            board.paste(_img(q),(x,477+260*j))
    return board,report


def _audit_hook(root,allowed):
    anchor=root.resolve()
    allowed={str(p.resolve()) for p in allowed}
    def guard(event,args):
        if event!="open" or isinstance(args[0],int):
            return
        f=Path(args[0]).resolve()
        if f.is_relative_to(anchor) and str(f) not in allowed:
            raise PermissionError("An owner or old geometry sidecar cannot enter this experiment")
    sys.addaudithook(guard)


def build_from_photographs(paths):
    clues=audit_stair_edges(paths)
    specs=bracket(clues)
    objects={name:build_ouvrage(s) for name,s in specs.items()}
    audits={}
    pose_grid={}
    for height in (1.38,1.62,1.95,2.22):
        for method in ("mouth_four_points","left_foot_reserved"):
            pp={i:portal_poses(i,height,mode=method) for i in (4,5)}
            pose_grid[height,method]=pp
    poses={method:pose_grid[1.62,method] for method in ("mouth_four_points","left_foot_reserved")}
    for name,module in objects.items():
        s=specs[name]
        audits[name]={
            "spec":asdict(s),"relative_flights":[asdict(q) for q in module.flights],
            "intermediate_landings":[asdict(q) for q in module.landings],
            "constructive":module.report,"scene_sha256":scene_sha256(module.mesh),
            "image_checks":{method:compare_sides(module,s,pp,clues) for method,pp in poses.items()},
        }
    # Keep extremes as visual contrasts instead of claiming acceptance from
    # a low score on one angle. The old house stays outside this stage.
    return objects,audits,pose_grid


def run(photo_root,output):
    output.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="module-pixels-only-") as raw:
        scratch=Path(raw)
        for i in range(1,6):
            n=f"{i:02d}-original.jpg"
            shutil.copyfile(photo_root/n,scratch/n)
        paths=validate_photos(scratch)
        _audit_hook(PHOTOS,paths.values())
        modules,audits,grid=build_from_photographs(paths)
        pp=grid[1.62,"mouth_four_points"]
        pages=[]
        for i in (4,5):
            alt="return-raked" if "return-raked" in modules else "return"
            ln="left-raked" if "left-raked" in modules else "left-long-lower"
            n=(alt,ln)
            pages.append(_photo_board(paths,i,modules,n,pp[i][0],private=True))
        for group in (("straight","left-long-lower","return"),("left-balanced","left-open-cheek","right-long-lower")):
            pages.append(_construction_board(modules,group))
        selected=("return-raked","left-raked") if "return-raked" in modules else ("return","left-long-lower")
        _construction_board(modules,selected).save(output/"module-escalier.webp",quality=90)
        pages.append(_construction_board(modules,selected))
        wood_page,wood_report=_timber_board(paths)
        pages.append(wood_page)
        pages[0].save(output/"BOLDUNGO-modules-independants.pdf",save_all=True,append_images=pages[1:],
                      resolution=150,quality=95)
        summary={
            "origin":"five pinned 2D photographs only; no previous 3D geometry",
            "scale":"nominal clear mouth width equals 1",
            "held_owner_corrections_used":False,"canonical_scene_changed":False,
            "modules":audits,
            "pose_sensitivity":{
                f"h={height}|{mode}":{f"P{i}":[{"fit_px":p.mouth_upper_in_error,"reserved_left_foot_px":p.held_left_foot_error_px}
                                                      for p in options] for i,options in rows.items()}
                for (height,mode),rows in grid.items()
            },
            "vertical_cheek_plane_test":cheek_transfer({name:grid[1.62,name] for name in
                                             ("mouth_four_points","left_foot_reserved") if grid[1.62,name][5]}),
            "timber":wood_report,
            "integration":{"status":"not_promoted", "reason":"Portal-foot pose instability and no independent host anchor.",
                            "terrace_to_masonry_verified":False},
            "photo_output_scope":"local private PDF only",
        }
        write_json(output/"module-results.json",summary)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,default=PHOTOS)
    parser.add_argument("--output",type=Path,required=True)
    arg=parser.parse_args()
    run(arg.photos,arg.output)


if __name__=="__main__":
    main()
