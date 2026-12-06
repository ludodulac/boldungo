"""Offline phrase/resolution sensitivity of open-vocabulary architectural boxes."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

ROLES = {
    "building": ("house", "whole building"),
    "wall": ("wall", "exterior facade wall"),
    "window": ("window", "glazed exterior window"),
    "door": ("door", "outside entrance door"),
    "roof": ("roof", "pitched building roof"),
    "eave": ("roof edge", "eaves fascia"),
    "parapet": ("parapet", "solid low wall along stairs"),
    "steps": ("steps", "outdoor stair treads"),
    "landing": ("stair landing", "flat masonry platform at top of stairs"),
    "guardrail": ("railing", "deck safety guardrail"),
    "deck": ("wooden deck", "raised outdoor timber deck floor"),
    "post": ("support post", "vertical column supporting a deck"),
    "brace": ("diagonal brace", "diagonal wooden structural support"),
    "sidewalk": ("sidewalk", "paved footway beside a street"),
    "ground": ("ground", "surface of surrounding terrain"),
}
WEIGHT_SHA = "1a2412ef99bd74bcd3c2a246fa1e48581f8889a1300c9051974741314fc042f3"
EDGES = ((560,840),(704,1056))


def block_network(event, _):
    if event in {"socket.connect","socket.connect_ex","socket.getaddrinfo","socket.gethostbyname","socket.sendto"}:
        raise PermissionError("Offline audit does not make network requests")


def intersection_over_union(a,b):
    ax,ay,bx,by=map(float,a)
    cx,cy,dx,dy=map(float,b)
    span=max(0,min(bx,dx)-max(ax,cx))*max(0,min(by,dy)-max(ay,cy))
    area=(bx-ax)*(by-ay)+(dx-cx)*(dy-cy)-span
    return span/area if area>0 else 0.


def iou_candidates(a,b):
    return intersection_over_union(a["box_xyxy"],b["box_xyxy"])


def merge_runs(runs, minimum=.4):
    """Match only same-role hypotheses across distinct runs; score is not a probability."""
    clusters=[]
    for run,candidates in runs.items():
        seen=set()
        for d in sorted(candidates,key=lambda d:-d["score"]):
            if any(d["role"]==x["role"] and iou_candidates(d,x)>.65 for x in candidates
                   if x["score"]>d["score"]):
                continue
            pool=[(iou_candidates(d,ref),k) for k,(ref,_) in enumerate(clusters)
                  if k not in seen and ref["role"]==d["role"]]
            best,k=max(pool,default=(0,len(clusters)))
            if best<minimum:
                k=len(clusters)
                clusters.append((d,[]))
            clusters[k][1].append((run,d,best if best>=minimum else None))
            seen.add(k)
    output=[]
    for _,cluster in clusters:
        options=[d for _,d,_ in cluster]
        tags=[name for name,_,_ in cluster]
        # An actually proposed box, not a possibly misleading mean between objects.
        winner=max(options,key=lambda o:sum(iou_candidates(o,q) for q in options))
        agreement={"runs":tags,"count":len(tags),
                   "both_vocabularies":len(set(t[0] for t in tags))>=2,
                   "both_rasters":len(set(t[-1] for t in tags))>=2}
        output.append({**winner,"score":max(d["score"] for d in options),"agreement":agreement})
    return sorted(output,key=lambda d:(-d["agreement"]["count"],-d["score"],d["role"]))


def patch_indicators(image,candidate):
    """Visible color, aspect and line direction only; no material identification."""
    x0,y0,x1,y1=candidate["box_xyxy"]
    w,h=image.size
    x0,x1=np.clip([x0,x1],0,w).round().astype(int)
    y0,y1=np.clip([y0,y1],0,h).round().astype(int)
    if x1-x0<8 or y1-y0<8:
        return {},[]
    dx,dy=(x1-x0)*.10,(y1-y0)*.10
    patch=image.crop((x0+dx,y0+dy,x1-dx,y1-dy))
    patch.thumbnail((300,300))
    rgb=np.asarray(patch)
    if min(rgb.shape[:2])<4:
        return {},[]
    hsv=cv.cvtColor(rgb,cv.COLOR_RGB2HSV)
    med_h,med_s,med_v=map(float,np.median(hsv.reshape(-1,3),axis=0))
    warm=float(np.mean((hsv[...,0]>=5)&(hsv[...,0]<=31)&(hsv[...,1]>=40)))
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    lines=cv.createLineSegmentDetector().detect(gray)[0]
    cov=[0.,0.,0.]
    if lines is not None:
        for x,y,a,b in lines.reshape(-1,4):
            length=float(np.hypot(a-x,b-y))
            if length<max(gray.shape)*.055:
                continue
            angle=abs((np.degrees(np.arctan2(b-y,a-x))+90)%180-90)
            cov[0 if angle<=12 else 1 if angle>=78 else 2]+=length
    orient=None if max(cov)==0 else ["mostly_horizontal","mostly_vertical","inclined_or_mixed"][int(np.argmax(cov))]
    tags=[]
    if warm>=.43 and candidate["role"] in {"deck","post","brace","guardrail"}:
        tags=["timber_candidate","brown_paint_or_stain_alternative"]
    elif med_s<43 and med_v>84 and candidate["role"] in {"building","wall","parapet","landing","steps"}:
        tags=["render_or_painted_masonry_candidate","bare_concrete_or_stone_alternative"]
    return {"aspect_2d":round((x1-x0)/(y1-y0),3),"warm_pixel_fraction":round(warm,3),
            "dominant_line_orientation_2d":orient,"unknown_shadows_and_lighting":True},tags


def detect(detector, processor, image, vocab, size, threshold):
    import torch

    terms=[synonyms[vocab] for synonyms in ROLES.values()]
    translator={synonyms[vocab]:role for role,synonyms in ROLES.items()}
    processor.image_processor.size={"shortest_edge":size[0],"longest_edge":size[1]}
    text=". ".join(terms)+"."
    inputs=processor(images=image,text=text,return_tensors="pt")
    with torch.inference_mode():
        pred=detector(**inputs)
    result=processor.post_process_grounded_object_detection(
        pred,inputs["input_ids"],threshold=threshold,text_threshold=.24,
        target_sizes=[(image.height,image.width)])[0]
    labels=result["text_labels"] if "text_labels" in result else result["labels"]
    boxes=result["boxes"].tolist()
    scores=result["scores"].tolist()
    candidates=[]
    for label,box,score in zip(labels,boxes,scores,strict=True):
        if not isinstance(label,str):
            continue
        label=" ".join(label.lower().strip(" .").split())
        if label not in translator:
            continue
        x,y,a,b=box
        clamped=[max(0.,x),max(0.,y),min(float(image.width),a),min(float(image.height),b)]
        if clamped[2]-clamped[0]<6 or clamped[3]-clamped[1]<6:
            continue
        candidates.append({"role":translator[label],"box_xyxy":[round(v,1) for v in clamped],"score":round(float(score),4)})
    return candidates


def summarize(views):
    return {"view_count":len(views),"views":[{"view":r["view"],"runtime_seconds":r["runtime_seconds"],
            "per_run_roles":r["per_run_roles"],"union_role_counts":dict(Counter(c["role"] for c in r["candidates"])),
            "stability_role_counts":dict(Counter(c["role"] for c in r["candidates"]
                if c["agreement"]["both_vocabularies"] and c["agreement"]["both_rasters"])),
            "material_cue_counts":dict(Counter(t for c in r["candidates"] for t in c["materials"]))}
            for r in views]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--house",type=Path,nargs="+")
    parser.add_argument("--sceaux",type=Path,nargs="+")
    parser.add_argument("--herz",type=Path,nargs="+")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--private-scratch",type=Path)
    parser.add_argument("--threshold",type=float,default=.24)
    args=parser.parse_args()
    if not any((args.house,args.sceaux,args.herz)):
        parser.error("Provide at least one group of local files")
    if args.private_scratch is not None:
        args.private_scratch.parent.mkdir(parents=True,exist_ok=True)
        if subprocess.run(["git","-C",str(args.private_scratch.parent),"rev-parse","--is-inside-work-tree"],
                          capture_output=True,text=True).stdout.strip()=="true":
            parser.error("Scratch must be outside any Git checkout")
    with (args.model/"model.safetensors").open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=WEIGHT_SHA:
            parser.error("Model checkpoint checksum mismatch")
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
    sys.addaudithook(block_network)
    import torch
    from transformers import GroundingDinoForObjectDetection,GroundingDinoProcessor

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    cv.setNumThreads(1)
    processor=GroundingDinoProcessor.from_pretrained(args.model,local_files_only=True,use_fast=False)
    detector=GroundingDinoForObjectDetection.from_pretrained(
        args.model,local_files_only=True,use_safetensors=True).eval()
    sets={}
    output={"method":"GroundingDINO tiny; score and cross-prompt/raster consistency, not accuracy or geometry",
            "model_sha256":WEIGHT_SHA,"threads":2,"rasters":EDGES,"phrases":ROLES,"threshold":args.threshold,
            "owner_dimensions_used":0,"instance_membership_resolved":False,"sets":sets}
    for group,paths in (("house",args.house),("sceaux",args.sceaux),("herz",args.herz)):
        if not paths:
            continue
        views=[]
        for i,path in enumerate(paths,1):
            start=time.perf_counter()
            with Image.open(path) as raw:
                image=ImageOps.exif_transpose(raw).convert("RGB")
            runs={}
            for vocab,scale in product(range(2),repeat=2):
                k=f"{'AB'[vocab]}{scale}"
                runs[k]=detect(detector,processor,image,vocab,EDGES[scale],args.threshold)
            candidates=merge_runs(runs)
            for c in candidates:
                c["appearance_indicators"],c["materials"]=patch_indicators(image,c)
            row={"view":i,"width":image.width,"height":image.height,"candidates":candidates,
                 "runtime_seconds":round(time.perf_counter()-start,2),
                 "per_run_roles":{k:dict(Counter(c["role"] for c in ds)) for k,ds in runs.items()}}
            views.append(row)
            print(f"{group} {i}: {len(candidates)} candidate boxes after four passes",flush=True)
            if args.private_scratch and group=="house":
                # Atomic, and publish only to the explicitly requested local file.
                tmp=args.private_scratch.with_suffix(".writing")
                handle=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
                with os.fdopen(handle,"w") as f:
                    json.dump({"views":views,"complete":len(views)==len(paths)},f,allow_nan=False)
                tmp.replace(args.private_scratch)
        sets[group]=summarize(views)
        args.output.parent.mkdir(exist_ok=True,parents=True)
        args.output.write_text(json.dumps(output,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
