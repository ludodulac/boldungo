"""Local depth -> testable plane hypothesis; not a semantic/metric claim."""
from __future__ import annotations

import numpy as np


def _depth_frame(depth,k,rt):
    d=np.asarray(depth,dtype=float); k=np.asarray(k,dtype=float); rt=np.asarray(rt,dtype=float)
    if d.ndim!=2 or min(d.shape)<6 or k.shape!=(3,3) or rt.shape!=(3,4):
        raise ValueError("Expected a depth image, 3x3 intrinsics and 3x4 world-to-camera transform")
    if not np.isfinite(k).all() or not np.isfinite(rt).all() or abs(np.linalg.det(k))<1e-10:
        raise ValueError("Nonfinite or singular camera")
    R=rt[:,:3]
    if not np.allclose(R@R.T,np.eye(3),atol=1e-4) or np.linalg.det(R)<=0:
        raise ValueError("Camera rotation must be proper and orthonormal")
    return d,k,rt


def _points(d,k,rt,uv):
    z=d[uv[:,1],uv[:,0]]
    return ((np.c_[uv,np.ones(len(uv))]@np.linalg.inv(k).T)*z[:,None]-rt[:,3])@rt[:,:3]


def _thin(uv,n):
    if len(uv)<=n:
        return uv
    return uv[np.linspace(0,len(uv)-1,n,dtype=int)]


def fit_region(depth,k,rt,region, *, relative_tolerance=.018, trials=88, seed=7):
    """Fit on checker-tile A, validate on B; ratio tolerance uses median depth.

    Region typically comes from an image mask; it is not an object label.
    Nearby pixel holdouts are same-image geometry checks, not independent
    photos. Points and coverage are for local review only.
    """
    depth,k,rt=_depth_frame(depth,k,rt)
    region=np.asarray(region,dtype=bool)
    if region.shape!=depth.shape or not 0<relative_tolerance<.20 or not 1<=trials<=512:
        raise ValueError("Invalid region or plane settings")
    uv=np.argwhere(region & np.isfinite(depth) & (depth>0))[:,::-1]
    if len(uv)<160:
        return {"state":"insufficient_depth","samples":len(uv)}
    split=(uv//max(6,min(depth.shape)//12)).sum(axis=1)%2==0
    q,r=(_thin(uv[side],4000) for side in (split,~split))
    if min(len(q),len(r))<65:
        return {"state":"insufficient_spatial_split","samples_fit":len(q),"samples_held":len(r)}
    fit,held=_points(depth,k,rt,q),_points(depth,k,rt,r)
    tolerance=float(np.median(depth[q[:,1],q[:,0]])*relative_tolerance)
    rng=np.random.default_rng(seed)
    best=None
    for _ in range(trials):
        a,b,c=fit[rng.choice(len(fit),3,replace=False)]
        normal=np.cross(b-a,c-a);length=np.linalg.norm(normal)
        if length<=tolerance*tolerance*.25:
            continue
        normal/=length
        offset=normal@a
        good=np.abs(fit@normal-offset)<=tolerance
        if best is None or good.sum()>best.sum():
            best=good
    if best is None or best.sum()<60:
        return {"state":"no_plane"}
    inliers=fit[best]
    anchor=inliers.mean(axis=0)
    _,singular,axes=np.linalg.svd(inliers-anchor,full_matrices=False)
    if singular[1]/np.sqrt(len(inliers))<=tolerance*1.5:
        return {"state":"degenerate_narrow_plane"}
    normal=axes[-1]
    if normal@(anchor+rt[:,:3].T@rt[:,3])>0:
        normal=-normal
    errors=np.abs((held-anchor)@normal)
    kept=errors<=tolerance
    passed=kept.mean()>=.70
    extent=np.diff(np.quantile((inliers-anchor)@axes[:2].T,[.05,.95],axis=0),axis=0)[0]
    return {"state":"local_plane_candidate" if passed else "weak_local_plane","samples_fit":len(fit),
            "samples_held":len(held),"held_inlier_fraction":float(kept.mean()),
            "held_median_relative_depth":float(np.median(errors)/tolerance*relative_tolerance),
            "normal":normal.tolist(),"anchor":anchor.tolist(),"approx_extent":extent.tolist(),
            "holdout_points":held[kept].tolist(),"metric":False}


def check_other_view(candidate,depth,k,rt, *, max_relative_delta=.04, region=None):
    """Project frozen plane samples; closer surfaces are flagged, not counted as matches."""
    depth,k,rt=_depth_frame(depth,k,rt)
    if not .001<=max_relative_delta<=.2:
        raise ValueError("Invalid visibility tolerance")
    region=np.ones(depth.shape,bool) if region is None else np.asarray(region,bool)
    if region.shape!=depth.shape:
        raise ValueError("Invalid target region")
    if candidate.get("state")!="local_plane_candidate" or not candidate.get("holdout_points"):
        return {"state":"insufficient_plane","agreement":None}
    pts=np.asarray(candidate["holdout_points"],float)
    cam=pts@rt[:,:3].T+rt[:,3]
    xyz=cam@k.T
    z=cam[:,2]
    h,w=depth.shape
    valid=z>1e-10
    j=np.flatnonzero(valid)
    xy=np.rint(xyz[j,:2]/xyz[j,2,None]).astype(int)
    inside=(xy[:,0]>=0)&(xy[:,0]<w)&(xy[:,1]>=0)&(xy[:,1]<h)
    j,xy=j[inside],xy[inside]
    j,xy=j[region[xy[:,1],xy[:,0]]],xy[region[xy[:,1],xy[:,0]]]
    # Many source samples projecting onto one target pixel are one witness.
    _,unique=np.unique(xy,axis=0,return_index=True)
    j,xy=j[unique],xy[unique]
    depths=depth[xy[:,1],xy[:,0]]
    measured=np.isfinite(depths)&(depths>0)
    residual=(depths[measured]-z[j[measured]])/z[j[measured]]
    if len(residual)<40:
        return {"state":"insufficient_overlap","target_pixels":len(residual),"source_candidates":len(pts),"agreement":None}
    closer=int(np.sum(residual < -max_relative_delta))
    agreement=int(np.sum(np.abs(residual)<=max_relative_delta))
    farther=len(residual)-closer-agreement
    return {"state":"depth_agreement_candidate" if agreement/len(residual)>=.65 else "depth_agreement_weak",
            "source_candidates":len(pts),"target_pixels":len(residual),"agreement":agreement/len(residual),
            "closer_possible_occlusion":closer,"farther_surface_or_mismatch":farther,
            "semantic_identity_verified":False,"independent_sensor":False}
