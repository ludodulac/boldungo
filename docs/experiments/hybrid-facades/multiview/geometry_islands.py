"""Audit whether local network geometry supports a similarity connection.

Samples correspond by common original image pixel, not by nearest 3D point.
One tile fold is never used to fit, sign or tune the similarity. Model depth
agreement on a shared RGB input is not independent camera or metric validation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import numpy as np


def similarity(source, target):
    """Return positively scaled, rotation-only mapping; no reflections."""
    source=np.asarray(source,float)
    target=np.asarray(target,float)
    if source.shape!=target.shape or source.ndim!=2 or source.shape[1]!=3 or len(source)<3:
        raise ValueError("Need equal sets of at least three 3D points")
    c=source.mean(0)
    d=target.mean(0)
    X,Y=source-c,target-d
    magnitude=float(np.sum(X*X))
    if magnitude<1e-12 or not np.isfinite(magnitude):
        raise ValueError("Source point spread insufficient")
    U,s,V=np.linalg.svd(X.T@Y)
    fix=np.ones(3)
    if np.linalg.det(U@V)<0:
        fix[-1]=-1
    R=(U*fix)@V
    scale=float(s@fix/magnitude)
    if scale<=1e-12 or not np.isfinite(scale):
        raise ValueError("Nonpositive point registration scale")
    return scale,R,d-scale*c@R


def sample_grid(vggt,mast,view,side,side_min_conf=1.5):
    """Match pixel centres between unpadded rasters by exact image proportions."""
    depth=vggt["depth"][view]
    l,t,r,b=map(int,vggt["masks"][view])
    source=mast[f"xyz_{side}"]
    sy,sx=source.shape[:2]
    # VGGT integer pixels transfer to closest MASt3R pixels.
    y,x=np.mgrid[t+2:b-2:3,l+2:r-2:3]
    x,y=x.ravel(),y.ravel()
    u,v=(x-l+.5)/(r-l),(y-t+.5)/(b-t)
    a,c=np.floor(u*sx).astype(int),np.floor(v*sy).astype(int)
    keep=np.isfinite(depth[y,x])&(depth[y,x]>0)&(mast[f"conf_{side}"][c,a]>=side_min_conf)
    keep &= np.isfinite(source[c,a]).all(1)&(source[c,a,2]>0)
    keep &= vggt["confidence"][view,y,x]>=np.median(vggt["confidence"][view,t:b,l:r])
    x,y,u,v,a,c=(q[keep] for q in (x,y,u,v,a,c))
    pixel=np.c_[x,y,np.ones(len(x))]
    k=vggt["k"][view]
    Rt=vggt["rt"][view]
    dest=((pixel@np.linalg.inv(k).T)*depth[y,x,None]-Rt[:,3])@Rt[:,:3]
    return source[c,a].astype(float),dest,np.c_[u,v]


def audit(source,target,normalized_uv,seed=50):
    """Robust training fit with a frozen tolerance and noncompensating holdout."""
    cells=np.minimum((normalized_uv*8).astype(int),7)
    held=(cells[:,0]+3*cells[:,1])%4==0
    a,b=source[~held],target[~held]
    av,bv=source[held],target[held]
    if min(len(a),len(av))<80:
        return {"status":"insufficient","fit_samples":len(a),"held_samples":len(av)},None
    # Characteristic target center radius, robust to far outliers; not physical units.
    unit=float(np.median(np.linalg.norm(b-np.median(b,axis=0),axis=1)))
    if not np.isfinite(unit) or unit<1e-9:
        return {"status":"insufficient_target_spread"},None
    tol=.12*unit
    gen=np.random.default_rng(seed)
    top=None
    for _ in range(160):
        pick=gen.choice(len(a),4,replace=False)
        try:
            s,R,t=similarity(a[pick],b[pick])
        except ValueError:
            continue
        if not .005<=s<=200:
            continue
        ok=np.linalg.norm(s*a@R+t-b,axis=1)<=tol
        if top is None or sum(ok)>sum(top):
            top=ok
    if top is None or sum(top)<60:
        return {"status":"insufficient_training_support","source_fit_samples":len(a),
                "source_held_samples":len(av)},None
    s,R,t=similarity(a[top],b[top])
    # Plane-like matches do not establish another facade's shape or bridge.
    spectrum=np.linalg.svd(b[top]-b[top].mean(0),compute_uv=False)
    depth_support=float(spectrum[2]/max(spectrum[0],1e-9))
    train=np.linalg.norm(s*a@R+t-b,axis=1)/unit
    valid=np.linalg.norm(s*av@R+t-bv,axis=1)/unit
    train_fraction=float(np.mean(train<=.12)); hold_fraction= float(np.mean(valid<=.12))
    labels=cells[held]
    coverage=len(np.unique(labels[valid<=.12],axis=0))
    status=("suggestion_only" if min(train_fraction,hold_fraction)>=.65
            and coverage>=8 and depth_support>=.04 else "reject_alignment")
    return {"status":status,"fit_samples":len(a),"held_samples":len(av),
            "fit_fraction_within_point12":train_fraction,
            "held_fraction_within_point12":hold_fraction,
            "held_median_relative_to_characteristic_radius":float(np.median(valid)),
            "held_p90_relative_to_characteristic_radius":float(np.quantile(valid,.9)),
            "held_tiles_with_inliers":coverage,"minimum_to_maximum_axis_spread":depth_support,
            "independent_sensor":False},(s,R,t)


def matches_reprojection(vggt,mast):
    """Hold MASt3R landmarks out of VGGT; residual uses image width."""
    p=mast["matches_held"]
    if len(p)<12:
        return {"status":"insufficient_archived_matches","matches":len(p)}
    coords=[]
    for i,side in enumerate(("a","b")):
        y,x=mast[f"xyz_{side}"].shape[:2]
        l,t,r,b=vggt["masks"][i]
        coords.append(((p[:,2*i:2*i+2]+.5)/[x,y])*[r-l,b-t]+[l-.5,t-.5])
    uv0,uv1=coords
    a=np.rint(uv0).astype(int)
    h,w=vggt["depth"][0].shape
    ok=np.isfinite(uv0).all(1)&np.isfinite(uv1).all(1)&(a[:,0]>=0)&(a[:,1]>=0)&(a[:,0]<w)&(a[:,1]<h)
    uv0,uv1,a=uv0[ok],uv1[ok],a[ok]
    z=vggt["depth"][0][a[:,1],a[:,0]]
    R0,R1=vggt["rt"]
    pt=((np.c_[uv0,np.ones(len(uv0))]@np.linalg.inv(vggt["k"][0]).T)*z[:,None]-R0[:,3])@R0[:,:3]
    target=(pt@R1[:,:3].T+R1[:,3])@vggt["k"][1].T
    ok=np.isfinite(target).all(1)&(target[:,2]>0)&(z>0)
    xy=target[ok,:2]/target[ok,2,None]
    if len(xy)<12:
        return {"status":"insufficient_projectable_matches","matches":len(xy)}
    error=np.linalg.norm(xy-uv1[ok],axis=1)
    width=int(vggt["masks"][1,2]-vggt["masks"][1,0])
    return {"status":"check_only","matches":len(xy),
            "median_px":float(np.median(error)),"p90_px":float(np.quantile(error,.9)),
            "median_percent_target_unpadded_width":100*float(np.median(error))/width,
            "fraction_within_2px":float(np.mean(error<=2)),
            "independent_sensor":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vggt",type=Path,required=True)
    parser.add_argument("--mast",type=Path,required=True)
    parser.add_argument("--view",type=int,choices=[0,1],required=True)
    parser.add_argument("--side",choices=["a","b"],required=True)
    parser.add_argument("--same-pair",action="store_true")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    with np.load(args.vggt) as a,np.load(args.mast) as b:
        row,_=audit(*sample_grid(a,b,args.view,args.side))
        if args.same_pair:
            row["matched_view_reprojection"]=matches_reprojection(a,b)
    args.out.write_text(json.dumps(row,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main()
