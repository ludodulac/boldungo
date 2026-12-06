"""Offline Depth Anything / SegFormer / line decomposition. Output stays outside Git."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from brickhouse.vision.hybrid_subject import load_local_ade20k

MODELS = {
    "depth": "https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf",
    "semantic": "https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512",
}
# ADE20K, zero based. Use context separately, and distinguish detected from
# inferred. Windows/doors are candidate openings, not recognized identities.
SEMANTICS = {0: "wall", 1: "building", 2: "sky", 3: "floor", 6: "road",
             9: "grass", 11: "sidewalk", 8: "opening_window", 13: "ground",
             14: "opening_door", 25: "house", 42: "column", 58: "opening_door",
             53: "step_or_stair", 59: "step_or_stair", 121: "step_or_stair", 38: "railing",
             46: "ground", 52: "path", 91: "path", 94: "ground"}


def deny_network(event, _):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.connect_ex",
                 "socket.gethostbyname", "socket.sendto"}:
        raise PermissionError("This audit cannot transmit any input.")


def norm_depth(z):
    lo, hi = np.quantile(z, [.05, .95])
    scale = max(float(hi - lo), 1e-8)
    return ((z - lo) / scale).astype(np.float32)


def depth_repeatability(a, b, region):
    a, b = norm_depth(a), norm_depth(b)
    ar, br = a[region], b[region]
    if len(ar)<40:
        return None
    diff = np.abs(ar-br)
    x, y = ar-ar.mean(), br-br.mean()
    den = max(float(np.linalg.norm(x)*np.linalg.norm(y)),1e-8)
    return {"pixels":len(ar),"correlation":round(float(x@y)/den,4),
            "median_abs_delta":round(float(np.median(diff)),4),
            "p90_abs_delta":round(float(np.quantile(diff,.9)),4)}


def load_local_depth(model_dir):
    import torch
    from transformers import AutoImageProcessor, DepthAnythingForDepthEstimation
    model_dir=str(model_dir.resolve())
    settings=dict(local_files_only=True,trust_remote_code=False)
    processor=AutoImageProcessor.from_pretrained(model_dir,**settings)
    model=DepthAnythingForDepthEstimation.from_pretrained(model_dir,use_safetensors=True,**settings).eval()
    def infer(rgb, edge=518):
        # Keep aspect and patch divisibility. Raster scale is explicit and
        # normalized back to input shape before comparing.
        h,w=rgb.shape[:2]
        sh,sw=[max(28,round(v*edge/max(w,h)/14)*14) for v in (h,w)]
        im=cv.resize(rgb,(sw,sh),interpolation=cv.INTER_AREA if max(w,h)>=edge else cv.INTER_LINEAR)
        with torch.inference_mode():
            inp=processor(images=im,do_resize=False,return_tensors="pt")
            depth=model(**inp).predicted_depth[0].cpu().numpy()
        if not np.isfinite(depth).all():
            raise ValueError("Non-finite depth")
        return cv.resize(depth,(w,h),interpolation=cv.INTER_LINEAR).astype(np.float32)
    return infer


def seam_hypotheses(rgb, semi, depth, challenge):
    """Treat an upright depth/color edge as ambiguous, never as a property line."""
    h,w=rgb.shape[:2]
    scale=min(1.,768/max(h,w))
    sw,sh=round(w*scale),round(h*scale)
    im=cv.resize(rgb,(sw,sh),interpolation=cv.INTER_AREA)
    label=cv.resize(semi,(sw,sh),interpolation=cv.INTER_NEAREST)
    ds,cs=(norm_depth(cv.resize(q,(sw,sh),interpolation=cv.INTER_AREA)) for q in (depth,challenge))
    # A thin frame/opening stays part of the building for support sampling.
    supports=np.isin(label,[0,1,8,14,25,42,58])
    lsd=cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(cv.cvtColor(im,cv.COLOR_RGB2GRAY))[0]
    if lsd is None:
        return [],np.zeros((h,w),np.uint8)
    lab=cv.cvtColor(im,cv.COLOR_RGB2LAB).astype(float)
    rows=[]
    for xa,ya,xb,yb in lsd[:,0]:
        if ya>yb:
            xa,ya,xb,yb=xb,yb,xa,ya
        dx,dy=xb-xa,yb-ya
        if dy<.13*sh or abs(dx)>.45*dy:
            continue
        take=np.linspace(.13,.87,25)
        x,y=np.rint(xa+take*dx).astype(int),np.rint(ya+take*dy).astype(int)
        delta=max(4,round(.025*sw))
        xl,xr=x-delta,x+delta
        valid=(xl>=0)&(xr<sw)&(y>=0)&(y<sh)
        if sum(valid)<20:
            continue
        l,r,y=xl[valid],xr[valid],y[valid]
        good=supports[y,l]&supports[y,r]
        if good.sum()<16:
            continue
        l,r,y=l[good],r[good],y[good]
        dj,ej=ds[y,l]-ds[y,r],cs[y,l]-cs[y,r]
        d,e=float(np.median(dj)),float(np.median(ej))
        chroma=float(np.median(np.linalg.norm(lab[y,l,1:]-lab[y,r,1:],axis=-1)))
        sign=float(np.mean((np.sign(dj)==np.sign(ej))&(np.sign(dj)==np.sign(d))))
        if min(abs(d),abs(e))<.055 or sign<.73:
            continue
        # Require sustained discontinuity, not merely one vegetation pixel.
        strength=min(abs(d),abs(e))*sign*(dy/sh)
        slope=float(dx/dy)
        xhalf=float(xa+(sh*.5-ya)*slope)
        if not .12*sw<xhalf<.88*sw:
            continue
        roof_probe_y=max(1,int(ya-.11*sh))
        edge_x=int(round(xa+(roof_probe_y-ya)*slope))
        roof_gap=False
        if delta<edge_x<sw-delta:
            labe=label[roof_probe_y,edge_x-delta:edge_x+delta+1]
            roof_gap=bool(labe[len(labe)//2]==2 and np.any(np.isin(labe[:delta],[0,1,25]))
                          and np.any(np.isin(labe[-delta:],[0,1,25])))
        rows.append({"segment_xyxy_native": [float(q/scale) for q in (xa,ya,xb,yb)],
                     "depth_jump":[round(d,4),round(e,4)],"polarity_agreement":round(sign,3),
                     "color_boundary_chroma":round(chroma,2),"roof_sky_gap_witness":roof_gap,
                     "support_samples":int(good.sum()),"score":round(float(strength),5),
                     "alternatives":["different constructions","return of the same building",
                                     "occlusion or learned depth edge"],
                     "ownership":"unknown","x_at_center":xhalf/sw})
    rows.sort(key=lambda r:r["score"],reverse=True)
    kept=[]
    for row in rows:
        if all(abs(row["x_at_center"]-x["x_at_center"])>.07 for x in kept):
            kept.append(row)
        if len(kept)==3:
            break
    ids=np.zeros((h,w),np.uint8)
    main=np.isin(semi,[0,1,8,14,25,42,58])
    ids[main]=1
    # Second region is only emitted for a distinct sky separator; across
    # touching projections, the proposed seam stays a review prompt.
    if len(kept) and kept[0]["roof_sky_gap_witness"]:
        x0,y0,x1,y1=kept[0]["segment_xyxy_native"]
        xx=x0+(np.arange(h)-y0)*(x1-x0)/(y1-y0)
        right=np.arange(w)[None,:]>xx[:,None]
        ids[main&right]=2
    return kept,ids


def audit_image(path, infer, segment):
    with Image.open(path) as src:
        rgb=np.asarray(ImageOps.exif_transpose(src).convert("RGB"))
    sem=segment(rgb)
    a=infer(rgb,518)
    b=infer(np.ascontiguousarray(rgb[:,::-1]),392)[:,::-1]
    build=np.isin(sem,[0,1,8,14,25,42,58])
    seams,components=seam_hypotheses(rgb,sem,a,b)
    hist=np.bincount(sem.ravel(),minlength=150)
    visible={SEMANTICS[i]: round(sum(int(hist[k]) for k in SEMANTICS if SEMANTICS[k]==SEMANTICS[i])/sem.size,4)
             for i in SEMANTICS if hist[i]>=.001*sem.size}
    return a,sem,build,components,{"sizes_wh":[rgb.shape[1],rgb.shape[0]],
        "relative_depth_repeatability":depth_repeatability(a,b,build),
        "semantic_area_candidates":visible,"construction_seam_proposals":seams,
        "distinct_regions_proposed":int(components.max()),
        "scale":"relative inverse depth, no absolute dimensions",
        "flip_and_resolution_changed_together":True}


def compare_reviewed_upper_split(mask, reviewed, seam):
    """Report each possible side independently, never use review to fit the line."""
    h,w=mask.shape
    x0,y0,x1,y1=seam
    x=x0+(np.arange(h)-y0)*(x1-x0)/(y1-y0)
    right=np.arange(w)[None,:]>x[:,None]
    upper=np.arange(h)[:,None]<max(y1,.43*h)
    n=int(mask.sum()); watched=int((mask&reviewed).sum())
    scores={}
    for name,side in (("right",right),("left",~right)):
        proposal=mask&np.where(upper,side,True)
        count=int(proposal.sum())
        overlap=int((proposal&reviewed).sum())
        scores[name]={"reviewed_share":round(overlap/max(count,1),4),
                      "reviewed_baseline_support_retained":round(overlap/max(watched,1),4)}
    return {"baseline_reviewed_share":round(watched/max(n,1),4),"alternative_upper_cuts":scores,
            "calibrated_ownership":False}


def house_reviewed_region(view, shape):
    from scripts.audit_independent_sfm import HOUSE_REGIONS
    (rw,rh),vertices=HOUSE_REGIONS[view-1]
    h,w=shape
    if abs(w/rw-h/rh)>.025*max(w/rw,h/rh):
        raise ValueError("Reviewed coarse region does not match photo framing.")
    mask=np.zeros(shape,np.uint8)
    xy=np.rint(np.asarray(vertices)*[w/rw,h/rh]).astype(np.int32)
    cv.fillPoly(mask,[xy],1)
    return mask.astype(bool)


def git_worktree(path):
    return subprocess.run(["git","-C",str(path),"rev-parse","--is-inside-work-tree"],
                          capture_output=True,text=True).stdout.strip()=="true"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depth-model",type=Path,required=True)
    parser.add_argument("--semantic-model",type=Path,required=True)
    parser.add_argument("--set",action="append",nargs="+",required=True,
                        metavar=("TAG","PHOTO"),help="Repeat per group")
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--reviewed-house-regions",action="store_true",help="Posthoc only, for the five native house photos")
    args=parser.parse_args()
    args.scratch.mkdir(parents=True,exist_ok=True)
    if git_worktree(args.scratch):
        parser.error("Use a scratch directory outside Git")
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
    sys.addaudithook(deny_network)
    import torch
    torch.set_num_threads(2)
    cv.setNumThreads(1)
    start=time.monotonic()
    infer=load_local_depth(args.depth_model)
    segment=load_local_ade20k(args.semantic_model)
    aggregate={"methods":MODELS,"weight_sha256":{},"sets":{},"owner_measurements_used":0}
    for model_dir,key in [(args.depth_model,"depth"),(args.semantic_model,"semantic")]:
        with (model_dir/"model.safetensors").open("rb") as f:
            aggregate["weight_sha256"][key]=hashlib.file_digest(f,"sha256").hexdigest()
    for tag,*photos in args.set:
        if not tag.isalnum() or not photos:
            parser.error("Use a simple alphanumeric tag and at least one photo")
        local=args.scratch/tag
        local.mkdir(mode=0o700,exist_ok=True)
        detail=[]
        for i,path in enumerate(photos,1):
            a,sem,mask,ids,row=audit_image(Path(path),infer,segment)
            row["view"]=i
            if args.reviewed_house_regions and tag=="house":
                if len(photos)!=5:
                    parser.error("Provide the complete ordered house set for reviewed regions")
                reviewed=house_reviewed_region(i,mask.shape)
                row["posthoc_reviewed_seams"]=[compare_reviewed_upper_split(mask,reviewed,q["segment_xyxy_native"])
                                              for q in row["construction_seam_proposals"]]
            detail.append(row)
            path=local/f"p{i}.npz"
            with path.open("wb") as file:
                path.chmod(0o600)
                np.savez_compressed(file,depth=a,semantic_labels=sem,building_mask=mask,component_ids=ids)
            print(tag,i,row["relative_depth_repeatability"],len(row["construction_seam_proposals"]),flush=True)
        (local/"report.json").write_text(json.dumps({"views":detail},indent=2,allow_nan=False)+"\n")
        aggregate["sets"][tag]=[{**{k:v for k,v in row.items() if k not in {"construction_seam_proposals","sizes_wh"}},
            "seam_count":len(row["construction_seam_proposals"]),
            "seam_with_sky_separator":sum(x["roof_sky_gap_witness"] for x in row["construction_seam_proposals"])}
            for row in detail]
    aggregate["seconds"]=round(time.monotonic()-start,1)
    (args.scratch/"aggregate.json").write_text(json.dumps(aggregate,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
