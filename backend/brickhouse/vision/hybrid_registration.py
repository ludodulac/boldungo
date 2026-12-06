"""Experimental, unitless Sim(3) registration with view-disjoint challenges."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Similarity:
    rotation: np.ndarray
    scale: float
    translation: np.ndarray

    def apply(self, xyz):
        return np.asarray(xyz)@self.rotation.T*self.scale+self.translation


def _fit(x,y):
    px,qy=x.mean(axis=0),y.mean(axis=0)
    a,b=x-px,y-qy
    u,s,vt=np.linalg.svd(a.T@b)
    if s[1] <= max(s[0]*1.e-5,1.e-12):
        return None
    d=np.ones(3)
    if np.linalg.det(vt.T@u.T)<0:
        d[-1]=-1
    r=(vt.T*d)@u.T
    scale=float(s@d/np.sum(a*a))
    if not np.isfinite(scale) or scale<=0:
        return None
    return Similarity(r,scale,qy-scale*(r@px))


def fit_similarity(x,y, *, tolerance_fraction=.045, seed=13):
    """Fit robust relative similarity, never per-axis or mirrored stretching."""
    x,y=np.asarray(x,float),np.asarray(y,float)
    if x.shape!=y.shape or x.ndim!=2 or x.shape[1]!=3 or not 0<tolerance_fraction<1:
        raise ValueError("Expected paired Nx3 positions and a normalized tolerance")
    finite=np.isfinite(x).all(axis=1)&np.isfinite(y).all(axis=1)
    x,y=x[finite],y[finite]
    if len(x)<20:
        return None,{"status":"insufficient_links","fit_count":len(x)}
    span=float(np.linalg.norm(np.quantile(y,.9,axis=0)-np.quantile(y,.1,axis=0)))
    if span<1.e-7:
        return None,{"status":"collapsed_coverage","fit_count":len(x)}
    rng=np.random.default_rng(seed)
    best=(0,-np.inf)
    winning=None
    for _ in range(240):
        take=rng.choice(len(x),4,replace=False)
        model=_fit(x[take],y[take])
        if model is None:
            continue
        error=np.linalg.norm(model.apply(x)-y,axis=1)
        good=error<=span*tolerance_fraction
        count=int(good.sum())
        score=(count,-float(np.median(error[good]))) if count else (0,-np.inf)
        if score>best:
            best=score
            winning=good
    if winning is None or sum(winning)<max(16,.40*len(x)):
        return None,{"status":"local_models_disagree","fit_count":len(x),"fit_inliers":best[0]}
    model=_fit(x[winning],y[winning])
    if model is None:
        return None,{"status":"degenerate_fit","fit_count":len(x)}
    plane_s=np.linalg.svd(y[winning]-y[winning].mean(axis=0),compute_uv=False)
    return model,{"status":"fit","fit_count":len(x),"fit_inliers":int(winning.sum()),"fit_span":span,
                 "fit_third_axis_fraction":float(plane_s[2]/plane_s[0])}


def challenge_similarity(link_sets, *, max_median=.04,max_p90=.085):
    """Challenge the fit on a whole different shared view before proposing a join.

    Each entry is one shared original photo and same-raster rays in two
    candidate reconstructions. The held photo was not used for alignment, but
    can have been used by both geometry models. This is not a new-image check.
    """
    if len(link_sets)<2:
        return {"status":"insufficient_distinct_views","decisions":[]},None
    decisions=[]
    transforms=[]
    for source,(x,y) in sorted(link_sets.items()):
        model,row=fit_similarity(x,y)
        row["fitting_view"]=source
        held=[]
        if model is not None:
            for name,(u,v) in sorted(link_sets.items()):
                if name==source:
                    continue
                u,v=np.asarray(u),np.asarray(v)
                keep=np.isfinite(u).all(axis=1)&np.isfinite(v).all(axis=1)
                u,v=u[keep],v[keep]
                err=np.linalg.norm(model.apply(u)-v,axis=1)/row["fit_span"]
                spread=np.linalg.norm(np.quantile(v,.9,axis=0)-np.quantile(v,.1,axis=0)) if len(v) else 0
                fraction=float(spread/row["fit_span"])
                assessed=len(err)>=20 and fraction>=.30
                med=float(np.median(err)) if assessed else None
                p90=float(np.quantile(err,.90)) if assessed else None
                held.append({"photo":name,"samples":int(len(err)),"span_relative_to_fit":fraction,
                             "median_fraction":med,"p90_fraction":p90,
                             "passes":bool(assessed and med<=max_median and p90<=max_p90)})
        row["held_views"]=held
        row["passes"]=bool(held and all(test["passes"] for test in held)
                           and row.get("fit_third_axis_fraction",0)>=.035)
        decisions.append(row)
        transforms.append(model)
    accepted=all(row["passes"] for row in decisions)
    return {"status":"join_provisional" if accepted else "keep_models_separate",
            "metric_validated":False,"decisions":decisions},transforms[0] if accepted else None
