"""Re-estimate positions from five RGBs, then propose editable finite surfaces."""
import argparse, json, sqlite3, sys
from pathlib import Path
import cv2, numpy as np
from PIL import Image,ImageDraw
from scipy.spatial import ConvexHull
import pycolmap as pc

def data(con,table,pair):
    if table not in ("two_view_geometries","keypoints"):raise ValueError(table)
    key="pair_id" if table=="two_view_geometries" else "image_id"
    row=con.execute(f"SELECT rows,cols,data FROM {table} WHERE {key}=?",(pair,)).fetchone()
    if not row or not row[0]:return None
    return np.frombuffer(row[2], np.uint32 if key=="pair_id" else np.float32).reshape(row[:2])

def calibrate(images, out, training, holdout, source=None):
    db=out/'matches.db'; db.unlink(missing_ok=True)
    opt=pc.FeatureExtractionOptions();opt.num_threads=4;opt.max_image_size=1280;opt.sift.max_num_features=5200
    read=pc.ImageReaderOptions();read.camera_model='SIMPLE_PINHOLE';read.default_focal_length_factor=.87
    pc.extract_features(db,images,image_names=[*training,holdout],camera_mode=pc.CameraMode.SINGLE,
        reader_options=read,extraction_options=opt,device=pc.Device.cpu)
    opt=pc.FeatureMatchingOptions();opt.num_threads=4
    pc.match_exhaustive(db,matching_options=opt,device=pc.Device.cpu)
    opts=pc.IncrementalPipelineOptions()
    opts.image_names=set(training);opts.min_model_size=2;opts.num_threads=4
    opts.mapper.init_min_num_inliers=40
    opts.random_seed=308
    dst=out/'sfm';dst.mkdir(exist_ok=True)
    models=pc.incremental_mapping(db,images,dst,options=opts)
    if not models:raise RuntimeError('No common model registered')
    rec=max(models.values(),key=lambda m:m.num_reg_images())
    assert all(im.name!=holdout for im in rec.images.values())
    cam=next(iter(rec.cameras.values())); f,cx,cy=cam.params
    K=np.array([[f,0,cx],[0,f,cy],[0,0,1.]])
    centers=np.array([i.projection_center() for i in rec.images.values()])
    xyz=np.array([p.xyz for p in rec.points3D.values() if p.error<2.5])
    with sqlite3.connect(db) as con:
        hid=con.execute('SELECT image_id FROM images WHERE name=?',(holdout,)).fetchone()[0]
        hold_xy=data(con,'keypoints',hid)[:,:2]
        tracks={}
        for iid, im in rec.images.items():
            pair=min(iid,hid)*2147483647+max(iid,hid)
            matches=data(con,'two_view_geometries',pair)
            if matches is None:continue
            for j,h in (matches if iid<hid else matches[:,::-1]):
                pt=im.points2D[j]
                if not pt.has_point3D():continue
                if h in tracks and tracks[h]!=pt.point3D_id: tracks[h]=-1
                elif h not in tracks:tracks[h]=pt.point3D_id
        valid=[(i,p) for i,p in tracks.items() if p in rec.points3D]
    if len(valid)<18: raise RuntimeError(f'Too few known 3D points in holdout: {len(valid)}')
    uv=np.array([hold_xy[i] for i,_ in valid],float)
    pts=np.array([rec.points3D[p].xyz for _,p in valid],float)
    train=np.arange(len(pts))%3!=0
    ok,r,t,inl=cv2.solvePnPRansac(pts[train],uv[train],K,None,iterationsCount=2000,reprojectionError=5)
    if not ok: raise RuntimeError('Holdout pose not recovered')
    pred=cv2.projectPoints(pts[~train],r,t,K,None)[0][:,0,:]
    e=np.linalg.norm(pred-uv[~train],axis=1)
    poses=[(im.name,im.cam_from_world().rotation.matrix(),im.projection_center()) for im in rec.images.values()]
    dense_count=0
    if source:
        sys.path.insert(0,str(source.parent))
        from reconstruct import make_pair
        views=[]
        for name,Q,C in poses:
            photo=cv2.imread(str(images/name))
            H,W=photo.shape[:2]; shape=(760,round(H*760/W))
            Z=np.diag([shape[0]/W,shape[1]/H,1.])@K
            views.append((name,cv2.resize(photo,shape,interpolation=cv2.INTER_AREA),Z,Q,C,Z@np.c_[Q,-Q@C]))
        dense=[]
        for i,a in enumerate(views):
            candidates=sorted((np.linalg.norm(a[4]-b[4]),j) for j,b in enumerate(views) if j!=i)
            for _,j in candidates[:2]:
                d=make_pair(a,views[j],'guarded',7,160)
                if d is not None and len(d[2]):
                    supported=np.unique(d[2]);dense.append(d[0][supported])
        if dense:
            arr=np.concatenate(dense)
            # Do not let rectification outliers determine the overall volume.
            lo,hi=np.quantile(xyz,[.08,.92],axis=0); pad=np.linalg.norm(hi-lo)*.18
            dense=arr[((arr>=lo-pad)&(arr<=hi+pad)).all(1)]
            dense_count=len(dense)
            if dense_count:
                sample=np.random.default_rng(42).choice(dense_count,size=min(6500,dense_count),replace=False)
                xyz=np.concatenate([xyz,dense[sample]])
    return xyz,centers,poses,K,cv2.Rodrigues(r)[0],t.ravel(),{
        'num_registered':rec.num_reg_images(),'train_images':sorted(x.name for x in rec.images.values()),
        'num_points':len(xyz),'dense_pair_points_kept':dense_count,'focal_px':float(f),'holdout_2d3d_pose_inliers':len(inl),
        'holdout_check_points':len(e),'holdout_check_median_px':float(np.median(e)),
        'holdout_check_within_5px':float((e<5).mean())}

def planes(xyz, centers, *, camera_up, seed=95):
    rng=np.random.default_rng(seed)
    q=np.quantile(xyz,[.04,.96],axis=0)
    scale=np.linalg.norm(q[1]-q[0])
    p=xyz[((xyz>=q[0]-.12*scale)&(xyz<=q[1]+.12*scale)).all(1)]
    found=[]
    eps=.013*scale
    for i in range(10):
        if len(p)<45:break
        sub=p[rng.integers(0,len(p),(950,3))]
        n=np.cross(sub[:,1]-sub[:,0],sub[:,2]-sub[:,0])
        l=np.linalg.norm(n,axis=1)
        n=n[l>scale**2*.0008];focus=sub[l>scale**2*.0008,0]
        if len(n)==0:break
        n/=np.linalg.norm(n,axis=1)[:,None]
        d=(n*focus).sum(1)
        # Chunked tally avoids one dense O(points×hypotheses) allocation.
        counts=np.concatenate([(np.abs(p@n[a:a+100].T-d[a:a+100])<eps).sum(0) for a in range(0,len(n),100)])
        a=np.argmax(counts); inl=(abs(p@n[a]-d[a])<eps)
        if inl.sum()<max(45,len(xyz)*.022):break
        pts=p[inl];p=p[~inl]
        mu=np.mean(pts,0); _,_,basis=np.linalg.svd(pts-mu,full_matrices=False)
        n=basis[2];xy=(pts-mu)@basis[:2].T
        robust=np.quantile(xy,[.035,.965],axis=0); good=((xy>=robust[0])&(xy<=robust[1])).all(1)
        outline=xy[good][ConvexHull(xy[good]).vertices]
        found.append(dict(center=mu,normal=n,basis=basis[:2],outline=outline,pts=pts,
            rms=float(np.sqrt(np.mean(((pts-mu)@n)**2))),area=float(ConvexHull(outline).volume)))
    if not found: raise RuntimeError('No structurally supported plane')
    # Explicit coarse capture category, not ground truth or downloaded poses.
    up=np.asarray(camera_up,dtype=float); up/=max(1e-8,np.linalg.norm(up))
    level=[v for v in found if abs(v['normal']@up)>.86]
    ground=min(level,key=lambda v:v['center']@up) if level else None
    if ground is not None:
        up=ground['normal']*np.sign(up@ground['normal'])
    level_origin=ground['center'] if ground is not None else np.median(xyz,axis=0)
    pack=[]
    for i,v in enumerate(found):
        alignment=abs(up@v['normal'])
        elevation=float((v['center']-level_origin)@up/scale)
        if v is ground: label='ground_candidate'
        elif ground is not None and alignment>=.93 and elevation>.035: label='raised_horizontal_candidate'
        elif alignment<=.30: label='wall_candidate'
        elif ground is not None and .65<=alignment<.93 and elevation>.05: label='roof_slope_candidate'
        else: label='plane_unclassified'
        pack.append({'id':f'{label}_{i:02d}','role':label,'fits_vertices':(v['outline']@v['basis']+v['center']).tolist(),
             'support':len(v['pts']),'rms_relative':v['rms']/scale,'up_alignment':float(alignment),'relative_elevation':elevation,
             'unknown':'opening semantics, occlusion boundaries, thickness, hidden edges and material not inferred'})
    return pack,scale

def write_obj(path, objects):
    out=[]
    k=1
    colors={'ground_candidate':(.67,.62,.55),'raised_horizontal_candidate':(.80,.48,.30),
        'wall_candidate':(.42,.64,.77),'roof_slope_candidate':(.79,.33,.32),'plane_unclassified':(.56,.56,.58)}
    for ob in objects:
        vs=ob['fits_vertices']; c=colors[ob['role']]
        out.append(f"o {ob['id']}")
        for v in vs:out.append('v '+' '.join(format(n,'.7g') for n in [*v,*c]))
        out.append('f '+' '.join(str(i) for i in range(k,k+len(vs)))); k+=len(vs)
    path.write_text('\n'.join(out)+'\n')

def projection(out,image,K,R,t,obs):
    photo=Image.open(image).convert('RGB');im=photo.copy()
    draw=ImageDraw.Draw(im,'RGBA')
    outlines={'ground_candidate':'#f8bc60','raised_horizontal_candidate':'#ea674d',
        'wall_candidate':'#70def2','roof_slope_candidate':'#f06289','plane_unclassified':'#999999'}
    for ob in obs:
        p=np.array(ob['fits_vertices'])@R.T+t
        if (p[:,2]<=.001).any():continue
        p=p@K.T;coords=[tuple(v) for v in p[:,:2]/p[:,2,None]]
        color=outlines[ob['role']]
        draw.polygon(coords,fill=tuple(bytes.fromhex(color[1:]))+(24,))
        draw.line(coords+[coords[0]],fill=color,width=3)
    montage=Image.new('RGB',(1400,585),'#edf3f4')
    for i, frame in enumerate((photo,im)):
        frame.thumbnail((682,520)); montage.paste(frame,(12+700*i,45))
    d=ImageDraw.Draw(montage);d.text((12,14),'PHOTO RETENUE (HORS AJUSTEMENT DES SURFACES)',fill='black')
    d.text((712,14),'PROJECTION DES OBJETS 3D SUR LA MEME VUE',fill='black')
    montage.save(out/'overlay.jpg',quality=92)

def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('images',type=Path); arg.add_argument('out',type=Path)
    arg.add_argument('--capture',choices=('nadir','level'),required=True)
    arg.add_argument('--stereo-module',type=Path,help='Optional prior EPFL pixel-stereo routine (without using EPFL data)')
    arg.add_argument('--fit',required=True,nargs=5);arg.add_argument('--held',required=True)
    a=arg.parse_args()
    if a.held in a.fit or len(set(a.fit))!=5:raise ValueError('Five distinct training images plus one holdout')
    a.out.mkdir(parents=True,exist_ok=True)
    points,cs,poses,K,R,t,result=calibrate(a.images,a.out,a.fit,a.held,a.stereo_module)
    result['input']=a.fit;result['held']=a.held
    up=-np.median([Q[2 if a.capture=='nadir' else 1] for _,Q,_ in poses],axis=0)
    result['capture_prior']=a.capture
    ob,s=planes(points,cs,camera_up=up)
    result['scale']='relative SfM; no GPS no measurements no source poses'
    result['objects']=ob
    (a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    write_obj(a.out/'editable-objects.obj',ob)
    projection(a.out,a.images/a.held,K,R,t,ob)
    print({k:v for k,v in result.items() if k!='objects'})
if __name__=='__main__':main()
