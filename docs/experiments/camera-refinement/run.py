"""Private, local benchmark. Pass folder containing original resizes p3.jpg … p5.jpg.

The geometric inputs are those of 711964d. Photographic annotations are hand
located, interpreted silhouette/trim correspondences, with 4–12 px uncertainty.
No photos or overlays are written into the source tree. Render assets stay local.
"""
from pathlib import Path
import json
import sys
import cv2 as cv
import numpy as np
from brickhouse.vision.frozen_camera import error_summary, fit_camera_profile, image_line_candidates, look_at

image_dir, output = map(Path, sys.argv[1:])
output.mkdir(exist_ok=True, parents=True)
# House only, original scene. Roof approximated by top of the simplified wall
# as supplied; its physical overhang was not drawn in the 711964d reference.
host_xyz = [(-.85,-.014,4.50),(-.16,-.014,4.50),(-.85,-.014,3.43),(-.16,-.014,3.43),
            (-2.95,0,4.82),(4.74,0,4.82)]
host_groups=["upper_window"]*4+["host_eave_proxy"]*2

# Center and aim copied from old camera, after reflection y -> -y.
# Evaluated at same aspect with horizontal focal convention for before/after.
picks = {
    "p3": {"initial": ((8.45,-12.7,2.4),(1.0,-.76,2.25),43),
           "window": [(260,52),(297,50),(258,104),(295,104)],
           "eave": [(246,39),(492,26)], "sky_edge": [(249,38),(495,20)], "upright": [(490,52),(490,124)], "host_roi": (.30,.015,.74,.49),
           "hold":[("deck_corner", (4.55,-1.94,1.85), (453,202)),
                   ("post_top", (4.42,-1.74,1.69), (399,213)),
                   ("deck_window", (4.17,-.014,2.52), (444,132))]},
    "p4": {"initial": ((-5.7,-4.1,1.77),(-.04,-.92,1.76),30),
           "window": [(74,92),(119,119),(68,189),(110,214)],
           "eave": [(56,44),(245,219)], "sky_edge": [(59,37),(254,218)], "upright": [(245,222),(243,297)], "host_roi": (.08,.018,.92,.44),
           "hold":[("right_jamb", (0,-1.68,1.61), (187,365)),
                   ("outer_corner", (0,-1.94,1.61), (200,366))]},
    "p5": {"initial": ((-8.04,-7.95,2.04),(-.06,-.98,1.64),39),
           "window": [(157,184),(184,206),(152,245),(180,267)],
           "eave": [(146,150),(261,258)], "sky_edge": [(147,145),(268,256)], "upright": [(261,260),(261,321)], "host_roi": (.31,.19,.91,.46),
           "hold":[("right_jamb", (0,-1.68,1.61), (269,393)),
                   ("outer_corner", (0,-1.94,1.61), (280,394)),
                   ("stair_low_nosing", (-2.07,-3.26, .81/7), (220,552))]}
}

def line_inliers(candidates, witness, shape):
    """Rank against a manual line after generation; never used by detector."""
    a,b=np.asarray(witness)
    d=b-a
    l=np.linalg.norm(d)
    checked=[]
    for i, cand in enumerate(candidates,1):
        ps=np.asarray(cand["endpoints"])
        e=ps-a
        across=abs(e[:,0]*d[1]-e[:,1]*d[0])/l
        along=e@d/l
        pct=max(0.,min(l,max(along))-max(0.,min(along)))/l
        angle=abs(np.linalg.det(np.array([ps[1]-ps[0],d])))/(np.linalg.norm(ps[1]-ps[0])*l)
        checked.append({"rank":i,"line_distance_px":float(np.mean(across)),
                        "reference_overlap":float(pct),"parallel_sine":float(angle)})
    return [q for q in checked if q["line_distance_px"] <= max(6,.016*min(shape))
            and q["reference_overlap"] >= .25 and q["parallel_sine"] <= .15]

report = {}
for name, view in picks.items():
    img = cv.imread(str(image_dir / f"{name}.jpg"))
    if img is None:
        raise ValueError(f"{name} crop missing.")
    rgb = cv.cvtColor(img,cv.COLOR_BGR2RGB)
    h,w = img.shape[:2]
    initial = look_at(*view["initial"][:2], focal_px=w*view["initial"][2]/36, image_size=(w,h))
    host_uv=view["window"]+view["eave"]
    # Visible return/exposure decides which side the photo was taken on.
    # No module marker takes part in this prior. Ground-side y is shared.
    side=((4.74,-np.inf,0.),(np.inf,-.15,np.inf)) if name=="p3" else (
         (-np.inf,-np.inf,0.),(-2.95,-.15,np.inf))
    common=dict(groups=host_groups,image_size=(w,h),
              focal_px_options=np.linspace(.56*w,2.8*w,17),initial=initial,sigma_px=5.)
    unconstrained=fit_camera_profile(host_xyz,host_uv,**common)
    fitted=fit_camera_profile(host_xyz,host_uv,center_bounds=side,**common)
    if not fitted:
        raise RuntimeError(f"No positive-depth solution {name}.")
    selected, diag=fitted[0]
    name_hold, xyz, pixels = zip(*view["hold"],strict=True)
    full=image_line_candidates(rgb,top=12)
    coarse=image_line_candidates(rgb,roi=view["host_roi"],top=8)
    # Test the strongest edge as eave and four tallest pieces as verticals.
    # This is deliberately not manually matched: output is conditional on
    # those architectural interpretations, then challenged on reserved markers.
    axis_lines=[((1.,0.,0.),c["endpoints"]) for c in coarse["apparent_eaves"][:1]] + [
        ((0.,0.,1.),c["endpoints"]) for c in coarse["uprights"][:4]]
    directional=fit_camera_profile(host_xyz,host_uv,center_bounds=side,axis_lines=axis_lines,**common)
    direction_cam, direction_fit=directional[0]
    rs=dict(initial=initial.serializable(),fit=selected.serializable(),
         training_initial=error_summary(initial,host_xyz,host_uv,host_groups),training_fit=diag,
         held_initial=error_summary(initial,xyz,pixels,name_hold),
         held_fit=error_summary(selected,xyz,pixels,name_hold),
         focal_profile=[dict(focal_px=cam.focal_px, center=cam.center, robust_cost=dg["robust_cost"],
                        fit_rms_px=dg["rms_px"], held_rms_px=error_summary(cam,xyz,pixels)["rms_px"])
                        for cam,dg in sorted(fitted,key=lambda m:m[0].focal_px)],
         full_eave_hits=line_inliers(full["apparent_eaves"],view["sky_edge"],img.shape[:2]),
         coarse_eave_hits=line_inliers(coarse["apparent_eaves"],view["sky_edge"],img.shape[:2]),
         coarse_far_upright_hits=line_inliers(coarse["uprights"],view["upright"],img.shape[:2]),
         directional_fit=direction_cam.serializable(),directional_training=direction_fit,
         directional_held=error_summary(direction_cam,xyz,pixels,name_hold),
         directional_lines_counts=[min(1,len(coarse["apparent_eaves"])),min(4,len(coarse["uprights"]))],
         coarse_uprights_count=len(coarse["uprights"]),
         coarse_eave_count=len(coarse["apparent_eaves"]))
    free, fd = unconstrained[0]
    rs.update(unconstrained=free.serializable(),unconstrained_training=fd,
        unconstrained_held=error_summary(free,xyz,pixels,name_hold),
        status="reject_pose_on_held_controls" if rs["held_fit"]["rms_px"]>=rs["held_initial"]["rms_px"]
            else "candidate_not_geometric_validation")
    report[name]=rs
    for what, cue_list in [("automatic", coarse)]:
        overlay=img.copy()
        for key,bgr in (("apparent_eaves",(25,228,254)),("uprights",(230,195,40))):
            for i,cand in enumerate(cue_list[key],1):
                a,b=np.round(cand["endpoints"]).astype(int)
                cv.line(overlay,a,b,bgr,2,cv.LINE_AA)
                cv.putText(overlay,str(i),(a+b)//2,cv.FONT_HERSHEY_SIMPLEX,.45,bgr,1,cv.LINE_AA)
        cv.imwrite(str(output/f"{name}-{what}.jpg"),overlay)
    for what, obj in (("before",initial),("fit",selected),("direction-fit",direction_cam)):
        overlay=img.copy()
        for expected, world, color in [(host_uv,host_xyz,(255,195,50)),(pixels,xyz,(60,236,215))]:
            uv, depths=obj.project(world)
            for x,y,z in zip(expected,uv,depths,strict=True):
                x,y=tuple(np.round(x).astype(int)),tuple(np.round(y).astype(int))
                cv.circle(overlay,x,4,color,-1,cv.LINE_AA)
                if z>0:
                    cv.line(overlay,x,y,color,1,cv.LINE_AA)
                    cv.drawMarker(overlay,y,color,cv.MARKER_CROSS,9,1,cv.LINE_AA)
        cv.imwrite(str(output/f"{name}-{what}.jpg"),overlay)
print(json.dumps(report,indent=2))
