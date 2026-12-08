"""MoGe2 local depth, normal and cloud inference, with calibrated public control."""
import argparse
import json
from pathlib import Path
from time import perf_counter
import resource
import socket

# Offline guard: this script takes a checkpoint, not a Hub identifier.
def deny_network(*args, **kwargs):
    raise RuntimeError("Network disabled for local photo inference")
socket.socket.connect = deny_network
socket.socket.connect_ex = deny_network

import cv2 as cv
import numpy as np
import torch
from moge.model.v2 import MoGeModel

def read(path):
    im=cv.imread(str(path))
    if im is None: raise ValueError(f'Undecodable {path.name}')
    h,w=im.shape[:2]; ratio=min(1.,640/max(w,h))
    return cv.resize(im,(round(w*ratio),round(h*ratio)),interpolation=cv.INTER_AREA), (w,h)

def sample(d,xy):
    p=np.rint(xy).astype(int);return d[p[:,1],p[:,0]]

def calibration(imshape, oldshape, path):
    P=np.loadtxt(path).reshape(3,4)
    K,R,T,*_=cv.decomposeProjectionMatrix(P)
    K=K/K[2,2]
    h,w=imshape[:2]; oldw,oldh=oldshape
    return np.diag([w/oldw,h/oldh,1.])@K@np.column_stack([R,-R@(T[:3]/T[3])]),R,-R@(T[:3]/T[3])

def calibrated_errors(a,b,base):
    sift=cv.SIFT_create(nfeatures=3500); am,ad=sift.detectAndCompute(a['im'],None); bm,bd=sift.detectAndCompute(b['im'],None)
    bf=cv.BFMatcher()
    def m(x,y):
        return {q.queryIdx:q.trainIdx for group in bf.knnMatch(x,y,k=2) if len(group)==2 for q,r in [group] if q.distance<.75*r.distance}
    f,r=m(ad,bd),m(bd,ad); mr=[(i,j) for i,j in f.items() if r.get(j)==i]
    u,v=np.float64([am[i].pt for i,j in mr]),np.float64([bm[j].pt for i,j in mr])
    Pa,Ra,Ta=calibration(a['im'].shape,a['old'],base/(a['name']+'.P'))
    Pb,Rb,Tb=calibration(b['im'].shape,b['old'],base/(b['name']+'.P'))
    x=cv.triangulatePoints(Pa,Pb,u.T,v.T).T
    X=x[:,:3]/x[:,3:]
    ra,rb=X@Pa[:,:3].T+Pa[:,3],X@Pb[:,:3].T+Pb[:,3]
    da,db=(X@Ra.T+Ta.ravel())[:,2],(X@Rb.T+Tb.ravel())[:,2]
    aa,bb=sample(a['depth'],u),sample(b['depth'],v)
    valid=(da>0)&(db>0)&np.isfinite(aa)&np.isfinite(bb)&(aa>0)&(bb>0)
    valid &= (np.linalg.norm(ra[:,:2]/ra[:,2:]-u,axis=1)<1.5)&(np.linalg.norm(rb[:,:2]/rb[:,2:]-v,axis=1)<1.5)
    u,v,da,db,aa,bb=u[valid],v[valid],da[valid],db[valid],aa[valid],bb[valid]
    fit=(u[:,0]//80+u[:,1]//80)%2==0
    if min(fit.sum(),(~fit).sum())<12: return {'status':'insufficient_split'}
    # Fit only the scale on spatially disjoint A tiles. B evaluates transfer
    # without any B-specific scale or pose fit; the GT file poses are external.
    scale=float(np.median(da[fit]/aa[fit]))
    hold=~fit
    ae=np.abs(aa[hold]*scale/da[hold]-1)
    be=np.abs(bb[hold]*scale/db[hold]-1)
    na=sample(a['normal'],u[hold])@Ra; nb=sample(b['normal'],v[hold])@Rb
    norms=np.linalg.norm(na,axis=1)*np.linalg.norm(nb,axis=1)
    use=norms>1.e-6
    orientation=np.degrees(np.arccos(np.clip(np.abs(np.sum(na[use]*nb[use],axis=1)/norms[use]),0,1)))
    return dict(relative_depth_check='external calibrated triangulation; scale fit in checkerboard A only',
                mutual_sift=len(mr),scale_fit_points=int(fit.sum()),held_points=int(hold.sum()),
                held_a_median_abs_rel_pct=100*float(np.median(ae)),held_b_median_abs_rel_pct=100*float(np.median(be)),
                held_normal_abs_orientation_disagreement_median_deg=None if not len(orientation) else float(np.median(orientation)),
                held_normal_abs_orientation_disagreement_p90_deg=None if not len(orientation) else float(np.quantile(orientation,.9)),
                held_a_p90_abs_rel_pct=100*float(np.quantile(ae,.9)),held_b_p90_abs_rel_pct=100*float(np.quantile(be,.9)))

def save_view(p,base,label):
    im=p['im']; H,W=im.shape[:2]
    d=p['depth']; good=np.isfinite(d)&(d>0)
    ds=np.zeros_like(d,np.uint8)
    if np.any(good):
        lo,hi=np.quantile(d[good],[.05,.95]); ds[good]=(np.clip((d[good]-lo)/max(hi-lo,1e-8),0.,1.)*255.).astype(np.uint8)
    color=cv.applyColorMap(ds,cv.COLORMAP_TURBO);color[~good]=0
    normals=np.uint8(np.clip((p['normal'][...,::-1]+1)*127.5,0,255));normals[~good]=0
    panel=cv.hconcat([im,color,normals]);panel=cv.copyMakeBorder(panel,32,0,0,0,cv.BORDER_CONSTANT,value=(20,28,40))
    for j,title in enumerate([f'{label} photo','Depth (local colors)','Surface normals (RGB)']):
        cv.putText(panel,title,(j*W+5,23),0,.55,(244,244,235),1,cv.LINE_AA)
    cv.imwrite(str(base/f'moge-{label}.jpg'),panel)
    pts=p['points'][::3,::3].reshape(-1,3)
    rgb=im[::3,::3,::-1].reshape(-1,3)
    use=np.isfinite(pts).all(axis=1)
    if use.sum():
        xyz=pts[use]; cols=rgb[use]
        with open(base/f'moge-{label}.ply','w') as f:
            f.write(f'ply\nformat ascii 1.0\nelement vertex {len(xyz)}\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n')
            np.savetxt(f,np.column_stack([xyz,cols]),fmt=['%.5f']*3+['%d']*3)

def run(weights,paths,out,truth=None):
    if not weights.is_file(): raise ValueError('Local checkpoint required')
    torch.set_num_threads(2); cv.setNumThreads(2); out.mkdir(parents=True,exist_ok=True)
    t0=perf_counter(); model=MoGeModel.from_pretrained(weights).eval()
    load=perf_counter()-t0
    rows=[]; summary=[]
    for i,p in enumerate(paths,1):
        im,old=read(p)
        arr=torch.from_numpy(im[...,::-1].copy()).permute(2,0,1)/255.
        t0=perf_counter(); output=model.infer(arr,num_tokens=800,use_fp16=False)
        dt=perf_counter()-t0
        row={k:v.cpu().numpy() for k,v in output.items()}
        row.update(im=im,old=old,name=p.name)
        rows.append(row);save_view(row,out,f'V{i}')
        d=row['depth']; ok=np.isfinite(d)&(d>0)
        summary.append(dict(view=i,cpu_seconds=round(dt,2),size=list(im.shape[:2][::-1]),valid_fraction=float(ok.mean()),
                            has_normals=bool('normal' in row),normalized_fx=float(row['intrinsics'][0,0])))
    pairs=[dict(views=[1,i],**calibrated_errors(rows[0],x,truth)) for i,x in enumerate(rows[1:],2)] if truth else []
    report=dict(checkpoint='Ruicheng/moge-2-vits-normal',license='MIT',independent_single_view=True,
                torch=torch.__version__,threads=2,cpu_model_load_seconds=round(load,2),peak_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1),
                outputs=summary,public_relative_depth_tests=pairs,
                no_camera_extrinsics=True,metric_scale_independently_verified=False)
    (out/'moge-summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('paths',nargs='+',type=Path)
    p.add_argument('--weights',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--truth',type=Path)
    a=p.parse_args(); run(a.weights,a.paths,a.out,a.truth)
