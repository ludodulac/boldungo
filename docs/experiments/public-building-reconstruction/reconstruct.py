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

def render(a, verts, colors, faces, shade):
    # Rasterize mesh triangles with a simple per-pixel z-buffer.
    _, img, _, R, _, P = a
    H,W=img.shape[:2]
    pix,dep=project(P,verts)
    xy=pix[faces]
    ok=(dep[faces].min(1)>0)&(xy[:,:,0].max(1)>=0)&(xy[:,:,0].min(1)<W)&(xy[:,:,1].max(1)>=0)&(xy[:,:,1].min(1)<H)
    faces=faces[ok]; xy=xy[ok]; z=dep[faces]
    facecols=colors[faces].mean(1)
    if shade:
        t=verts[faces]
        n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]) @ R.T
        s=np.abs(n @ np.array([-.45,-.35,.8]))/np.maximum(np.linalg.norm(n,axis=1),1e-8)
        shade_col=(95+145*s)
        facecols=np.stack((shade_col*.93,shade_col,shade_col*1.04),-1)
    canvas=np.full((H,W,3),[28,38,47],dtype=np.uint8)
    zbuf=np.full((H,W),np.inf)
    # samples per pixel inside each face's integer bounding box
    for tri,ds,col in zip(xy,z,facecols):
        x0,y0=np.maximum(np.floor(tri.min(0)),0).astype(int)
        x1,y1=np.minimum(np.ceil(tri.max(0)),[W-1,H-1]).astype(int)
        if x1<x0 or y1<y0 or (x1-x0)*(y1-y0)>5000: continue
        a,b,c=tri; ab=b-a; ac=c-a
        det=ab[0]*ac[1]-ab[1]*ac[0]
        if abs(det)<.01:continue
        X,Y=np.meshgrid(np.arange(x0,x1+1)-a[0],np.arange(y0,y1+1)-a[1])
        u=(X*ac[1]-Y*ac[0])/det; v=(Y*ab[0]-X*ab[1])/det
        zs=(1-u-v)*ds[0]+u*ds[1]+v*ds[2]
        wall=zbuf[y0:y1+1,x0:x1+1]; patch=canvas[y0:y1+1,x0:x1+1]
        mask=(u>=0)&(v>=0)&(u+v<=1)&(zs<wall)
        wall[mask]=zs[mask];patch[mask]=col
    return canvas, np.isfinite(zbuf)

def write_obj(out,verts,colors,faces):
    with out.open('w') as f:
        f.write('# EPS public stereo triangle mesh; vertex colors normalized RGB\n')
        np.savetxt(f,np.c_[verts,colors/255.],fmt='v %.6f %.6f %.6f %.4f %.4f %.4f')
        np.savetxt(f,faces+1,fmt='f %d %d %d')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--width',type=int,default=760);parser.add_argument('--stride',type=int,default=5)
    parser.add_argument('--neighbors',type=int,default=1);parser.add_argument('--disparities',type=int,default=128)
    parser.add_argument('--held',type=int,default=4);parser.add_argument('--indices',nargs='+',type=int,default=[0,1,2,3,5,6])
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    ph=load(args.images,args.width)
    assert args.held not in args.indices
    poses=np.stack([ph[i][4] for i in args.indices])
    pairs=[]
    for row,i in enumerate(args.indices):
        order=np.argsort(np.linalg.norm(poses-poses[row],axis=1))
        choices=[args.indices[q] for q in order[1:]]
        pairs.extend((i,j) for j in choices[:args.neighbors])
    summary={'held':ph[args.held][0],'pairs':[(ph[i][0],ph[j][0]) for i,j in pairs],
             'render_width':args.width,'stride':args.stride,'neighbors':args.neighbors,'disparities':args.disparities}
    held=ph[args.held]
    truth=cv2.cvtColor(held[1],cv2.COLOR_BGR2RGB)
    Image.fromarray(truth).save(args.output/'held-photo.jpg')
    projected={}
    for mode in ('baseline','guarded'):
        vs,cs,fs=[],[],[]
        counts=[]
        for i,j in pairs:
            s=make_pair(ph[i],ph[j],mode,args.stride,args.disparities)
            if s is None:continue
            v,c,f,stats=s
            counts.append(stats)
            fs.append(f+sum(map(len,vs)));vs.append(v);cs.append(c)
        verts=np.concatenate(vs); colors=np.concatenate(cs);faces=np.concatenate(fs)
        used,rec=np.unique(faces,return_inverse=True)
        verts,colors,faces=verts[used],colors[used],rec.reshape(faces.shape)
        shape,mask=render(held,verts,colors,faces,True)
        color,_=render(held,verts,colors,faces,False)
        error=np.abs(color.astype(float)-truth)
        summary[mode]={'vertices':len(verts),'triangles':len(faces),'held_coverage':float(mask.mean()),
                       'held_rgb_mae_covered':float(error[mask].mean()) if mask.any() else None,'pair_stats':counts}
        Image.fromarray(shape).save(args.output/f'{mode}-geometry.jpg')
        Image.fromarray(color).save(args.output/f'{mode}-color.jpg')
        Image.fromarray(mask.astype(np.uint8)*255).save(args.output/f'{mode}-mask.png')
        projected[mode]=(mask,error)
        if mode=='guarded':write_obj(args.output/'reconstruction.obj',verts,colors,faces)
    common=projected['baseline'][0]&projected['guarded'][0]
    summary['common_pixels']={'fraction':float(common.mean()),
        'rgb_mae_baseline':float(projected['baseline'][1][common].mean()) if common.any() else None,
        'rgb_mae_guarded':float(projected['guarded'][1][common].mean()) if common.any() else None}
    (args.output/'results.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({m:{k:v for k,v in summary[m].items() if k!='pair_stats'} for m in ['baseline','guarded']}))
if __name__=='__main__':main()
