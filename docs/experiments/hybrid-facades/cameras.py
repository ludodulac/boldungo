"""Frame a photo against a fixed shell without letting the camera move geometry.

Input anchors must be host-facade points; reserve accessory points for review.
This estimates only framing, conditional on a candidate facade and focal range.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def fit(points, pixels, raster, focal_hint):
    w,h=raster
    p=np.asarray(points,dtype=np.float64)
    xy=np.asarray(pixels,dtype=np.float64)*[w,h]
    trials=[]
    for f in np.geomspace(.62*focal_hint,1.48*focal_hint,27):
        K=np.array([[f,0,w/2],[0,f,h/2],[0,0,1.]],dtype=float)
        ok,rs,ts,_=cv2.solvePnPGeneric(p,xy,K,None,flags=cv2.SOLVEPNP_IPPE)
        if not ok:
            continue
        for r,t in zip(rs,ts):
            r,t=cv2.solvePnPRefineLM(p, xy, K, None, r, t)
            R=cv2.Rodrigues(r)[0]
            c=(-R.T @ t).ravel()
            if np.min((p@R.T+t.ravel())[:,2]) < .02:
                continue
            q=cv2.projectPoints(p,r,t,K,None)[0][:,0,:]
            err=float(np.sqrt(np.mean(np.sum((q-xy)**2,axis=1))))
            # Weak focal prior for single-plane ambiguities, never e.g. accessory alignment.
            trials.append((err+.018*w*abs(np.log(f/focal_hint)),err,R,c,f))
    if not trials:
        raise ValueError("no conditional camera")
    _,err,R,c,f=min(trials,key=lambda t:t[0])
    return {"center":c.tolist(),"rotation_rows":R.tolist(),"principal":[w/2,h/2],
            "image_size":raster,"focal_px":f,"rms_px_training_only":err,
            "state":"conditional_facade_framing_not_validated_pose"}


def anchor_point(label,u,z,L,D,H):
    if label=="front": return (L,u*D,z*H)
    if label=="side": return (L-u*L,D,z*H)
    if label=="garden": return (u*L,0,z*H)
    raise ValueError(label)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("plan",type=Path)
    p.add_argument("anchors",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    plan=json.loads(a.plan.read_text())
    s=plan["shell"]
    dims=(s["length"],s["depth"],s["eave"])
    cameras={}
    for view,record in json.loads(a.anchors.read_text()).items():
        world=[anchor_point(record["panel"],u,z,*dims) for u,z,*_ in record["matches"]]
        rgb=[xy for *_,xy in record["matches"]]
        cameras[view]=fit(world,rgb,record["raster"],record["focal"])
    a.output.write_text(json.dumps(cameras,indent=2))
