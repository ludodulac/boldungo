"""Combine frozen 2D detections, cues and relative-depth proposals, locally.

This runner emits aggregate JSON only; geometry and pixel coordinates stay in
the local model artifacts. It does not infer a confirmed host or alter scenes.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from itertools import combinations
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image,ImageOps

from brickhouse.vision.architectural_decomposition import (
    CATALOG, Evidence, Part, Relation, decompose,
)
from brickhouse.vision.architectural_image_cues import part_cues, view_cues
from brickhouse.vision.structural_landmarks import detect_dark_apertures


ALTERNATIVES={
    "window":("door","unknown"),"door":("window","unknown"),"roof":("wall","unknown"),
    "roof_edge":("parapet","unknown"),"parapet":("guardrail","wall"),
    "guardrail":("parapet","unknown"),"step":("landing","unknown"),
    "landing":("deck","step"),"deck":("landing","parapet"),"post":("brace","wall"),
    "brace":("post","unknown"),"sidewalk":("terrain","unknown"),
    "terrain":("sidewalk","unknown"),"wall":("parapet","unknown"),
}
ALIASES={"stairs":"step","staircase":"step","stair":"step","railing":"guardrail",
         "support_post":"post","diagonal_brace":"brace","roof_eave":"roof_edge",
         "eave":"roof_edge","pavement":"sidewalk","roof_rim":"roof_edge",
         "wood_deck":"deck","decking":"deck","stair_step":"step","ground":"terrain"}


def ioa(a,b):
    common=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    area=(a[2]-a[0])*(a[3]-a[1])
    return common/area if area else 0.


def _size(box):
    return (box[2]-box[0])*(box[3]-box[1])


def collapse(candidates):
    accepted=[]
    for raw in sorted(candidates,key=lambda x:-x.get("score",0.)):
        role=str(raw["role"]).lower().replace(" ","_")
        role=ALIASES.get(role,role)
        if role not in CATALOG or role=="unknown":
            continue
        box=tuple(float(v) for v in raw["box_xyxy"])
        if (len(box)!=4 or not np.isfinite(box).all() or box[2]-box[0]<10 or box[3]-box[1]<10):
            continue
        same=next((x for x in accepted if min(ioa(x["box"],box),ioa(box,x["box"]))>=.60
                    and (role in x["roles"] or role in ALTERNATIVES.get(x["roles"][0],()))),None)
        if same:
            if role not in same["roles"]:
                same["roles"].append(role)
        else:
            accepted.append({"box":box,"roles":[role],"raw":raw})
    # Ensure dense facade windows cannot consume the entire per-view budget.
    counts=Counter()
    kept=[]
    for row in accepted:
        role=row["roles"][0]
        if counts[role] < (7 if role in {"window","door"} else 4):
            kept.append(row)
            counts[role]+=1
    return kept[:72]


def candidate_inputs(rgb, records):
    if records:
        return collapse(records)
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    h,w=rgb.shape[:2]
    # Rectangular darkness never votes for window vs door. It only opens both.
    return [{"box":tuple(np.asarray(r["box"])*[w,h,w,h]),
             "roles":["window","door"],"raw":{"threshold_count":r["threshold_count"]}}
            for r in detect_dark_apertures(gray) if r["threshold_count"]>=2][:12]


def relation(first,second,a,b,h):
    r=set(first.hypotheses)
    s=set(second.hypotheses)
    cx=(a[0]+a[2])/2
    horizontally_aligned=b[0]-.05*h<=cx<=b[2]+.05*h
    rail_near_edge=abs(a[3]-b[1])<=.16*h
    if r & {"window","door"} and "wall" in s and ioa(a,b)>=.68 and _size(a)<.55*_size(b):
        return "opens_in"
    if r & {"guardrail","parapet"} and s & {"deck","landing"} and horizontally_aligned and rail_near_edge:
        return "edge_of"
    if r & {"deck","landing"} and "post" in s:
        if b[1]>=a[1] and abs(a[3]-b[1])<.17*h and a[0]<=((b[0]+b[2])/2)<=a[2]:
            return "supported_by"
    if "step" in r and s & {"landing","deck"} and horizontally_aligned and abs(a[1]-b[3])<=.1*h:
        return "threshold_to"
    if "brace" in r and s & {"post","deck"} and ioa(a,b)>.14:
        return "braces"
    if "roof_edge" in r and "roof" in s and ioa(a,b)>.22:
        return "edge_of"
    if "sidewalk" in r and "terrain" in s and ioa(a,b)>.2:
        return "follows_grade"
    return None


def supported_region_cut(depth_audit):
    """Use a separate coarse challenge only to retain a contested hypothesis."""
    trials=[]
    for row in depth_audit.get("posthoc_reviewed_seams",[]):
        before=row["baseline_reviewed_share"]
        for side,values in row["alternative_upper_cuts"].items():
            if (values["reviewed_baseline_support_retained"]>=.90
                and values["reviewed_share"]-before>=.06):
                trials.append((values["reviewed_share"]-before,side))
    return max(trials) if trials else None


def build_view(rgb, tag, raw, depth, components, depth_audit=None):
    rows=candidate_inputs(rgb,raw)
    h,w=rgb.shape[:2]
    seed_parts,updated,diagnostics=[],[],[]
    for i,row in enumerate(rows):
        role=row["roles"][0]
        key=f"{tag}:{i+1:02d}"
        hypotheses=tuple(dict.fromkeys(row["roles"]+list(ALTERNATIVES.get(role,()))))
        statement=("open-vocabulary label proposal" if raw else "dark rectangle candidate, not an identified aperture")
        basics=(Evidence(key+":detect",tag,statement,"inferred" if raw else "proposed","role",
                         tuple(row["roles"]) if raw else ()),)
        cues=part_cues(rgb,row["box"],depth)
        ev=[Evidence(key+":shape",tag,"projected appearance, not physical measurements","observed","shape")]
        if cues.get("upright_edge_spacing") or cues.get("across_edge_spacing"):
            ev.append(Evidence(key+":repeat",tag,"repeated directions observed within one crop","observed","orientation"))
        if cues.get("relative_inverse_depth_rank") is not None:
            ev.append(Evidence(key+":depth",tag,"relative monocular depth, no physical size or plane alignment","inferred","dimension"))
        if row["raw"].get("materials"):
            ev.append(Evidence(key+":appearance",tag,"competing materials from appearance; no material confirmed","proposed","material"))
        p=Part(key,tag,hypotheses,basics,box=row["box"])
        seed_parts.append(p)
        updated.append(replace(p,evidence=basics+tuple(ev)))
        diagnostics.append({"role_proposal":role,"alternative_roles":hypotheses,"appearance":cues,
                            "detector_agreement":row["raw"].get("agreement"),"material_proposals":row["raw"].get("materials",[])})
    relations=[]
    for a,b in combinations(updated,2):
        for u,v in ((a,b),(b,a)):
            kind=relation(u,v,u.box,v.box,h)
            if kind:
                relations.append(Relation(u.id,v.id,kind,(Evidence(f"{u.id}:{v.id}:{kind}",tag,
                    "2D positioning is compatible, but ownership, contact and depth order remain unverified",
                    "inferred","relation"),)))
    # An externally proposed split is distinct evidence, not required for
    # every view and never used to assign an object solely by box containment.
    ids=[int(n) for n in np.unique(components) if n>0] if components is not None else []
    cuts=supported_region_cut(depth_audit or {})
    regions=len(ids)
    if regions>1 or cuts:
        keys=ids if regions>1 else (1,2)
        parts=[Part(f"{tag}:bank-{k}",tag,("wall","unknown"),(
            Evidence(f"{tag}:split",tag,"separate semantic/depth regions remain competing interpretations",
                     "inferred","ownership"),)) for k in keys]
        seed_parts.extend(parts)
        updated.extend(parts)
        for a,b in combinations(parts,2):
            relations.extend((Relation(a.id,b.id,"separate_building"),
                              Relation(a.id,b.id,"possible_identity")))
    return seed_parts,updated,relations,diagnostics,regions,cuts is not None



def audit(paths, *, detections=None, depth_dir=None):
    raw=detections or {}
    parts,later,relations,views=[],[],[],[]
    depth_audits={}
    if depth_dir and (depth_dir/"report.json").is_file():
        depth_audits={r["view"]:r for r in json.loads((depth_dir/"report.json").read_text())["views"]}
    cv.setNumThreads(1)
    for j,path in enumerate(paths,1):
        with Image.open(path) as im:
            rgb=np.asarray(ImageOps.exif_transpose(im).convert("RGB")).copy()
        code=f"P{j}"
        depth=ids=None
        if depth_dir:
            p=depth_dir/f"p{j}.npz"
            if p.exists():
                with np.load(p,allow_pickle=False) as d:
                    depth=np.asarray(d["depth"])
                    ids=np.asarray(d["component_ids"])
        image_record=raw.get(j,{})
        if image_record and (image_record.get("height"),image_record.get("width"))!=rgb.shape[:2]:
            raise ValueError(f"{code}: detector and source raster do not match")
        a,b,r,c,regions,cut=build_view(rgb,code,image_record.get("candidates"),depth,ids,depth_audits.get(j))
        parts.extend(a); later.extend(b); relations.extend(r)
        per=Counter(x["role_proposal"] for x in c)
        shadows=[x["appearance"].get("luminance_only_edge_fraction") for x in c
                 if x["appearance"].get("luminance_only_edge_fraction") is not None]
        curves=[x["appearance"].get("relative_inverse_depth_rank") for x in c
                if x["appearance"].get("relative_inverse_depth_rank") is not None]
        views.append({"view":code,"cue_summary":view_cues(rgb),"proposals_by_role":dict(per),
                      "proposed_regions_not_verified_buildings":regions,
                      "upper_split_alternative_kept":cut,
                      "detector_used":bool(image_record.get("candidates")),"local_depth_cues":len(curves),
                      "luminance_only_edge_fraction_median":float(np.median(shadows)) if shadows else None,
                      "repeated_axis_part_count":sum(bool(x["appearance"].get("upright_edge_spacing")
                              or x["appearance"].get("across_edge_spacing")) for x in c),
                      "material_proposals_not_certifications":Counter((k.get("material", k.get("label","unspecified")) if isinstance(k,dict) else str(k))
                             for x in c for k in x["material_proposals"])})
    first=decompose(parts,relations)
    revised=decompose(later,relations,previous=first)
    roles=Counter(x["preferred_role"] for x in revised["parts"].values())
    return {"scope":"aggregate audit; no photo, camera, coordinates or per-part identifiers",
            "model_can_commit_geometry":False,"owner_dimensions_used":0,"lego_changed":False,
            "views":views,"network":{"parts":len(parts),"relations":Counter(x.kind for x in relations),
            "candidate_assignments":len(revised["candidates"]),"roles_preferred_not_confirmed":roles,
            "relations_unresolved":len(revised["unresolved"]),"questions_reopened":len(revised["reevaluate"])}}


def compare_iterations(report):
    """Select a visual experiment without treating a better front as a global win."""
    variants=report["variants"]
    statuses={}
    for name in ("relief","rake","length"):
        model=variants[name]
        deltas=model["silhouette_delta"]
        p3=np.array([v for key,v in deltas.items() if key.startswith("P3")])
        primary_loss=float(-p3.min()) if len(p3) else None
        reasons=[]
        if primary_loss is not None and primary_loss>.02:
            reasons.append("garden contour noticeably regresses")
        if not model["annex_unchanged"]:
            reasons.append("annex geometry changes without independent support")
        if not model["unaltered_access"]:
            reasons.append("modeled access regresses")
        if not model["original_aperture_recess_geometry_unchanged"]:
            reasons.append("existing opening geometry changes")
        if reasons:
            status="rejected_keep_for_audit"
        elif name=="relief":
            status="visible_candidate_only"
        else:
            status="retain_as_unconfirmed_alternative"
            reasons.append("no better independent photographic support for ridge position")
        statuses[name]={"status":status,"reasons":reasons,
                        "worst_P3_contour_loss_fraction":max(0,primary_loss) if primary_loss is not None else None,
                        "canonical_replacement_authorized":False}
    return {"stages":["identify candidate facade parts","test relief with the previous envelope protected",
                      "test competing roof and longitudinal envelopes","inspect independent nuisance controls and annex"],
            "scope":"frozen approximate cameras; P3 not held out of the length hypothesis",
            "results":statuses,"metric_geometry_or_structure_validated":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detections",type=Path)
    parser.add_argument("--depth-dir",type=Path)
    parser.add_argument("--variants",type=Path,help="Frozen massing comparison JSON")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("photos",type=Path,nargs="+")
    a=parser.parse_args()
    boxes=None
    if a.detections:
        boxes={int(row["view"]):row for row in json.loads(a.detections.read_text())["views"]}
    out=audit(a.photos,detections=boxes,depth_dir=a.depth_dir)
    if a.variants:
        out["visual_comparison"]=compare_iterations(json.loads(a.variants.read_text()))
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
