"""Public proof of concept: multimodal whole-house proposals and local refinement.

Photo landmarks are declared in the assay JSON, not automatically detected.
The held centres are not used in fitting or candidate selection. Since the wall
quadrangle in the held image is supplied, this is a *conditional* test of
relative façade layout, not camera recovery, global scale, or depth.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from brickhouse.vision.building_mass import build_model, question_choices, rank_candidates, semantic_tracks, write_obj

UNIT_QUAD = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], np.float32)


def quad_transform(quad):
    """Left-bottom, right-bottom, right-top, left-top in a fixed display raster."""
    q = np.array(quad, np.float32)
    if q.shape != (4, 2) or not np.isfinite(q).all() or not cv.isContourConvex(q):
        raise ValueError("invalid wall outline")
    return cv.getPerspectiveTransform(q, UNIT_QUAD)


def warp(points, matrix):
    return cv.perspectiveTransform(np.array(points, np.float64).reshape(-1, 1, 2), matrix).reshape(-1, 2)


def matching_fragments(controls, patches, frame):
    """Reuse only well-supported planar patches in the annotated home façade.

    The older learner stores boxes normalized in the original image, not the
    report montage. Require unique image association by both overlap and margin.
    Fragment depth is not transplanted into an unregistered reference frame.
    """
    X,Y,W,H=frame
    view=int(controls["view"][1:])
    supported=[]
    boxes=[]
    for box2d in controls["boxes"]:
        a=np.array(box2d)
        candidates=[]
        for p in patches:
            if p["view"]!=view or p["role"] not in ("window","door","French_door","french_door","pedestrian_door"):
                continue
            if p["planarity"]<.82 or p["plane_relative_error"]>.035:
                continue
            q=np.array(p["box"])*[W,H,W,H]+[X,Y,X,Y]
            overlap=np.prod(np.maximum(0,np.minimum(a[2:],q[2:])-np.maximum(a[:2],q[:2])))
            union=np.prod(a[2:]-a[:2])+np.prod(q[2:]-q[:2])-overlap
            if union > 0 and overlap/union > .53:
                candidates.append((overlap/union,p["id"],q))
        candidates.sort(key=lambda x:(-x[0],x[1]))
        if candidates and (len(candidates)==1 or candidates[0][0]-candidates[1][0]>.09):
            i,oid,q=candidates[0]
            supported.append({"fragment":oid,"iou":round(float(i),4)})
            boxes.append(.50*q+.50*a)
        else:
            supported.append(None)
            boxes.append(a)
    totals={v["fragment"] for v in supported if v is not None}
    if len(totals)!=sum(v is not None for v in supported):
        return controls["boxes"],[None]*len(boxes)  # no double attribution
    return boxes,supported


def reading_boxes(boxes, outline):
    m = quad_transform(outline)
    for x, y, a, b in boxes:
        rect = warp([(x, y), (a, y), (a, b), (x, b)], m)
        mid = warp([((x+a)/2, (y+b)/2)], m)[0]
        u, z = mid
        w, h = np.ptp(rect, axis=0)
        yield tuple(map(float, (u, z, w, h)))


def measurement(model, controls, ids):
    q = controls["quad"]
    inverse = np.linalg.inv(quad_transform(q))
    diag = float(np.linalg.norm(np.ptp(q, axis=0)))
    if diag <= 0 or len(ids) != len(controls["centres"]):
        raise ValueError("invalid held centres")
    indexed = {o["id"]: o["rectangle"] for o in model["openings"]}
    out = {}
    for key, observed in zip(ids, controls["centres"]):
        if key not in indexed:
            out[key] = None
            continue
        a, b, low, high = indexed[key]
        p = warp([((a+b)/2/model["spec"]["width"], (low+high)/2/model["spec"]["height"])], inverse)[0]
        out[key] = round(float(np.linalg.norm(p-observed))/diag*100, 4)
    return out


def experiment_decision(before, after, tolerance=1.0):
    """Report a guarded choice, not a held-out accuracy estimate after selection."""
    if not before or before.keys()!=after.keys() or any(v is None for v in [*before.values(),*after.values()]):
        return "insufficient_controls"
    if any(after[k]-before[k]>tolerance for k in before):
        return "retain_descending_due_to_regression"
    return "hybrid_supported_locally" if sum(after.values())<sum(before.values()) else "retain_descending"


def box(item):
    x, X, y, Y, z, Z = item["bounds"]
    if not (x < X and y < Y and z < Z):
        raise ValueError(f"degenerate box: {item['id']}")
    return dict(id=item["id"], role=item["role"], status=item["status"],
                vertices=[(a,b,c) for c in (z,Z) for (a,b) in ((x,y),(X,y),(X,Y),(x,Y))],
                faces=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])


def opening_mesh(o, spec):
    a, b, z, Z = o["rectangle"]
    W,D = spec["width"]/2, spec["depth"]/2
    pts = {
        "south": [(-W+a,-D),(-W+b,-D)],
        "east": [(W,-D+a),(W,-D+b)],
        "north": [(W-a,D),(W-b,D)],
        "west": [(-W,D-a),(-W,D-b)],
    }[o["side"]]
    return {"id": o["id"]+"-surface", "role":spec["labels"][o["id"]], "status":"assumed",
            "vertices":[(*pts[0],z),(*pts[1],z),(*pts[1],Z),(*pts[0],Z)],"faces":[(0,1,2,3)]}


def solve(k, data, folder, fragments=None):
    supported = []
    boxes = None
    if fragments and data.get("controls") and data.get("training_frame"):
        boxes,supported=matching_fragments(data["controls"]["training"],fragments["patches"],data["training_frame"])
    w,d,h = data["size"]
    keys = [x[0] for x in data.get("landmarks", [])]
    def spec(label, dims, roof, use_survey=False):
        w,d,h = dims
        values = data.get("landmarks", [])
        if use_survey and data.get("controls"):
            ctl = data["controls"]["training"]
            measured = list(reading_boxes(boxes if boxes is not None else ctl["boxes"],ctl["quad"]))
            if len(measured) != len(values):
                raise ValueError("one training box is required for every front landmark")
            values = [(v[0],v[1],*m) for v,m in zip(values,measured)]
        openings, labels = [], {}
        entries = [(p,t,"south",u,z,b,dh) for p,t,u,z,b,dh in values]
        entries += data.get("secondary_openings", [])
        for name, kind, side, u,z,b,dh in entries:
            if side == "south" and name in data.get("front_at_grade",[]) and use_survey:
                dh += max(0,z-dh/2); z=dh/2
            # Enlarged rectangle never crosses shell boundaries or eave.
            low,high = max(0,z-dh/2), min(.997,z+dh/2)
            a,B = max(.001,u-b/2), min(.999,u+b/2)
            if high<=low or a>=B: continue
            factor = w if side in ("south","north") else d
            openings.append(dict(id=name,side=side,u=(a+B)*factor/2,z=low*h,
                                 width=(B-a)*factor,height=(high-low)*h,status="deduced"))
            labels[name] = kind
        rise = data["rise"] if roof == data["roof"] else max(.8,data["rise"]*.85)
        return dict(id=label,width=w,depth=d,height=h,roof={"kind":roof,"rise":rise,"axis":data["axis"],
                    "status":"deduced" if label!="variante" else "assumed"},sides=data["sides"],
                    levels=[z*h/data["size"][2] for z in data["levels"]],openings=openings,labels=labels)

    s = spec("descendante",data["size"],data["roof"])
    t = spec("variante",data["alt"],data["alt_roof"])
    if data.get("alt_axis"): t["roof"]["axis"]=data["alt_axis"]
    competing = [s,t]
    if data.get("ambiguous_depth") is not None:
        ambiguous = spec("profondeur-alternative",[w,data["ambiguous_depth"],h],data["roof"])
        competing.append(ambiguous)
    hybrid = spec("hybride",data["size"],data["roof"],True)
    cues = [dict(source="lecture commune des cinq images",group="multimodal",property=p,value=v,weight=1)
            for p,v in (("roof.kind",data["roof"]),("width/depth",data["cue_ratio"]),("height/width",data["cue_height"]))]
    if data.get("roof") != "flat":
        cues.append(dict(source="pignon et rive observés",group="multimodal",property="roof.axis",value=data["axis"],weight=1))
    candidates = rank_candidates(competing,cues)
    tracks = semantic_tracks([dict(view=v,kind=t,descriptor=n,side=e) for v,t,n,e in data.get("tracks",[])])
    folder.mkdir(parents=True,exist_ok=True)
    stats = {"case":k,"label":data["label"],"candidates":candidates,"tracks":tracks,"notes":data["notes"]}
    stats["matched_fragments"]=supported
    stats["questions"] = question_choices(competing,cues)
    for p in [*competing,hybrid]:
        model = build_model(p)
        original = p["id"] != "variante"
        if original:
            additions = copy.deepcopy(data.get("extras",[]))
            ratio = p["depth"]/s["depth"]
            for item in additions:
                item["bounds"][2:4] = [y*ratio for y in item["bounds"][2:4]]
        else:
            additions = data.get("alt_extras",[])
        # These volunteered shapes are schematic prior geometry, not an
        # assertion of inferred solid/void beyond the photos.
        model["meshes"] += [box(i) for i in additions]
        model["meshes"] += [opening_mesh(o,p) for o in model["openings"] if p["labels"].get(o["id"]) not in ("void","passage")]
        for m in model["meshes"]:
            colors = data.get("colors",{})
            if m["id"] in colors or m["role"] in colors:
                m["color"] = colors.get(m["id"],colors.get(m["role"]))
        model["spec"] = p
        write_obj(model, folder/(p["id"]+".obj"))
        (folder/(p["id"]+".json")).write_text(json.dumps(model,ensure_ascii=False,indent=2)+"\n")
        metric = measurement(model,data["controls"]["reserve"],keys) if p["id"] in ("descendante","hybride") and data.get("controls") else {}
        stats[p["id"]] = dict(meshes=len(model["meshes"]),opening_layout_error_percent=metric,
                              rejected=model["rejected_openings"],unknown=model["unknowns"])
    stats["decision"]=experiment_decision(stats["descendante"]["opening_layout_error_percent"],
                                          stats["hybride"]["opening_layout_error_percent"])
    (folder/"score.json").write_text(json.dumps(stats,ensure_ascii=False,indent=2)+"\n")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readings",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--fragments",type=Path)
    a=parser.parse_args()
    readings=json.loads(a.readings.read_text())
    for k,d in readings.items():
        p=a.fragments/k/"geometry.json" if a.fragments else None
        print(json.dumps(solve(k,d,a.output/k,json.loads(p.read_text()) if p and p.exists() else None),ensure_ascii=False))


if __name__=="__main__":
    main()
