"""Private, local factorial experiment: composition × raster × automatic crop.

All coordinates and geometry stay in an explicit scratch output directory. Only
the aggregate experiment report is intended for Git. Neither weights nor photos
are downloaded by this script.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import file_digest
from itertools import combinations, product
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from scripts import audit_vggt_cpu as audit


@dataclass(frozen=True)
class Frame:
    native_wh: tuple[int, int]
    crop: tuple[int, int, int, int]
    letterbox: tuple[int, int, int, int]

    def native_to_pixel(self, points):
        x0,y0,x1,y1=np.asarray(self.crop,dtype=float)
        l,t,r,b=np.asarray(self.letterbox,dtype=float)
        return (np.asarray(points)-[x0,y0]+.5)*([r-l,b-t]/np.array([x1-x0,y1-y0]))+[l,t]-.5

    def pixel_to_native(self, points):
        x0,y0,x1,y1=np.asarray(self.crop,dtype=float)
        l,t,r,b=np.asarray(self.letterbox,dtype=float)
        return (np.asarray(points)-[l,t]+.5)*([x1-x0,y1-y0]/np.array([r-l,b-t]))+[x0,y0]-.5

    def contains(self, points, *, margin=1):
        p=np.asarray(points)
        l,t,r,b=self.letterbox
        return np.isfinite(p).all(axis=1)&(p>=[l+margin,t+margin]).all(axis=1)&(p<[r-margin,b-margin]).all(axis=1)


def native_image(path):
    with Image.open(path) as image:
        return np.asarray(ImageOps.exif_transpose(image).convert("RGB")).copy()


def preprocess(rgb, edge, rect=None):
    h,w=rgb.shape[:2]
    x0,y0,x1,y1=rect or (0,0,w,h)
    if not (0<=x0<x1<=w and 0<=y0<y1<=h):
        raise ValueError("Invalid crop")
    im=Image.fromarray(rgb[y0:y1,x0:x1])
    im.thumbnail((edge,edge),Image.Resampling.BICUBIC)
    m,n=im.size
    x,y=(edge-m)//2,(edge-n)//2
    padded=np.full((edge,edge,3),255,np.uint8)
    padded[y:y+n,x:x+m]=np.asarray(im)
    return padded,Frame((w,h),(x0,y0,x1,y1),(x,y,x+m,y+n))


def fresh_rgb_references(images):
    """Freeze matcher and coordinates once, before looking at any model result."""
    hi_frame=[preprocess(rgb,1536) for rgb in images]
    features=audit.sift_features([f for f,_ in hi_frame],[t.letterbox for _,t in hi_frame])
    refs={}
    for i,j in combinations(range(len(images)),2):
        x,xd=features[i]
        y,yd=features[j]
        matches=audit.mutual_sift(xd,yd)
        if len(matches)<16:
            continue
        a,b=np.asarray([(m[0],m[1]) for m in matches]).T
        x,y=x[a],y[b]
        # Fit the 2D reference set on the same legacy 252 preview, then freeze
        # and transfer all inliers back to native image centres.
        p=hi_frame[i][1].pixel_to_native(x)
        q=hi_frame[j][1].pixel_to_native(y)
        lo_x=preprocess(images[i],252)[1].native_to_pixel(p)
        lo_y=preprocess(images[j],252)[1].native_to_pixel(q)
        try:
            cv.setRNGSeed(7)
            f,keep=cv.findFundamentalMat(lo_x,lo_y,cv.USAC_MAGSAC,1.25,0.999,10000)
        except cv.error:
            continue
        if f is None or keep is None:
            continue
        keep=keep.ravel().astype(bool)
        boxes=[len(set(map(tuple,(a[keep]//63).astype(int)))) for a in (lo_x,lo_y)]
        if sum(keep)>=16 and min(boxes)>=3:
            refs[i,j]=np.c_[p[keep],q[keep]]
    return refs


def load_vggt(source, checkpoint, threads=2):
    import torch

    with checkpoint.open("rb") as stream:
        if file_digest(stream,"sha256").hexdigest()!=audit.WEIGHTS_SHA:
            raise ValueError("Not the pinned official checkpoint")
    if (subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()!=audit.UPSTREAM_COMMIT
        or subprocess.check_output(["git","-C",str(source),"status","--porcelain","--untracked-files=no"])):
        raise ValueError("Expected the pinned upstream tree")
    os.environ.update(HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
    sys.addaudithook(audit.deny_network)
    sys.path.insert(0,str(source.resolve()))
    from vggt.models.vggt import VGGT
    from vggt.utils.pose_enc import pose_encoding_to_extri_intri

    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    state=torch.load(checkpoint,map_location="cpu",weights_only=True,mmap=True)
    state={k:v for k,v in state.items() if not k.startswith(("point_head.","track_head."))}
    linspace=torch.linspace
    with patch.object(torch,"linspace",lambda *a,**kw:linspace(*a,**{"device":"cpu",**kw})), torch.device("meta"):
        model=VGGT(enable_point=False,enable_track=False).eval()
    model.load_state_dict(state,strict=True,assign=True)
    for name,value in (("_resnet_mean",(.485,.456,.406)),("_resnet_std",(.229,.224,.225))):
        setattr(model.aggregator,name,torch.tensor(value).view(1,1,3,1,1))

    def predict(frames):
        frames=torch.from_numpy(np.ascontiguousarray(np.array(frames).transpose(0,3,1,2))).float()/255
        with torch.inference_mode():
            result=model(frames)
            rt,k=pose_encoding_to_extri_intri(result["pose_enc"],frames.shape[-2:])
        return {key: t[0].numpy() for key,t in zip(("depth","confidence","k","rt"),
                (result["depth"][...,0],result["depth_conf"],k,rt))}
    return predict


def project(points, k, rt):
    cam=points@rt[:,:3].T+rt[:,3]
    px=cam@k.T
    valid=(cam[:,2]>1.e-6)&np.isfinite(px).all(axis=1)
    with np.errstate(divide="ignore",invalid="ignore"):
        return px[:,:2]/px[:,2:],cam[:,2],valid


def world_points(xy, z, k, rt):
    camera=(np.c_[xy,np.ones(len(xy))]@np.linalg.inv(k).T)*z[:,None]
    return (camera-rt[:,3])@rt[:,:3]


def transfer(a, frames, i, j, lab, reverse=False):
    """Return original-long-edge-relative error and stable correspondence IDs."""
    x,y=lab[:,:2],lab[:,2:]
    if reverse:
        x,y=y,x
        i,j=j,i
    f,g=frames[i],frames[j]
    sx,q=f.native_to_pixel(x),g.native_to_pixel(y)
    inside=f.contains(sx)&g.contains(q)
    ix=np.flatnonzero(inside)
    p=sx[ix]
    u,v=np.round(p).astype(int).T
    z=a["depth"][i,v,u]
    pts=world_points(p,z,a["k"][i],a["rt"][i])
    out,_,ok=project(pts,a["k"][j],a["rt"][j])
    out=g.pixel_to_native(out)
    error=np.where(ok&(z>0),100*np.linalg.norm(out-y[ix],axis=1)/max(g.native_wh),np.inf)
    return ix,error


def read_private_mast(path):
    if path is None:
        return {}
    with np.load(path,allow_pickle=False) as data:
        return {tuple(int(v)-1 for v in key.split("-")):data[key] for key in data.files}


def infer_matrix(rgb, predict, *, crops, edges=(252,504), groups=None, mode="full", out):
    if mode=="full":
        masks=[None]*len(rgb)
    elif mode in {"automatic","semantic"}:
        if crops is None:
            raise ValueError("Automatic mode requires actual crops")
        masks=crops
    groups=groups or ((3,4),(2,3,4))
    for group,edge in product(groups,edges):
        schema=[preprocess(rgb[i],edge,masks[i]) for i in group]
        label=f"p{''.join(str(i+1) for i in group)}-{edge}-{mode}"
        print(f"Start {label}",flush=True)
        start=time.perf_counter()
        a=predict([im for im,_ in schema])
        if not all(np.isfinite(v).all() for v in a.values()):
            raise ValueError("Non-finite network output")
        layout=np.array([[*t.native_wh,*t.crop,*t.letterbox] for _,t in schema])
        local=out/(label+".npz")
        with local.open("xb") as handle:
            local.chmod(0o600)
            np.savez_compressed(handle,**a,views=np.array(group),layout=layout,
                                seconds=time.perf_counter()-start)
            print(f"Saved {label}",flush=True)


def read_run(path):
    with np.load(path,allow_pickle=False) as f:
        a=dict(f.items())
    frames=[Frame(tuple(t[:2]),tuple(t[2:6]),tuple(t[6:])) for t in a["layout"]]
    return a,frames


def score(runs, refs, mast):
    """Same control IDs for contrasts; also report loss of controls due to crop."""
    results={}
    for family, pairs in (("native_sift",refs),("independent_mast",mast)):
        for pair, points in pairs.items():
            runs_with_pair=[]
            for path in runs:
                a,frames=read_run(path)
                views=a["views"].tolist()
                if not set(pair)<=set(views):
                    continue
                i,j=(views.index(n) for n in pair)
                directions=[transfer(a,frames,i,j,points,reverse=k) for k in (False,True)]
                runs_with_pair.append((path.stem,float(a["seconds"]),directions))
            common=set(range(len(points)))
            for _,_,dirs in runs_with_pair:
                for anchors,_ in dirs:
                    common.intersection_update(anchors)
            key=family+":"+("-".join(str(i+1) for i in pair))
            results[key]={"fixed_controls":len(points),"common_controls":len(common),"runs":{}}
            for label,seconds,dirs in runs_with_pair:
                summaries=[]
                for anchors,errors in dirs:
                    subset=errors[np.array([i in common for i in anchors],dtype=bool)]
                    med=lambda values:round(float(np.median(values)),4) if len(values) and np.isfinite(np.median(values)) else None
                    summaries.append({"retained":len(anchors),"median_retained_pct_native_long_edge":med(errors),
                                      "median_common_pct_native_long_edge":med(subset),
                                      "common_within_1pct":int(np.sum(subset<=1.))})
                results[key]["runs"][label]={"inference_seconds":round(seconds,2),"forward":summaries[0],"reverse":summaries[1]}
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,required=True)
    parser.add_argument("--upstream",type=Path)
    parser.add_argument("--weights",type=Path)
    parser.add_argument("--mode",choices=("full","automatic","semantic","score"),required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--labels",type=Path,help="Local ADE20K labels, no remotely computed masks")
    parser.add_argument("--edge",type=int,choices=(252,504),action="append")
    parser.add_argument("--group",action="append",help="Ordered view digits, e.g. 34; repeat for more")
    parser.add_argument("--mast-local-npz",type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if subprocess.run(["git","-C",str(args.out),"rev-parse","--is-inside-work-tree"],
                      capture_output=True,text=True).stdout.strip()=="true":
        parser.error("Use a scratch directory outside Git for private geometry")
    cv.setNumThreads(1)
    rgb=[native_image(p) for p in sorted(args.photos.glob("0[1-5]-original.jpg"))]
    if len(rgb)!=5:
        raise ValueError("This benchmark requires the five ordered images")
    if args.mode=="score":
        inputs=sorted(args.out.glob("p*.npz"))
        result={"metric_validated":False,"owner_dimensions_used":0,
                "reference_control":"frozen image features; same IDs, errors normalized by original long edge",
                "scores":score(inputs,fresh_rgb_references(rgb),read_private_mast(args.mast_local_npz))}
        (args.out/"factorial.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
        return
    if not args.upstream or not args.weights:
        parser.error("Provide the clean local checkout and pinned weights")
    crops=None
    if args.mode in {"automatic","semantic"}:
        from brickhouse.vision.hybrid_subject import estimate_subject
        if args.mode=="semantic":
            if args.labels is None:
                parser.error("Provide the frozen local semantic labels")
            proposals=[estimate_subject(im,semantic_labels=np.load(args.labels/f"house-p{i+1}-labels.npy",
                                                                   allow_pickle=False)) for i,im in enumerate(rgb)]
            crops=[tuple(p.focus_crop_xyxy) for p in proposals]
        else:
            proposals=[estimate_subject(im) for im in rgb]
            crops=[tuple(p.crop_xyxy) for p in proposals]
        (args.out/(args.mode+"-crop-decisions.json")).write_text(json.dumps([{
            "photo":i+1,"status":p.status,"confidence":float(p.confidence),
            "crop_fraction":(crops[i][2]-crops[i][0])*(crops[i][3]-crops[i][1])/np.prod(rgb[i].shape[:2]),
            "subject_fraction":float(np.mean(p.subject_mask)),"context_fraction":float(np.mean(p.context_mask))
        } for i,p in enumerate(proposals)],indent=2)+"\n")
    if any(len(g)<2 or any(c not in "12345" for c in g) or "".join(sorted(set(g)))!=g
           for g in (args.group or [])):
        parser.error("Use two to five distinct ascending view digits")
    groups=[tuple(int(v)-1 for v in group) for group in args.group] if args.group else None
    infer_matrix(rgb,load_vggt(args.upstream,args.weights),crops=crops,edges=tuple(args.edge or (252,504)),
                 groups=groups,mode=args.mode,out=args.out)


if __name__=="__main__":
    main()
