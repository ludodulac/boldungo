"""Improve inferred window alignment only when whole-window holdouts agree."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import numpy as np
from pydantic import ValidationError

from brickhouse.scene.models import ArchitecturalScene
from brickhouse.scene.photo_rectification import NormalizedImagePoint, PlanarPhotoRectification, rectify_point, _homography
from brickhouse.vision.structural_landmarks import detect_dark_apertures, repeated_window_grid

ROOT=Path(__file__).resolve().parents[1]
BENCH=ROOT/"frontend/benchmarks/real-house-5"


def proposals(gray, rect):
    points=[]
    h=_homography(rect)
    for row in detect_dark_apertures(gray):
        x1,y1,x2,y2=row["box"]
        try:
            center=rectify_point(rect,NormalizedImagePoint(x=(x1+x2)/2,y=(y1+y2)/2))
        except ValueError:
            continue
        def p(x,y):
            d=h[6]*x+h[7]*y+h[8]
            return (h[0]*x+h[1]*y+h[2])/d,(h[3]*x+h[4]*y+h[5])/d
        u0,v0=p(x1,y1)
        u1,v1=p(x2,y2)
        if min(u0,v0)<-.045 or max(u1,v1)>1.045:
            continue
        points.append({**row,"center":(center.x,center.y),"width":u1-u0,"height":v1-v0})
    return repeated_window_grid(points)


def fit_horizontal_grid(x, y, *, gain=.12):
    """Leave a whole landmark out, with fixed camera/plane and unchanged y."""
    if len(x)!=4 or len(y)!=4:
        raise ValueError("Expected one matched two-by-two grid.")
    x,y=np.asarray(x),np.asarray(y)
    if not np.isfinite(x).all() or not np.isfinite(y).all() or np.ptp(x)<.1:
        raise ValueError("Grid is not identifiable.")
    a=np.column_stack([x,np.ones(4)])
    before=np.abs(x-y)
    after=[]
    for i in range(4):
        other=np.arange(4)!=i
        slope,shift=np.linalg.lstsq(a[other],y[other],rcond=None)[0]
        after.append(abs(slope*x[i]+shift-y[i]))
    after=np.asarray(after)
    slope,shift=np.linalg.lstsq(a,y,rcond=None)[0]
    accept=(np.linalg.norm(after)<(1-gain)*np.linalg.norm(before)
            and max(after)<=max(before) and all(after<=before+.003)
            and .75<=slope<=1.25 and abs(shift)<=.12)
    return bool(accept),before,after,slope*x+shift


def experiment():
    import cv2

    read=lambda p: json.loads((BENCH/p).read_text(encoding="utf-8"))
    before=read("materialized-scene-v0.2.json")
    reference=read("front-width-scale-evidence.json")
    rect=PlanarPhotoRectification.model_validate(reference["rectification"])
    paths=sorted(BENCH.glob("0*-original.jpg"))
    manifest={x["photo_index"]:x["sha256"] for x in read("manifest.json")["photos"]}
    if len(paths)!=5 or any(hashlib.sha256(p.read_bytes()).hexdigest()!=manifest[i]
                           for i,p in enumerate(paths,1)):
        raise ValueError("Expected the five pinned original photographs.")
    imgs=[cv2.imread(str(p),cv2.IMREAD_GRAYSCALE) for p in paths]
    counts=[len(detect_dark_apertures(g)) for g in imgs]
    grid=proposals(imgs[rect.photo_index-1],rect)
    if not grid:
        raise RuntimeError("No confident unique front window grid. Scene preserved.")
    ids=[f"front-opening-{i}" for i in range(1,5)]  # existing Survey topology, not detector coordinates
    scene=deepcopy(before)
    volume=next(v for v in scene["volumes"] if v["id"]=="volume_main")
    w=volume["width"]["value"]
    by_id={o["id"]:o for o in scene["openings"]}
    group=[by_id[k] for k in ids]
    if any(o["type"]!="window" or o["facade"]!="front" or o["volume_id"]!=volume["id"]
           or o["source"]["kind"]!="inferred" for o in group):
        raise ValueError("The opening identities no longer match the reference topology.")
    model=np.array([(o["offset_horizontal"]+o["width"]/2)/w for o in group])
    observed=np.array([p["center"][0] for p in grid])
    global_ok,before_err,global_holdout,_=fit_horizontal_grid(model,observed)
    # The second trial decomposes the correction by independent window columns
    # rather than changing the whole grid when one holdout fails.
    heldout=before_err.copy()
    corrected=model.copy()
    column_checks=[]
    for col, idx in enumerate(([0,2],[1,3])):
        delta=(observed-model)[idx]
        trial=np.abs(delta-delta[::-1])
        accept=bool(np.all(trial<=.9*before_err[idx]) and np.all(np.abs(delta)<.08))
        column_checks.append({"column":col+1,"accepted":accept,"heldout_errors":trial.tolist()})
        if accept:
            corrected[idx]+=float(np.mean(delta))
            heldout[idx]=trial
    # Check against older frame annotations, not used to fit this trial. They
    # share the same photograph and plane, so this is not multi-view validation.
    refs={a["observation_id"]:a["region"] for a in reference["annotations"]}
    x_check=[]
    for ident in ids:
        box=refs[ident]
        p=NormalizedImagePoint(x=(box["x0"]+box["x1"])/2,y=(box["y0"]+box["y1"])/2)
        x_check.append(rectify_point(rect,p).x)
    check_before=np.abs(model-x_check)
    check_after=np.abs(corrected-x_check)
    if np.any(check_after>check_before+.001):
        raise ValueError("The estimated adjustment worsens a reference landmark.")
    for o,c,original in zip(group,corrected,model):
        if c==original:
            continue
        offset=round(float(c)*w-o["width"]/2,6)
        if not 0<=offset<=w-o["width"]:
            raise ValueError("Opening escapes the facade.")
        o["offset_horizontal"]=offset
        o["evidence"].append({"photo_index":rect.photo_index,
                              "observation":"Experimental horizontal placement: repeated pixel grid; fixed approximate wall rectification. Inferred, not surveyed."})
    front=[o for o in scene["openings"] if o["volume_id"]==volume["id"] and o["facade"]=="front"]
    from itertools import combinations
    for a,b in combinations(front,2):
        def ends(o,key,size):
            start=o[key]
            return start,start+o[size]
        def overlap(key,size):
            p,q=ends(a,key,size),ends(b,key,size)
            return min(p[1],q[1])-max(p[0],q[0])
        if overlap("offset_horizontal","width")>.001 and overlap("offset_vertical","height")>.001:
            raise ValueError("Candidate introduces or retains overlapping facade openings.")
    def model_issues(model):
        try:
            ArchitecturalScene.model_validate(model)
        except ValidationError as error:
            return [(str(e["loc"]),e["type"],e["msg"]) for e in error.errors()]
        return []
    baseline_issues=model_issues(before)
    if model_issues(scene)!=baseline_issues:
        raise ValueError("The candidate changed full-scene validation results.")
    return scene, {"aperture_candidates_per_image":counts,
        "evaluated_openings":ids,"photo_index":rect.photo_index,"fixed_photo_rectification":rect.id,
        "baseline_rms_facade_width_fraction":float(np.sqrt(np.mean(before_err**2))),
        "heldout_rms_facade_width_fraction":float(np.sqrt(np.mean(heldout**2))),
        "baseline_by_opening":before_err.tolist(),"heldout_by_opening":heldout.tolist(),
        "previous_frame_annotation_rms_before_after":[float(np.sqrt(np.mean(err**2))) for err in (check_before,check_after)],
        "trial_global_accepted":global_ok,"trial_global_heldout":global_holdout.tolist(),"columns":column_checks,
        "changed_openings":[o["id"] for o,c,x in zip(group,corrected,model) if c!=x],
        "role":"inferred_window_alignment","calibration":"approximate single plane only",
        "matches_across_views_certified":0,"retained_scene_issues":baseline_issues},grid


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True,help="New directory for candidate outputs.")
    args=parser.parse_args()
    scene,report,_=experiment()
    args.output.mkdir(parents=True,exist_ok=False)
    for name,obj in (("candidate.json",scene),("report.json",report)):
        (args.output/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
