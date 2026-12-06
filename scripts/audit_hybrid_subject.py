"""Aggregate offline building/context benchmark; exports no images, crops or masks."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image,ImageOps

from brickhouse.vision.hybrid_subject import estimate_subject, load_local_ade20k


PROVENANCE={
    "repository":"nvidia/segformer-b0-finetuned-ade-512-512",
    "revision":"489d5cd81a0b59fab9b7ea758d3548ebe99677da",
    "weights_sha256":"6ae39addd01de6b1b8bde2cf677d43a5cd733424b8d186de3f95d1c51fee23f9",
    "config_sha256":"209caa9091e4632f7c8883c11170cd08ad29af68b23c09590aa4a5befb1a2a7f",
}


def fraction(a,b):
    if b==0:
        return None
    return round(float(a)/float(b),5)


def audit(proposal, review):
    shape=proposal.subject_mask.shape
    y,x=shape
    approx=proposal.subject_mask
    result={
        "proposal_status":proposal.status,
        "heuristic_confidence":proposal.confidence,
        "subject_frame_fraction":fraction(approx.sum(),x*y),
        "ground_frame_fraction":fraction(proposal.ground_context_mask.sum(),x*y),
        "context_frame_fraction":fraction(proposal.context_mask.sum(),x*y),
        "sky_frame_fraction":fraction(proposal.sky_mask.sum(),x*y),
    }
    for role,coords in (("protected_crop",proposal.crop_xyxy),("focus_crop",proposal.focus_crop_xyxy)):
        x0,y0,x1,y1=coords
        roi=np.s_[y0:y1,x0:x1]
        one={"frame_fraction":fraction((x1-x0)*(y1-y0),x*y),
             "subject_fraction_retained":fraction(approx[roi].sum(),approx.sum()),
             "ground_fraction_retained":fraction(proposal.ground_context_mask[roi].sum(),proposal.ground_context_mask.sum())}
        if review is not None:
            one["reviewed_region_fraction_retained"]=fraction(review[roi].sum(),review.sum())
        result[role]=one
    if review is not None:
        inside=np.count_nonzero(review & approx)
        result["subject_fraction_inside_reviewed_region"] = fraction(inside, approx.sum())
        result["reviewed_region_fraction_inside_subject"] = fraction(inside, review.sum())
        result["context_fraction_inside_reviewed_region"] = fraction((proposal.context_mask&review).sum(),review.sum())
    return result


def reviewed_region(shape,index):
    # This is deliberately called after inference. Historic polygons are broad
    # search zones, not ground-truth segmentation or owner measurements.
    import cv2 as cv
    from scripts.audit_independent_sfm import HOUSE_REGIONS
    (tw,th),vertices=HOUSE_REGIONS[index]
    h,w=shape
    if abs(w/h-tw/th)>.01:
        raise ValueError("Reviewed shapes do not match known photo framing/order")
    p=np.asarray(vertices)*np.asarray([w/tw,h/th])
    m=np.zeros(shape,np.uint8)
    cv.fillPoly(m,[np.round(p).astype(np.int32)],1)
    return m!=0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--review-house-regions",action="store_true")
    parser.add_argument("--dataset-label",required=True)
    parser.add_argument("photos",type=Path,nargs="+")
    args=parser.parse_args()
    if args.review_house_regions and len(args.photos)!=5:
        raise ValueError("Reviewed regions require the ordered five-view sample")
    segment=None
    if args.model_dir:
        import torch
        torch.set_num_threads(2)
        for key,file in (("weights_sha256","model.safetensors"),("config_sha256","config.json")):
            actual=hashlib.sha256((args.model_dir/file).read_bytes()).hexdigest()
            if actual!=PROVENANCE[key]:
                raise ValueError("Audited checkpoint/config SHA-256 mismatch")
        segment=load_local_ade20k(args.model_dir)
    rows=[]
    for i,path in enumerate(args.photos):
        with Image.open(path) as im:
            rgb=np.asarray(ImageOps.exif_transpose(im).convert("RGB"))
        proposals={"line_color":estimate_subject(rgb)}
        if segment:
            proposals["semantic"]=estimate_subject(rgb,semantic_labels=segment(rgb))
        review=reviewed_region(rgb.shape[:2],i) if args.review_house_regions else None
        rows.append({"view":i+1,"methods":{method:audit(p,review) for method,p in proposals.items()}})
    data={"dataset":args.dataset_label,
          "local_only":True,"annotated_input_used":False,"owner_dimensions_used":False,
          "reviewed_polygons_are_broad_search_regions_not_ground_truth":args.review_house_regions,
          "semantic_checkpoint":PROVENANCE if segment else None,"views":rows}
    args.output.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
