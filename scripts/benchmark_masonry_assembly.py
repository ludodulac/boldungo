"""Whole provisional masonry assemblies from photo-only evidence.

Mouth sets the relative camera hypothesis. Architecture verifies projected face
labels from a true depth buffer; vegetation, pots and uncertain dark panels
never count as filled, empty or a structural contact. No owner scene is read.
"""
from argparse import ArgumentParser
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps

from brickhouse.independent_ouvrage import OuvrageSpec, build_ouvrage, _box
from brickhouse.render_inspection import (
    Camera,MeshObject,_camera_basis,_samples,_screen_triangle,render_views,scene_sha256,
)
from brickhouse.spatial_sections import section_edges
from brickhouse.vision.architectural_join import CellBox,FaceEdge,relate_edges,union_shell
from scripts.benchmark_independent_house import validate_photos,write_json
from scripts.benchmark_independent_ouvrage import W,H,_screen,portal_poses
from scripts.benchmark_oriented_surfaces import ZONES,masks

# Finite extent of the far end of the return's crown, from RGB only and
# withheld from the mouth-only pose. Axis convention: +Y extends under cover.
RETURN_TIP={4:(317,388),5:(383,438)}
# Movable foreground is a separate class. No test asks what lies behind it.
MASKS={
 4:[[(47,254),(114,273),(179,354),(126,379),(89,393),(84,563),(61,557),(66,388),(34,353)],
    [(254,630),(322,624),(322,691),(291,711),(255,702)]],
 5:[[(188,380),(240,348),(283,384),(302,435),(266,456),(238,463),(248,546),(226,550),(219,467),(194,450)],
    [(342,594),(396,578),(405,598),(405,690),(361,677),(344,654)],
    [(10,711),(89,724),(151,772),(143,866),(7,874)]],
}
COLORS={0:(245,246,248),1:(200,157,86),2:(136,167,197),3:(194,100,92),4:(102,135,130),5:(127,113,139),6:(160,159,153)}

def box(name,lo,hi,rgb):
    if not all(a<b for a,b in zip(lo,hi)):
        raise ValueError(f"Collapsed modeled piece {name}")
    return MeshObject(name,_box(lo[0],hi[0],lo[1],hi[1],lo[2],hi[2]),rgb)


def group(name):
    if name.startswith(("portal","top-parapet")):
        return 1
    if name.startswith("flight-0"):
        return 2
    if name.startswith(("flight-1","turn-")):
        return 3
    if name.startswith("house"):
        return 4
    if name.startswith("rear-"):
        return 5
    return 6


def make_scene(spec, *, back="unknown", lateral_gap=0.):
    """Reuse the stair generator; close covered masonry as a single shell.

    House wall and annex are provisional context, not inferred registered poses.
    Unknown means no rear geometry, not an assertion that the passage exits.
    """
    if back not in {"unknown","recess","blocked"} or lateral_gap<0:
        raise ValueError("Invalid completion hypothesis")
    m=build_ouvrage(spec)
    d,h,w=spec.cover_depth,spec.opening_height,spec.opening_width
    x=w/2+spec.wall_thickness
    slab=h+spec.cover_thickness
    # Weld actual occupied cells, not least enclosing boxes of hollow parts.
    enclosure=[CellBox((-x,0.,0.),(x,d,slab))]
    opening=CellBox((-w/2,0.,0.),(w/2,d,h))
    shell,topology=union_shell(enclosure,empty=(opening,),label="portal-shell",rgb=COLORS[1])
    objects=[o for o in m.mesh if not o.object_id.startswith(("portal-","local-grade"))]
    for j,o in enumerate(objects):
        objects[j]=replace(o,rgb=COLORS[group(o.object_id)])
    objects.append(shell)
    if back=="recess":
        objects.append(box("rear-in-recess",(-w/2,d*.83,0.),(w/2,d*.83+.08,h),COLORS[5]))
    elif back=="blocked":
        objects.append(box("rear-at-mouth",(-w/2,0.,0.),(w/2,.08,h),COLORS[5]))
    # Prior DSINE supports a host wall parallel to the return, not the mouth.
    # Position is NOT measured; keep it outside flights, to avoid fake joins.
    ext=min(p[0] for o in objects for t in o.triangles for p in t)
    host_x=ext-lateral_gap
    objects.extend((
        box("house-context-wall",(host_x-.17,-.70,0.),(host_x,2.65,3.8),COLORS[4]),
        box("house-context-return",(host_x-.76,2.48,0.),(host_x-.17,2.65,3.8),COLORS[4]),
        box("local-grade",(min(host_x-.8,-4.4),-3.85,-.10),(2.6,3.2,0.),COLORS[6]),
    ))
    def edge(n,domain,a,b,vis="hypothesized"):
        return FaceEdge(n,domain,a,b,vis)
    seams={
      "portal_face_to_return":relate_edges(
        edge("cover_front","portal",(x,0,0),(x,0,slab)),
        edge("jamb_flank","portal",(x,0,0),(x,0,slab)),
      ),
      "notional_landward_interface":relate_edges(
        edge("landward_edge","stairs",(ext,0.,slab),(ext,d,slab)),
        edge("host_plane_line","house",(host_x,0.,slab),(host_x,d,slab)),
      ),
      "parapet_to_masonry_footprint":relate_edges(
        edge("top_parapet_foot","stairs",(-x,0,slab),(x,0,slab)),
        edge("cover_crown","portal",(-x,0,slab),(x,0,slab)),
      ),
      "pot_abuts_wall":relate_edges(
        edge("jamb_flank","portal",(x,0,0),(x,0,slab)),
        edge("pot_outline","foreground",(x,0,0),(x,0,slab),"foreground"),
      ),
    }
    passage={"extent_evaluated_y":round(d,4),"under_cover_open_in_model":back=="unknown",
             "first_transverse_obstruction_y":None if back=="unknown" else .83*d if back=="recess" else 0.,
             "beyond_model":"unknown"}
    return tuple(objects),m,dict(shell=topology,modeled_seams=seams,passage=passage)


def zbuffer(mesh,camera,w=W,h=H, *, labels=True):
    ids=np.zeros((h,w),np.uint8)
    zmin=np.full((h,w),np.inf)
    basis=_camera_basis(camera)
    for o in mesh:
        for tri in o.triangles:
            for proj in _screen_triangle(tri,basis,camera.span,w,h,camera.focal_px):
                val=_samples(proj,w,h,perspective=camera.focal_px is not None)
                if val is None:
                    continue
                region,inside,z=val
                take=inside&(z<zmin[region]-1e-8)
                zmin[region][take]=z[take]
                if labels:
                    ids[region][take]=group(o.object_id)
    return zmin,ids


def foreground(view):
    fg=np.zeros((H,W),bool)
    for poly in MASKS[view]:
        fg |= masks(poly)
    fg |= masks(ZONES[view]["plant_mask"][1])
    return fg


def mesh_audit(mesh,view,camera,sz,*,factor=1):
    w,h=W//factor,H//factor
    depth,groups=zbuffer(mesh,replace(camera,focal_px=camera.focal_px/factor),w,h)
    def shrink(m):
        return cv.resize(m.astype(np.uint8),(w,h),interpolation=cv.INTER_NEAREST)>0 if factor!=1 else m
    _,_,forward,_,_=_camera_basis(camera)
    eye=np.asarray(camera.eye)
    yy,xx=np.mgrid[:h,:w]
    # At camera depth z, world Y advances with both ray direction and z.
    _,_,_,right,up=_camera_basis(camera)
    y_rate=forward[1]+((xx+.5-w/2)*right[1]-(yy+.5-h/2)*up[1])/(camera.focal_px/factor)
    with np.errstate(invalid="ignore"):
        world_y=eye[1]+depth*y_rate
    open_roi=shrink(masks(ZONES[view]["portal"][1]))
    fg=shrink(foreground(view))
    abyss=shrink(masks(ZONES[view]["deep_panel"][1]))
    clear=open_roi&~fg&~abyss
    # A true Z-buffer tests foreground clipping beyond the mouth, not merely
    # the presence of scene triangles along the ray.
    early=np.isfinite(depth) & (world_y<sz*.25) & (groups!=6)
    roles={}
    for name in ("portal_front","portal_return","lower_inner","lower_outer","upper_cheek"):
        if name not in ZONES[view]:
            continue
        roi=shrink(masks(ZONES[view][name][1]))&~fg
        expected=1 if name.startswith("portal") else 3 if name=="upper_cheek" else 2
        roles[name]=dict(tested=int(roi.sum()),expected_visible_fraction=float((groups[roi]==expected).mean()))
    return dict(aperture_tested=int(clear.sum()),aperture_excluded=int((open_roi&~clear).sum()),
                aperture_foreground_clip=float(early[clear].mean()),
                foreground_not_voted=int((open_roi&fg).sum()),
                visible_face_proposals=roles)


def return_error(view,cam,depth,height,thickness,parapet):
    p=_screen(np.asarray([[.62,depth,height+thickness+parapet]]),cam)
    return None if p is None else float(np.linalg.norm(p[0]-RETURN_TIP[view]))


def select_depth(height,cover,parapet,fit_view,pose_groups):
    considered=[]
    for depth in np.linspace(.80,2.4,33):
        errors=[return_error(fit_view,p.camera,depth,height,cover,parapet)
                for p in pose_groups[fit_view]]
        if all(e is not None for e in errors):
            considered.append((float(np.median(errors)),float(depth)))
    if not considered:
        raise ValueError("Return tip cannot be projected")
    return min(considered)[1]


def annotated_render(paths,mesh,view,cam):
    segments=render_views(mesh,[cam],width=W,height=H)[0]
    proposed=Image.open(BytesIO(segments.image_png)).convert("RGB")
    original=ImageOps.exif_transpose(Image.open(paths[view])).convert("RGB").resize((W,H))
    _,ids=zbuffer(mesh,cam)
    art=Image.new("RGBA",(W,H))
    alphas=np.where((ids>0)&(ids!=4)&(ids!=6)&~foreground(view),95,0).astype(np.uint8)
    art.putdata([tuple(a) for a in np.dstack((np.array(proposed),alphas)).reshape(-1,4)])
    return Image.alpha_composite(original.convert("RGBA"),art).convert("RGB")


def section(mesh,x=0.):
    image=Image.new("RGB",(510,340),"#f3f5f7");d=ImageDraw.Draw(image)
    def xy(p):
        return 103+122*p[1],306-70*p[2]
    for e in section_edges(mesh,axis=0,level=x):
        d.line((xy(e.a),xy(e.b)),fill=e.rgb,width=4)
    d.text((14,10),"Coupe dans l’ouverture • profondeur →",fill="#263445",font=ImageFont.truetype("DejaVuSans.ttf",14))
    return image


def run(photo_root,out):
    paths=validate_photos(photo_root)
    out.mkdir(parents=True,exist_ok=True)
    heights=(1.42,1.62,1.90)
    report={"scope":"photo-based estimates; visual hypotheses, not metric or verified structure",
            "support_calibration":[],"variants":{}}
    # Search height/return depth only; face masks, foreground and parapets
    # never choose the camera. P4 and P5 trade fitting/countercheck roles.
    for height in heights:
        poses={v:portal_poses(v,height,mode="left_foot_reserved") for v in (4,5)}
        for src,dst in ((4,5),(5,4)):
            if not all(poses.values()):
                continue
            d=select_depth(height,.16,.60,src,poses)
            report["support_calibration"].append({"height_ratio":height,"fit_view":src,
                "depth_ratio":d,"target_view":dst,
                "return_tip_held_error_px":[return_error(dst,p.camera,d,height,.16,.60) for p in poses[dst]],
                "left_foot_held_error_px":[p.held_left_foot_error_px for p in poses[dst]]})
    pose={v:portal_poses(v,1.62,mode="all_corners") for v in (4,5)}
    if not all(pose.values()):
        raise ValueError("No provisional fully fitted mouth pose")
    chosen=max(.95,select_depth(1.62,.16,.60,5,pose))
    common=OuvrageSpec(opening_height=1.62,cover_depth=chosen,cover_thickness=.16,
                       top_parapet_height=.60,guard_profile="raked",show_ground=False)
    # New cycle: photo-only search on the P5 low-inner witness plus aperture.
    # P4 and P5 lower-outer/upper/return regions play no part in this ranking.
    root_u=replace(common,configuration="return",lower_run=1.75,upper_run=.92)
    trial_rows=[]
    for setback in (0.,.20,.40,.65,.90):
        for run in (1.10,1.35,1.60,1.85,2.10):
            for upper in (.64,.92,1.15):
                param=replace(root_u,return_setback=setback,lower_run=run,upper_run=upper)
                mesh,_,_=make_scene(param)
                res=mesh_audit(mesh,5,pose[5][0].camera,chosen,factor=4)
                low=res["visible_face_proposals"]["lower_inner"]["expected_visible_fraction"]
                fit=res["aperture_foreground_clip"]
                trial_rows.append((low,fit,param))
    # No scalar compensation: first keep aperture obstruction bracket, then
    # maximize support for the lower-inner face, preserving other evidence for testing.
    feasible=[(low,fit,p) for low,fit,p in trial_rows if fit<=.20]
    winner=max(feasible or trial_rows,key=lambda q:(q[0],-q[1],-q[2].return_setback))
    repaired=winner[2]
    report["repair_search"]={"trials":len(trial_rows),"fit_only":["P5 lower-inner face","P5 mouth boundary"],
         "threshold":.20,"within_aperture_bound":len(feasible),"fit_low_fraction":winner[0],"fit_aperture_clip":winner[1],
         "setback":repaired.return_setback,"lower_run":repaired.lower_run,"upper_run":repaired.upper_run,
         "status":"screening_only"}
    hypotheses=(
       ("A_L_masonry",replace(common,configuration="right",lower_run=1.75,upper_run=.88),"unknown",0.),
       ("B_U_masonry",replace(common,configuration="return",lower_run=1.75,upper_run=.92),"unknown",0.),
       ("C_L_open_underside",replace(common,configuration="right",lower_run=1.75,upper_run=.88,cheek="open"),"unknown",0.),
       ("D_L_blind_recess",replace(common,configuration="right",lower_run=1.75,upper_run=.88),"recess",0.),
       ("E_L_filled_control",replace(common,configuration="right",lower_run=1.75,upper_run=.88),"blocked",0.),
       ("F_L_separated_host",replace(common,configuration="right",lower_run=1.75,upper_run=.88),"unknown",.13),
       ("H_U_photo_repair",repaired,"unknown",0.),
       ("G_L_shifted_turn",replace(common,configuration="right",lower_run=1.90,upper_run=.73,
                                  lower_steps=8,upper_steps=4,lower_rise_fraction=.66,turn_depth=.88),"unknown",0.),
    )
    for key,spec,back,gap in hypotheses:
        mesh,m,r=make_scene(spec,back=back,lateral_gap=gap)
        view_results={}
        for view in (4,5):
            view_results[f"P{view}"]=[mesh_audit(mesh,view,p.camera,spec.cover_depth) for p in pose[view]]
        report["variants"][key]=dict(r,views=view_results,scene_sha=scene_sha256(mesh),
                                     flight_proportions=m.report["flight_proportions"],
                                     stair_state=m.report["stair_inspection"].get("status"),
                                     depth_ratio=chosen)
        if key[0] in "ABDEGH":
            cameras=(Camera("perspective",(4.,-7.,5.3),(-1.0,.6,1.3),5.2,focal_px=620),
                     Camera("plan",(-1.0,.6,10),(-1.0,.6,0),5.0,(0,1,0)))
            row=Image.new("RGB",(1760,900),"#eaf0f5")
            dr=ImageDraw.Draw(row);font=ImageFont.truetype("DejaVuSans-Bold.ttf",25)
            dr.text((18,10),key,fill="#283947",font=font)
            for i,res in enumerate(render_views(mesh,cameras,width=510,height=350)):
                row.paste(Image.open(BytesIO(res.image_png)),(20+i*510,65))
            row.paste(section(mesh),(20,445))
            for i,v in enumerate((4,5)):
                img=annotated_render(paths,mesh,v,pose[v][0].camera).crop((0,347,405,807))
                img.thumbnail((375,450))
                xy=(1035+i*360,80)
                row.paste(img,xy)
                dr.text((xy[0],xy[1]+455),f"P{v}",fill="#263445",font=font)
            row.thumbnail((1600,850));row.save(out/f"{key}.jpg",quality=92)
    write_json(out/"masonry-assembly.json",report)
    return report


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--photos",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    run(args.photos,args.out)
