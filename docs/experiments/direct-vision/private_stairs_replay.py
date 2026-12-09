"""Private visual stair study; all photo landmarks and alternatives are external inputs.

Run with PYTHONPATH=backend and scipy/opencv. The fit reads only façade and eave
marks; stair marks are withheld and cannot update cameras or geometry. Views
missing an independent six-point fit may be inspected qualitatively instead.
"""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
from brickhouse.vision.frozen_camera import CameraPose
from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses


def load(p):
    return json.loads(Path(p).read_text())


def pose(row, size):
    return CameraPose(tuple(row["center"]), tuple(map(tuple,row["rotation_rows"])),
                      row["focal_px"] * size[0] / row["image_size"][0], tuple(size))


def corners(rect, m):
    l, b, r, t, _ = rect
    return [m(x,z) for x,z in [(l,t),(r,t),(l,b),(r,b)]]


def geometry(ref, shell, spec, checks):
    """Build semantic controls on actual edited geometry, in scene-relative units."""
    length, depth, h = ref["wall_shell"]
    win, left, right = shell["facades"]["garden"]["openings"]
    front = shell["facades"]["front"]["openings"]
    x, y, g = checks["projective_anchors"]["lower_foot"]
    _, turn, ztop = checks["projective_anchors"]["lower_top"]
    riser, tread = checks["riser"][0], checks["tread"][0]
    guard = spec["rail_height"]
    o = x - spec["lane_width"]
    garden = lambda u,z:[u*length,0,z*h]
    facade = lambda u,z:[length,u*depth,z*h]
    xyz = {"eave_left":[0,0,h],"eave_right":[length,0,h],
           "front_eave_left":[length,0,h],"front_eave_right":[length,depth,h]}
    xyz.update({f"win_{i}":p for i,p in enumerate(corners(win,garden))})
    xyz.update({f"door_{i}":p for i,p in enumerate(corners(left,garden)[:2]+corners(right,garden)[:2])})
    xyz.update({f"front_upper_{i}":p for i,p in enumerate(corners(front[1],facade))})
    xyz.update({f"front_lower_{i}":p for i,p in enumerate(corners(front[2],facade))})
    xyz.update({f"front_entry_{i}":p for i,p in enumerate(corners(front[-1],facade)[:2])})
    # Ends of the same parapet edge are one feature, not independent samples.
    xyz.update(outer_foot=[o,y,g+guard],outer_turn=[o,turn,ztop],
               inner_foot=[x,y,g+guard],inner_turn=[x,turn,ztop],
               lintel_bridge=checks["projective_anchors"]["portal_out_upper_outer"],
               jamb_foot=checks["projective_anchors"]["portal_out_bottom_outer"])
    for k in (1,2):
        xyz[f"step_{k}"]=[x,y+(k-1)*tread,g+k*riser]
        xyz[f"riser_{k}_bottom"]=[x,y+(k-1)*tread,g+(k-1)*riser]
    return xyz


def evaluate(manifest, base_cameras, ref, shell, candidates, out):
    items = {}
    priors = {}
    for name,row in manifest["views"].items():
        if "fit" not in row:
            continue
        def group(key):
            if key.startswith(("step_","riser_")): return "low-exposed-treads"
            if key.startswith("inner_"):return "inside-cheek"
            if key.startswith("outer_"):return "outside-cheek"
            if key in {"lintel_bridge","jamb_foot"}:return "portal-masonry"
            return key.rsplit("_",1)[0]
        fit, reserved = row["fit"],row["reserved"]
        items[name] = dict(fit=fit,reserved=reserved,groups={k:group(k) for k in [*fit,*reserved]})
        size = row["size"]
        # Broad shared focal grid, chosen before projection of reserved controls.
        priors[name] = dict(image_size=size, focal_px_options=[size[0]*f for f in (.95,1.22,1.55,1.84,2.18,2.6,3.04)],
                            center_bounds=row["center_bounds"],initial=pose(base_cameras[name],size))
    xyzs = {}
    traces = {}
    for name, cand in candidates.items():
        spec,checks = load(cand["spec"]),load(cand["checks"])
        stretch=np.asarray(cand.get("stretch",[1,1,1]),dtype=float)
        if stretch.shape!=(3,) or np.any(stretch <= 0):
            raise ValueError("positive scale factors only")
        xyzs[name]={k:(np.asarray(v)*stretch).tolist() for k,v in geometry(ref,shell,spec,checks).items()}
        gz=ref["functional"]["coordinates"]["ground_z"]
        ground=gz*stretch[2]
        tracks=[]
        for i,(r,t,n) in enumerate(zip(checks["riser"],checks["tread"],spec["steps"])):
            rise=r*stretch[2]
            giron=t*stretch[1-i]
            tracks.append([{"index":k+1,"relative_rise":float(rise),"relative_going":float(giron),
                            "top_elevation":float(ground+(k+1)*rise)} for k in range(n)])
            ground+=n*rise
        traces[name]={"flight_tracks":tracks,"visible_note":"Only risers 1–2 on P4 and nosing 1 on P5 can be associated.",
                      "not_independent_reference":True}
    result=compare_camera_hypotheses(xyzs,items,priors=priors,sigma_px=3.0,
                                      min_gain_px=2.0,max_group_regression_px=3.0)
    result["tracks"] = traces
    for name, runs in result["candidates"].items():
        for view,item in runs.items():
            if "camera" not in item:
                continue
            p=pose(item["camera"],priors[view]["image_size"])
            fit=items[view]["fit"]
            marks=items[view]["reserved"]
            uv,_=p.project([xyzs[name][k] for k in marks])
            item["reserved_projection"]={k:list(v) for k,v in zip(marks,uv)}
            uv_old,_=pose(base_cameras[view],priors[view]["image_size"]).project([xyzs[name][k] for k in marks])
            item["old_projection"]={k:list(v) for k,v in zip(marks,uv_old)}
            item["fit_observations"] = fit
            item["geometry_used"] = xyzs[name]
            item["observed"] = marks
    Path(out).write_text(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("manifest","cameras","reference","shell","candidates","output"):
        p.add_argument(key,type=Path)
    a=p.parse_args()
    evaluate(*[load(getattr(a,k)) for k in ("manifest","cameras","reference","shell","candidates")],a.output)
