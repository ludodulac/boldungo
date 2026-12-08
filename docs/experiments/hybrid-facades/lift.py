"""Lift photo-guided parametric landmarks from an offline relative-depth island.

Fit a proper similarity on *host* clues only; never align via the accessories
under review. Sample each depth map in a small patch and keep disagreement
rather than averaging across unverified occlusions.
"""
import argparse
import json
from pathlib import Path

import numpy as np


def unproject(s, i, q, radius=2):
    l,t,r,b=s["masks"][i]
    x,y=np.array(q)*[r-l,b-t]+[l,t]
    ix,iy=round(x),round(y)
    d=s["depth"][i][max(t,iy-radius):min(b,iy+radius+1),max(l,ix-radius):min(r,ix+radius+1)]
    d=d[np.isfinite(d)&(d>0)]
    if not len(d):
        raise ValueError("no local depth")
    K=s["k"][i]
    rt=s["rt"][i]
    R,tr=rt[:,:3],rt[:,3]
    med=float(np.median(d))
    XYZ=R.T@(np.linalg.solve(K,[x,y,1])*med-tr)
    return XYZ, float(np.std(d)/med)


def similarity(a,b):
    if a.shape!=b.shape or a.ndim!=2 or a.shape[0]<3 or a.shape[1]!=3:
        raise ValueError("three host correspondences required")
    mean1,mean2=a.mean(axis=0),b.mean(axis=0)
    x,y=a-mean1,b-mean2
    if np.linalg.matrix_rank(x,tol=1e-6)<2 or np.linalg.matrix_rank(y,tol=1e-6)<2:
        raise ValueError("host anchors collinear")
    U,D,Vt=np.linalg.svd(x.T@y)
    signs=np.array([1.,1.,np.sign(np.linalg.det(U@Vt))])
    Q=(U*signs)@Vt
    scale=(D@signs)/np.sum(x*x)
    return float(scale),Q,mean2-scale*mean1@Q


def lift(arrays,picks,controls):
    raw=[{k:unproject(arrays,i,q) for k,q in p.items()} for i,p in enumerate(picks)]
    keys=sorted(set(controls).intersection(raw[0],raw[1]))
    a=np.stack([raw[0][k][0] for k in keys])
    b=np.stack([controls[k] for k in keys])
    scale,R,T=similarity(a,b)
    projected=[{k:{"xyz":(scale*xyz@R+T).tolist(),"depth_edge_dispersion":err}
                for k,(xyz,err) in r.items()} for r in raw]
    return {"working_scale_only":scale,"rotation":R.tolist(),"translation":T.tolist(),
            "landmarks":projected,
            "anchor_training_errors":dict(zip(keys,np.linalg.norm(scale*a@R+T-b,axis=1).tolist())),
            "cross_view_deltas":{k:float(np.linalg.norm(np.array(projected[0][k]["xyz"])-projected[1][k]["xyz"]))
                                 for k in sorted(set(projected[0])&set(projected[1]))}}


def relative_lintel_observation(landmarks, *, max_ratio_difference=.15, tilt_cutoff_deg=65):
    """Report one candidate shape from two local views, not a sensor validation.

    Requires a roof eave, the two ends of the lintel and two points on a tall
    pier. A right-angle reading cannot validate the camera, opening depth, or
    whether the same opening continues elsewhere. An unreliable surface/patch
    instead suppresses the automatically suggested ratio.
    """
    def vector(v, a, b):
        return np.array(v[b]["xyz"])-np.array(v[a]["xyz"])

    ratios,angles=[],[]
    for v in landmarks:
        lintel=vector(v,"head-left","head-right")
        eave=vector(v,"a-eave","b-eave")
        pier=vector(v,"right-jamb","parapet-corner")
        lengths=[float(np.linalg.norm(d)) for d in (lintel,eave,pier)]
        if min(lengths)<=1e-8 or not np.isfinite(lengths).all():
            raise ValueError("degenerate landmark")
        ratios.append(lengths[0]/lengths[2])
        cos=abs(float(lintel@eave))/(lengths[0]*lengths[1])
        angles.append(float(np.degrees(np.arccos(np.clip(cos,0.,1.)))))
    if len(ratios)<2:
        raise ValueError("at least two views of the same assembly required")
    center=float(np.median(ratios))
    tentative=(max(ratios)-min(ratios))/center<max_ratio_difference and min(angles)>tilt_cutoff_deg
    return {"span_to_pier_ratios":ratios,"angles_to_eave_deg":angles,
            "lateral_candidate":tentative,"ratio_proposal":center if tentative else None,
            "metric":False,"independent_sensor":False}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("arrays","picks","controls","output"):
        p.add_argument(k,type=Path)
    p.add_argument("--assembly",action="store_true")
    a=p.parse_args()
    o=lift(np.load(a.arrays),json.loads(a.picks.read_text()),json.loads(a.controls.read_text()))
    if a.assembly:
        o["assembly_evidence"]=relative_lintel_observation(o["landmarks"])
    a.output.write_text(json.dumps(o,indent=2))
