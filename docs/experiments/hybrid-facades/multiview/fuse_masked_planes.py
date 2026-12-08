"""Audit two image-aligned masks against relative VGGT geometry (local only).

Input masks are full-image and EXIF-corrected, without VGGT padding.
The report never exports source pixels, coordinates, poses or point clouds.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2 as cv
import numpy as np

from brickhouse.vision.depth_plane_bridge import check_other_view, fit_region


def pad_region(source, shape, box, erosion=1):
    """Align a full-image mask and trim alias-prone boundary pixels."""
    if len(shape) != 2 or source.ndim != 2:
        raise ValueError("Both input and target mask must be two dimensional")
    l,t,r,b = map(int, box)
    if not (0 <= l < r <= shape[1] and 0 <= t < b <= shape[0]):
        raise ValueError("Content bounds outside target")
    raw = cv.resize(source.astype(np.uint8),(r-l,b-t),interpolation=cv.INTER_NEAREST_EXACT)
    region = np.zeros(shape,np.uint8)
    region[t:b,l:r] = raw
    if erosion:
        region=cv.erode(region,np.ones((2*erosion+1,2*erosion+1),np.uint8),
                        borderType=cv.BORDER_CONSTANT,borderValue=0)
    return region.astype(bool)


def probe(arrays, masks, moge=None):
    """Control fit and compare symmetric transfers; explicit unavailable states."""
    a,b=masks
    if len(a) < 1 or len(a) != len(b):
        raise ValueError("Expected matched region selectors for the two views")
    results={}
    for key in a:
        if key not in b:
            raise ValueError(f"No corresponding selector for {key}")
        regions=[pad_region(m[key],arrays["depth"][i].shape,arrays["masks"][i])
                 for i,m in enumerate((a,b))]
        cases=[]
        for i,j in [(0,1),(1,0)]:
            region=regions[i]
            depth=arrays["depth"][i]
            k=arrays["k"][i]
            rt=arrays["rt"][i]
            result=fit_region(depth,k,rt,region)
            transfer=check_other_view(result,arrays["depth"][j],arrays["k"][j],arrays["rt"][j],
                                      region=regions[j])
            normal_check={}
            if moge:
                local=moge[i]
                d=local["depth"]
                ih,iw=d.shape
                camera=np.diag([iw,ih,1])@local["intrinsics"]
                mmask=pad_region((a,b)[i][key],d.shape,(0,0,iw,ih))
                mmask &= local["mask"].astype(bool)
                mresult=fit_region(d,camera,np.eye(3,4),mmask)
                mkeys={"state","samples_held","held_inlier_fraction"}
                normal_check={"moge":{k:v for k,v in mresult.items() if k in mkeys}}
                if all(t["state"]=="local_plane_candidate" for t in (result,mresult)):
                    facing=rt[:,:3] @ result["normal"]
                    reference=np.array(mresult["normal"])
                    angular=np.degrees(np.arccos(np.clip(abs(facing@reference),0,1)))
                    normal_check["cross_engine_camera_normal_angle_deg"]=float(angular)
                    hn=local["normal"][mmask]
                    valid=np.isfinite(hn).all(1)&(np.linalg.norm(hn,axis=1)>.00001)
                    if sum(valid):
                        hn=hn[valid]/np.linalg.norm(hn[valid],axis=1,keepdims=True)
                        ang=np.degrees(np.arccos(np.clip(abs(hn@facing),0,1)))
                        normal_check["vggt_to_moge_normal_head_median_deg"]=float(np.median(ang))
            cases.append({"source_view":i,"target_view":j,"region_pixels":int(region.sum()),
                          "fit":{k:v for k,v in result.items() if k not in
                               {"normal","anchor","approx_extent","holdout_points"}},
                          "transfer":transfer,**normal_check})
        results[key]=cases
    return {"scope":"Same-engine cross-view geometry audit; no independent metric or hidden geometry claim",
            "results":results}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depth-pair",type=Path,required=True)
    parser.add_argument("--regions",type=Path,nargs=2,required=True)
    parser.add_argument("--moge",type=Path,nargs=2)
    parser.add_argument("--keys",nargs="+",default=["focused","auto_best"])
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    with np.load(args.depth_pair) as z, np.load(args.regions[0]) as a, np.load(args.regions[1]) as b:
        from contextlib import ExitStack
        with ExitStack() as stack:
            moge=[stack.enter_context(np.load(p)) for p in args.moge] if args.moge else None
            result=probe(z,[{key:p[key] for key in args.keys} for p in (a,b)],moge)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main()
