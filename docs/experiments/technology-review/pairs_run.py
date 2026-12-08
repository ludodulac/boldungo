"""Offline DUSt3R/MASt3R pair probe; never commit --artifacts output.

Use official pinned checkouts and weights acquired separately. Public matrices
are withheld from the model and used only after inference. Private views have
no reference matrices and therefore do not support accuracy conclusions.
"""
import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path
import os
import resource
import subprocess
import sys
import time

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps, ImageDraw
from scipy.spatial import cKDTree

DUS='b568afecd51e1e7642f897e91090b43007fb324cb15d8f9395d191a9326a4725'
MAS='e28f91b488554653e2b46ddae9c78c1143e0bcb2e27d3e26cdb0b717f1568eb2'

def read(path,size):
    from PIL import Image
    with Image.open(path) as src:
        im=ImageOps.exif_transpose(src).convert('RGB')
        w,h=im.size
        target=tuple(max(16, 16*round(v*size/max(w,h)/16)) for v in (w,h))
        s=np.array(target)/[w,h]
        A=np.array([[s[0],0,(s[0]-1)/2],[0,s[1],(s[1]-1)/2],[0,0,1]])
        return np.asarray(im.resize(target,Image.Resampling.LANCZOS)).copy(),A

def calibrated(P,Q):
    # q, projection of p, and projection center epipole of camera A into B.
    _,_,v=np.linalg.svd(P)
    e=Q@v[-1]
    ex=np.array([[0,-e[2],e[1]],[e[2],0,-e[0]],[-e[1],e[0],0]])
    return ex@Q@np.linalg.pinv(P)

def rays(xyz, conf, kth=2):
    h,w=conf.shape
    j,i=np.mgrid[:h,:w]
    keep=(i%kth==0)&(j%kth==0)&(conf>=1.5)&np.isfinite(xyz).all(-1)
    return xyz[keep], np.c_[i[keep],j[keep]].astype(float)

def pose(xyz,conf):
    # Compare camera hypotheses fitted only to spatially held-in pixels.
    h,w=conf.shape
    xyz,xy=rays(xyz,conf,4)
    held=(xy[:,0]//16+3*(xy[:,1]//16)).astype(int)%4==0
    if min(sum(held),sum(~held))<30:
        return None, None, None
    train,uv=xyz[~held],xy[~held]
    sample=np.arange(0,len(train),max(1,len(train)//750))
    train,uv=train[sample],uv[sample]
    cv.setRNGSeed(20261208)
    candidates=[]
    for f in np.geomspace(.48,2.4,11)*max(h,w):
        k=np.array([[f,0,(w-1)/2],[0,f,(h-1)/2],[0,0,1.]])
        ok,r,t,inl=cv.solvePnPRansac(train,uv,k,None,iterationsCount=120,reprojectionError=2.)
        if not ok or inl is None or len(inl)<12:continue
        take=inl.ravel()
        r,t=cv.solvePnPRefineLM(train[take],uv[take],k,None,r,t)
        pred=cv.projectPoints(train,r,t,k,None)[0][:,0]
        err=np.linalg.norm(pred-uv,axis=1)
        candidates.append((np.median(err),k,r,t))
    if not candidates:return None,None,None
    _,k,r,t=min(candidates,key=lambda row:row[0])
    pred=cv.projectPoints(xyz[held],r,t,k,None)[0][:,0]
    err=np.linalg.norm(pred-xy[held],axis=1)
    R=cv.Rodrigues(r)[0]
    pos=(xyz[held]@R.T+t.ravel())[:,2]>0
    return {'held_count':int(sum(held)),'held_px_median':round(float(np.median(err)),3),
            'held_percent_le_2px':round(float(np.mean((err<=2)&pos))*100,2),
            'positive_depth_fraction':round(float(np.mean(pos)),4),
            'estimated_f_over_long_edge':round(k[0,0]/max(h,w),3)},R,-R.T@t.ravel()

def angle(a,b):
    if min(np.linalg.norm(a),np.linalg.norm(b))<1e-8:return None
    return round(float(np.degrees(np.arccos(np.clip(np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b)),-1,1)))),2)

def pose_error(Ra,Ca,Rb,Cb,P,Q):
    if Ra is None or Rb is None:return None
    _,A,c1,*_=cv.decomposeProjectionMatrix(P)
    _,B,c2,*_=cv.decomposeProjectionMatrix(Q)
    gt=B@A.T
    est=Rb@Ra.T
    re=np.degrees(np.arccos(np.clip((np.trace(est@gt.T)-1)/2,-1,1)))
    return {'rotation_deg':round(float(re),2),'baseline_direction_deg':angle(Ra@(Cb-Ca),
                            A@(c2[:3,0]/c2[3,0]-c1[:3,0]/c1[3,0]))}

def depth_error(P,Q, matches, xyz, R, C):
    """Check depth against calibrated triangulation of supported neural matches.

    Calibration poses are independent, matches are not. A single scale fit on
    first three of four disjoint source-tile folds is evaluated on the fourth.
    """
    from scipy.stats import spearmanr
    if len(matches)<20:return None
    uv=matches[:,:2]
    h=cv.triangulatePoints(P,Q,uv.T,matches[:,2:].T)
    with np.errstate(divide='ignore',invalid='ignore'):
        pts=(h[:3]/h[3:]).T
    _,Rp,Cp,*_=cv.decomposeProjectionMatrix(P)
    _,Rq,Cq,*_=cv.decomposeProjectionMatrix(Q)
    Cp=(Cp[:3]/Cp[3]).ravel();Cq=(Cq[:3]/Cq[3]).ravel()
    pp,qq=pts-Cp,pts-Cq
    a,b=pp@Rp[2],qq@Rq[2]
    with np.errstate(invalid='ignore',divide='ignore'):
        par=np.degrees(np.arccos(np.clip(np.sum(pp*qq,axis=1)/(np.linalg.norm(pp,axis=1)*np.linalg.norm(qq,axis=1)),-1,1)))
    i,j=np.rint(uv).astype(int).T
    est=xyz[j,i][:,2] if R is None else (xyz[j,i]-C)@R[2]
    good=np.isfinite(a)&np.isfinite(b)&np.isfinite(est)&(a>0)&(b>0)&(est>0)&(par>1.0)
    held=(uv[:,0]//16+3*(uv[:,1]//16)).astype(int)%4==0
    ne,nt=int(sum(good&held)),int(sum(good&~held))
    if min(ne,nt)<10:return {'fit_count':nt,'held_count':ne,'status':'insufficient'}
    scale=np.median(a[good&~held]/est[good&~held])
    pick=good&held
    err=abs(scale*est[pick]-a[pick])/a[pick]
    rho=spearmanr(est[pick],a[pick]).statistic
    return {'fit_count':nt,'held_count':ne,'status':'calibrated_diagnostic',
            'rank_correlation':round(float(rho),3) if np.isfinite(rho) else None,
            'median_relative_error':round(float(np.median(err)),4),
            'scale_fitted_on_disjoint_source_tiles':True}


def point_matches(a,ca,b,cb):
    def take(x,c):
        ok=(c.ravel()>1.5)&np.isfinite(x.reshape(-1,3)).all(-1)
        k=np.flatnonzero(ok)
        return x.reshape(-1,3)[ok],np.c_[k%x.shape[1],k//x.shape[1]]
    x,u=take(a,ca); y,v=take(b,cb)
    if not min(len(x),len(y)):return np.empty((0,4))
    _,ij=cKDTree(y).query(x);_,ji=cKDTree(x).query(y)
    i=np.flatnonzero(ji[ij]==np.arange(len(x)))
    return np.c_[u[i],v[ij[i]]]

def depth_img(z, c):
    z=np.where((c>=1.5)&(z>0)&np.isfinite(z),z,np.nan)
    lo,hi=np.nanpercentile(z,[5,95]) if np.isfinite(z).any() else (0,1)
    gray=np.uint8(np.nan_to_num(np.clip((z-lo)/max(1e-8,hi-lo),0,1))*255)
    rgb=cv.applyColorMap(gray,cv.COLORMAP_TURBO)[:,:,::-1].copy()
    rgb[~np.isfinite(z)]=0
    return rgb

def plot_cloud(xyz,rgb,conf,shape=(340,230)):
    W,H=shape
    keep=(conf>=1.5)&(xyz[:,:,2]>0)&np.isfinite(xyz).all(-1)
    points=xyz[keep]; cols=rgb[keep]
    im=np.full((H,W,3),[20,28,40],np.uint8)
    if len(points)<20:return im
    co=points[:,[0,2]]
    lo,hi=np.percentile(co,[2,98],axis=0)
    good=np.all((co>lo)&(co<hi),axis=1)
    uv=np.int32(10+(co[good]-lo)/np.maximum(hi-lo,1e-6)*[W-20,H-20])
    # x versus predicted depth, not a plan in surveyed ground coordinates.
    im[uv[:,1],uv[:,0]]=cols[good]
    return im

def ply(path,xyz,rgb,c):
    keep=(c>=1.5)&(xyz[:,:,2]>0)&np.isfinite(xyz).all(-1)
    p=xyz[keep][::3]; k=rgb[keep][::3]
    data=np.empty(len(p),dtype=[(q,'<f4') for q in 'xyz']+[(q,'u1') for q in ['red','green','blue']])
    for n,col in zip(data.dtype.names,np.c_[p,k].T): data[n]=col
    with path.open('wb') as f:
        f.write((f'ply\nformat binary_little_endian 1.0\nelement vertex {len(data)}\n'
             +'property float x\nproperty float y\nproperty float z\n'
             +'property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n').encode())
        f.write(data.tobytes())

def card(path, name, pair, a,b,x,y,z,c):
    from PIL import Image
    canvas=Image.new('RGB',(1050,522),(22,32,49)); d=ImageDraw.Draw(canvas)
    d.text((12,10),f'{name.upper()} | PAIR {pair} | not metric - selected matches and predicted depth',fill='white')
    box=(470,205); coords=[]
    for im,l in [(a,12),(b,535)]:
        pic=Image.fromarray(im); pic.thumbnail(box)
        canvas.paste(pic,(l,44))
        coords.append(np.c_[pic.width/im.shape[1],pic.height/im.shape[0]].ravel())
    if len(x):
        ii=np.linspace(0,len(x)-1,min(len(x),65)).astype(int)
        for t in ii:
            p=x[t]*coords[0]+[12,44];q=y[t]*coords[1]+[535,44]
            d.line([tuple(p),tuple(q)],(46,234,159),1)
    pic=Image.fromarray(depth_img(z[:,:,2],c));pic.thumbnail((510,228))
    canvas.paste(pic,(12,283));d.text((12,260),'Depth in source image (dark = below confidence)',fill='white')
    cloud=Image.fromarray(plot_cloud(z,a,c,(510,228)));canvas.paste(cloud,(535,283))
    d.text((535,260),'Point map: x versus relative depth (not a floor plan)',fill='white')
    canvas.save(path,quality=91)

def run(args):
    sys.path.insert(0,str(args.bold.resolve()/"scripts"))
    from audit_mast3r_cpu import deny_network, audit_pair, residuals, prepare_matches
    from audit_dust3r_cpu import load_weights, sift_matches
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
                      HF_HUB_DISABLE_TELEMETRY='1',CUDA_VISIBLE_DEVICES='')
    sys.addaudithook(deny_network)
    import torch
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    cv.setNumThreads(args.threads)
    upstream=args.upstream.resolve()
    dustsrc=upstream/'dust3r'
    sys.path[:0]=[str(upstream),str(dustsrc)]
    start=time.monotonic()
    if args.model=='dust':
        model=load_weights(args.weights,dustsrc,DUS)
    else:
        from mast3r.model import AsymmetricMASt3R
        from mast3r.fast_nn import fast_reciprocal_NNs
        with args.weights.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=MAS:raise ValueError('Checkpoint mismatch')
        original=torch.load
        def mmap_load(file,*p,**kw):
            if isinstance(file,(str,Path)) and Path(file).resolve()==args.weights.resolve():
                kw.setdefault('mmap',True)
            return original(file,*p,**kw)
        torch.load=mmap_load
        try:model=AsymmetricMASt3R.from_pretrained(str(args.weights)).eval()
        finally:torch.load=original
    out={'model':args.model,'resize_long_edge':args.size,'threads':args.threads,
         'torch':torch.__version__,'checkpoint_sha256':DUS if args.model=='dust' else MAS,
         'upstream':{t.name:subprocess.check_output(['git','-C',str(t),'rev-parse','HEAD'],text=True).strip()
                     for t in (upstream,dustsrc,dustsrc/'croco')},
         'load_seconds':round(time.monotonic()-start,2),'pairs':{}}
    paths=args.photos
    rasters=[read(p,args.size) for p in paths]
    def frame(im,index):
        return {'img':torch.from_numpy(im).permute(2,0,1)[None].float()/127.5-1,
            'true_shape':torch.tensor([im.shape[:2]]),'instance':[str(index)]}
    inputs=[frame(im,i) for i,(im,_) in enumerate(rasters)]
    for i,j in combinations(range(len(paths)),2):
        pair=f'{i+1}-{j+1}'
        if args.pairs and pair not in args.pairs:continue
        a,A=rasters[i]; b,B=rasters[j]
        t=time.monotonic()
        with torch.inference_mode(): pa,pb=model(inputs[i],inputs[j])
        secs=round(time.monotonic()-t,2)
        xa,xb=pa['pts3d'][0].numpy(),pb['pts3d_in_other_view'][0].numpy()
        ca,cb=pa['conf'][0].numpy(),pb['conf'][0].numpy()
        if args.model=='mast':
            u,v=fast_reciprocal_NNs(pa['desc'][0],pb['desc'][0],subsample_or_initxy1=8,
                                       device='cpu',dist='dot',block_size=2048)
            matches=np.c_[u,v]
        else:
            matches=point_matches(xa,ca,xb,cb)
        sift=np.column_stack(sift_matches(a,b))
        row={'forward_seconds':secs,'matches':{},'input_shapes':[list(a.shape[:2]),list(b.shape[:2])]}
        ar,Ra,Ca=pose(xa,ca)
        br,Rb,Cb=pose(xb,cb)
        row['self_consistency_camera']=[ar,br]
        P=Q=F=None
        if args.kind=='public':
            P=A@np.loadtxt(str(paths[i])+'.P');Q=B@np.loadtxt(str(paths[j])+'.P')
            F=calibrated(P,Q)
            row['calibrated_camera_comparison']=pose_error(Ra,Ca,Rb,Cb,P,Q)
        goods=np.empty((0,4))
        for key,pairs in [('neural',matches),('sift',sift)]:
            if args.kind=='public':
                pairs=prepare_matches(pairs,a.shape[:2],b.shape[:2]);err=residuals(F,pairs)
                met={'candidates':len(pairs),'within_1pt5_processed_px':int(sum(err<=1.5)),
                 'within_1pt5_fraction':round(float(np.mean(err<=1.5)),4) if len(err) else None,
                 'median_calibrated_error_px':round(float(np.median(err)),3) if len(err) else None}
                if key=='neural': goods=pairs[err<=1.5]
            else:
                met, _, held=audit_pair(pairs,a.shape[:2],b.shape[:2],i*31+j)
                if key=='neural': goods=held
            row['matches'][key]=met
        if P is not None:row['public_depth_comparison']=depth_error(P,Q,goods,xa,Ra,Ca)
        row['cloud_pixels_conf_ge_1pt5']=int(np.sum((ca>=1.5)&(xa[:,:,2]>0)&np.isfinite(xa).all(-1)))
        if args.artifacts and (not args.visual or pair in args.visual):
            stem=args.artifacts/f'{args.kind}-{args.model}-{args.size}-{pair}'
            card(stem.with_suffix('.jpg'),args.model,pair,a,b,goods[:,:2],goods[:,2:],xa,ca)
            ply(stem.with_suffix('.ply'),xa,a,ca)
            np.savez_compressed(stem.with_suffix('.npz'),xyz_a=xa,xyz_b=xb,conf_a=ca,conf_b=cb,rgb=a,
                                source_shape=a.shape[:2],projection_a=Ra, projection_b=Rb,
                                center_a=Ca,center_b=Cb)
        out['pairs'][pair]=row
        print(args.kind,args.model,pair,json.dumps(row,ensure_ascii=False),flush=True)
        args.out.write_text(json.dumps(out,indent=2)+'\n')
        del pa,pb
    out['max_rss_mib']=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)
    args.out.write_text(json.dumps(out,indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--upstream',required=True,type=Path);p.add_argument('--bold',required=True,type=Path)
    p.add_argument('--weights',required=True,type=Path);p.add_argument('--model',choices=['dust','mast'],required=True)
    p.add_argument('--kind',choices=['private','public'],required=True);p.add_argument('--photos',nargs='+',type=Path,required=True)
    p.add_argument('--threads',type=int,default=2);p.add_argument('--size',type=int,required=True)
    p.add_argument('--pairs',nargs='+');p.add_argument('--visual',nargs='+')
    p.add_argument('--artifacts',type=Path);p.add_argument('--out',required=True,type=Path)
    run(p.parse_args())
