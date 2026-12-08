"""Audit saved offline VGGT outputs. No model or image requests are made."""
from __future__ import annotations

import argparse
import json
from itertools import combinations
from pathlib import Path
import sys
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"scripts"))
from audit_vggt_cpu import (deny_network, mutual_sift, pixel_batch,
    rebase_features, sift_features, compare_frozen_pair)
from brickhouse.vision.depth_plane_bridge import check_other_view, fit_region


def warp(native_wh, bounds):
    l,t,r,b=bounds
    sx,sy=(r-l)/native_wh[0],(b-t)/native_wh[1]
    return np.array([[sx,0,l+(sx-1)*.5],[0,sy,t+(sy-1)*.5],[0,0,1.]])


def calibrated_check(z, files, projections, edge=252, feature_edge=756):
    k,rt=z["k"],z["rt"]
    frames,bounds=pixel_batch(files,feature_edge)
    scaled=rebase_features(sift_features(frames,bounds),bounds,z["masks"])
    ref=[]
    for f,p,box in zip(files,projections,z["masks"]):
        with Image.open(f) as im: wh=ImageOps.exif_transpose(im).size
        P=warp(wh,box)@np.loadtxt(p)
        K,R,C,*_ = cv.decomposeProjectionMatrix(P)
        ref.append((P,K/K[2,2],R,(C[:3]/C[3]).ravel()))
    angle=lambda c: float(np.degrees(np.arccos(np.clip(c,-1,1))))
    scale=None
    rows=[]
    for i,j in combinations(range(len(files)),2):
        pc,kc,rc,cc=ref[i];pd,kd,rd,cd=ref[j]
        ai,aj=rt[i,:,:3],rt[j,:,:3]
        ci=-ai.T@rt[i,:,3];cj=-aj.T@rt[j,:,3]
        base_a=ai@(cj-ci);base_b=rc@(cd-cc)
        row={"pair":[i,j],"relative_rotation_degrees":angle((np.trace((aj@ai.T)@(rd@rc.T).T)-1)*.5),
             "baseline_direction_degrees":angle((base_a@base_b)/(np.linalg.norm(base_a)*np.linalg.norm(base_b)))}
        rows.append(row)
        f,da=scaled[i]; g,db=scaled[j]
        pairs=mutual_sift(da,db)
        if len(pairs)<8:
            row.update(status="insufficient_matches",matches=len(pairs));continue
        qi,qj=np.array(pairs)[:,:2].astype(int).T
        a,b=f[qi],g[qj]
        hp=cv.triangulatePoints(pc,pd,a.T,b.T)
        pa,pb=pc@hp,pd@hp
        finite=(np.abs(pa[2])>1e-8)&(np.abs(pb[2])>1e-8)&(np.abs(hp[3])>1e-8)
        xu,yu=np.clip(np.rint(a).astype(int),0,edge-1).T
        xv,yv=np.clip(np.rint(b).astype(int),0,edge-1).T
        with np.errstate(divide="ignore",invalid="ignore"):
            residual_a=np.linalg.norm((pa[:2]/pa[2]).T-a,axis=1)
            residual_b=np.linalg.norm((pb[:2]/pb[2]).T-b,axis=1)
            true_a=pa[2]/hp[3]
            true_b=pb[2]/hp[3]
        zi,zj=z["depth"][i,yu,xu],z["depth"][j,yv,xv]
        # True epipolar consistency and positive depth; no filtering by estimated model.
        viable=finite & (true_a>0)&(true_b>0)&(zi>0)&(zj>0)&(residual_a<=1)&(residual_b<=1)
        if len(a[viable])<15:
            row.update(status="insufficient_calibrated_references",matches=len(a[viable]));continue
        aiuv=a[viable]; binr=(aiuv//(edge/6)).astype(int)
        fit=binr.sum(axis=1)%2==0
        if scale is None and (i,j)==(0,1) and fit.sum()>=10:
            scale=float(np.median(true_a[viable][fit]/zi[viable][fit]))
        row.update(status="checked",matches=int(np.sum(viable)),scale_fit_samples=int(fit.sum()) if (i,j)==(0,1) else 0)
        if scale and (~fit).sum()>=10:
            ea=np.abs(zi[viable][~fit]*scale-true_a[viable][~fit])/true_a[viable][~fit]
            eb=np.abs(zj[viable][~fit]*scale-true_b[viable][~fit])/true_b[viable][~fit]
            row.update(check_samples=len(ea),median_relative_depth_error_first=float(np.median(ea)),
                       median_relative_depth_error_second=float(np.median(eb)))
    return {"pairs":rows,"depth_scale_policy":"fit one scalar only on alternating tiles of 0000/0001 with ground-truth triangulated depths; check other tiles/pairs. Not a metric estimate."}


def pose_and_cloud(z,files,out):
    frame,_=pixel_batch(files,z["depth"].shape[-1])
    points,colors=[],[]
    for i,(l,t,r,b) in enumerate(z["masks"]):
        d=z["depth"][i];c=z["confidence"][i];k=z["k"][i];rt=z["rt"][i]
        vv,uu=np.mgrid[t+3:b-3:3,l+3:r-3:3]
        good=(d[vv,uu]>0)&(c[vv,uu]>=np.quantile(c[vv,uu],.65))
        uv=np.c_[uu[good],vv[good],np.ones(good.sum())]
        points.append(((uv@np.linalg.inv(k).T)*d[vv[good],uu[good],None]-rt[:,3])@rt[:,:3])
        colors.append(frame[i,vv[good],uu[good]])
    pts,rgb=np.concatenate(points),np.concatenate(colors)
    clip=np.quantile(pts,[.01,.99],axis=0)
    idx=np.all((pts>=clip[0])&(pts<=clip[1]),axis=1)
    with out.open("w") as stream:
        stream.write(f"ply\nformat ascii 1.0\ncomment provisional relative model, no metric scale\nelement vertex {idx.sum()}\n"
          "property float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n")
        np.savetxt(stream,np.c_[pts[idx],rgb[idx]],fmt=["%.6f"]*3+["%d"]*3)
    return int(idx.sum())


def inspect_planes(z, by_index):
    d,k,rt=z["depth"],z["k"],z["rt"]
    r=[]
    prepared={}
    for i,names in by_index.items():
        l,t,w,b=map(int,z["masks"][i])
        reg_all=np.zeros(d[i].shape,dtype=bool);reg_all[t:b,l:w]=True
        for name, mask in names.items():
            reg=reg_all.copy()
            if mask is not None:
                reg[t:b,l:w]=cv.resize(mask.astype(np.uint8),(w-l,b-t),interpolation=cv.INTER_NEAREST)>0
            c=fit_region(d[i],k[i],rt[i],reg)
            if mask is not None:
                prepared[i,name]=(c,reg)
            row={p:v for p,v in c.items() if p not in {"holdout_points","anchor","normal","approx_extent"}}
            row.update(view=i+1,source=name,area=int(np.sum(reg)),
                       targets={str(j+1):check_other_view(c,d[j],k[j],rt[j],region=valid(z,j))
                             for j in range(len(d)) if i!=j})
            if "approx_extent" in c:
                span_a,span_b=c["approx_extent"]
                row["extent_ratio_unoriented"]=max(span_a,span_b)/min(span_a,span_b)
                normal=np.asarray(c["normal"])
                row["normal_angle_to_optical_axis_degrees"]=float(np.degrees(np.arccos(np.clip(abs(normal@rt[i,2,:3]),0,1))))
            r.append(row)
    masked=[]
    for (i,name),(source,_) in prepared.items():
        if source["state"]!="local_plane_candidate":
            continue
        for (j,target),(_,zone) in prepared.items():
            if i==j:
                continue
            result=check_other_view(source,d[j],k[j],rt[j],region=zone)
            masked.append(dict(source_view=i+1,source_mask=name,target_view=j+1,target_mask=target,**result))
    return r,masked


def valid(z,i):
    l,t,r,b=z["masks"][i]; m=np.zeros(z["depth"][i].shape,bool); m[t:b,l:r]=True
    return m


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arrays",type=Path,required=True)
    p.add_argument("--projections",type=Path,nargs="+")
    p.add_argument("--pair-arrays",type=Path)
    p.add_argument("--ply",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--mask-spec",type=Path,help="Local JSON lists path/index/label dicts for region arrays")
    p.add_argument("images",type=Path,nargs="+")
    a=p.parse_args()
    cv.setNumThreads(1);cv.setRNGSeed(7)
    sys.addaudithook(deny_network)
    z=np.load(a.arrays); side=z["depth"].shape[-1]
    outputs={"plane_scope":"depth/internal coherence only; no material, structure, entrance or identity certification"}
    if a.projections:
        assert len(a.projections)==len(a.images)
        outputs["calibrated_public"]=calibrated_check(z,a.images,a.projections,side)
    if a.ply:
        outputs["cloud_exported_points"]=pose_and_cloud(z,a.images,a.ply)
    if a.pair_arrays:
        b=np.load(a.pair_arrays)
        outputs["fixed_comparison_P4_P5"]=compare_frozen_pair(a.images[-2:],z,b,
            baseline_indices=(len(a.images)-2,len(a.images)-1),baseline_edge=side,pair_edge=b["depth"].shape[-1],audit_edge=756)
    masks={i:{"full_image_baseline":None} for i in range(len(a.images))}
    if a.mask_spec:
        for m in json.loads(a.mask_spec.read_text()):
            masks[m["index"]][m["label"]]=np.asarray(np.load(m["path"]))
    outputs["planes"],outputs["mask_to_mask"]=inspect_planes(z,masks)
    a.output.write_text(json.dumps(outputs,indent=2,allow_nan=False)+"\n")
