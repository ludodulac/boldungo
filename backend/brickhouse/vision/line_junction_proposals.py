"""Unlabelled 2D junction proposals; not architectural identities or camera calibration."""
import itertools
import cv2 as cv
import numpy as np

def propose(image):
    scale=1000/max(image.shape[:2])
    image=cv.resize(image,None,fx=scale,fy=scale)
    lines=cv.createLineSegmentDetector().detect(cv.cvtColor(image,cv.COLOR_BGR2GRAY))[0]
    seg=[] if lines is None else [l[0].reshape(2,2) for l in lines if np.linalg.norm(l[0,:2]-l[0,2:])>=35]
    pts=[]
    for a,b in itertools.combinations(seg,2):
        u=a[1]-a[0]; v=b[1]-b[0]
        M=np.column_stack((u,-v))
        if abs(np.linalg.det(M))<.35*np.linalg.norm(u)*np.linalg.norm(v): continue
        t,s=np.linalg.solve(M,b[0]-a[0]); q=a[0]+t*u
        if min(t,1-t)*np.linalg.norm(u)<-8 or min(s,1-s)*np.linalg.norm(v)<-8: continue
        if min(abs(t),abs(1-t))*np.linalg.norm(u)>12 and min(abs(s),abs(1-s))*np.linalg.norm(v)>12: continue
        if not any(np.linalg.norm(q-r)<8 for r in pts): pts.append(q)
    return {"scale":scale,"segments":np.asarray(seg).tolist(),"junctions":np.asarray(pts).tolist()}
