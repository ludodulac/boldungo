"""Dense stereo on EPFL calibrated photos, triangle meshes from supported depth.

No LiDAR or object annotations. Training pairs never use the reserved photo.
Widths and camera matrices must correspond to the undistorted originals.
"""
from pathlib import Path
import argparse, json, cv2
import numpy as np
from PIL import Image, ImageDraw

def load(folder, width):
    photos = []
    for p in sorted(folder.glob('*.png.P')):
        image_path = p.with_suffix('')
        raw = cv2.imread(str(image_path))
        if raw is None: continue
        h, w = raw.shape[:2]
        shape = width, round(h * width / w)
        P = np.diag([shape[0]/w, shape[1]/h, 1]) @ np.loadtxt(p)
        K,R,C,*_ = cv2.decomposeProjectionMatrix(P)
        C = (C[:3] / C[3]).ravel()
        K = K / K[2,2]
        photos.append((p.name[:4], cv2.resize(raw, shape, interpolation=cv2.INTER_AREA),
                       K, R, C, K @ np.c_[R, -R @ C]))
    return photos

def make_pair(a,b,mode,stride,ranges):
    _, ima, Ka, Ra, Ca, _ = a
    _, imb, Kb, Rb, Cb, _ = b
    H,W = ima.shape[:2]
    base = np.linalg.norm(Cb-Ca)
    R = Rb @ Ra.T
    t = Rb @ (Ca - Cb)
    Q1,Q2,P1,P2,Q,_,_ = cv2.stereoRectify(Ka,None,Kb,None,(W,H),R,t,
                                            flags=cv2.CALIB_ZERO_DISPARITY,alpha=-1)
    if abs(P2[0,3]) < abs(P2[1,3]): return None
    mx,my = cv2.initUndistortRectifyMap(Ka,None,Q1,P1,(W,H),cv2.CV_32FC1)
    mx2,my2 = cv2.initUndistortRectifyMap(Kb,None,Q2,P2,(W,H),cv2.CV_32FC1)
    ar = cv2.remap(ima,mx,my,cv2.INTER_LINEAR)
    br = cv2.remap(imb,mx2,my2,cv2.INTER_LINEAR)
    ga,gb=[cv2.cvtColor(x,cv2.COLOR_BGR2GRAY) for x in (ar,br)]
    m0=0 if P2[0,3]<0 else -ranges
    def disp(x,y,start):
        return cv2.StereoSGBM_create(minDisparity=start,numDisparities=ranges,blockSize=5,
            P1=8*25,P2=32*25,disp12MaxDiff=1, uniquenessRatio=10,speckleWindowSize=55,
            speckleRange=2,mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY).compute(x,y)/16.
    da=disp(ga,gb,m0)
    y,x=np.indices((H,W))
    xb=np.clip(np.rint(x-da).astype(int),0,W-1)
    mask=(da>m0-.25)&(ga>5)&(gb[y,xb]>5)&(np.abs(da)>2)
    if mode=='guarded':
        rev=-ranges if m0==0 else 0
        db=disp(gb,ga,rev)
        mask &= (np.abs(da+db[y,xb])<=1.5)&(db[y,xb]>rev-.25)
    local=cv2.reprojectImageTo3D(da.astype('float32'),Q)
    mask &= (local[:,:,2]>base*2)&(local[:,:,2]<base*105)&np.isfinite(local).all(-1)
    local=local[::stride,::stride]; mask=mask[::stride,::stride]
    color=ar[::stride,::stride,::-1]
    z=local[:,:,2]
    ids=np.full(mask.shape,-1);ids[mask]=np.arange(mask.sum())
    points=local[mask]@(Q1@Ra)+Ca
    tris=[]
    for offsets in (((0,0),(1,0),(1,1)),((0,0),(1,1),(0,1))):
        ns=[ids[r:ids.shape[0]+r-1,c:ids.shape[1]+c-1] for r,c in offsets]
        zs=[np.where(np.isfinite(z[r:z.shape[0]+r-1,c:z.shape[1]+c-1]),
                     z[r:z.shape[0]+r-1,c:z.shape[1]+c-1],0) for r,c in offsets]
        good=(np.minimum.reduce(ns)>=0)&(np.ptp(zs,axis=0)<.025*np.maximum.reduce(zs))
        tris.append(np.stack([v[good] for v in ns],-1))
    return points,color[mask],np.concatenate(tris),{'valid_fraction':float(mask.mean()),'baseline':float(base)}

def project(P,xyz):
    pr=np.c_[xyz,np.ones(len(xyz))]@P.T
    return pr[:,:2]/pr[:,2:3],pr[:,2]
