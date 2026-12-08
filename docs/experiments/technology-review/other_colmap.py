"""Fresh CPU PyCOLMAP SfM, public-only pose ground truth, optional local views.

Produces aggregate metrics plus LOCAL point/pose panels; never contacts any
network destination. Keep the visualization and point cloud private for private inputs.
"""
import argparse
from itertools import combinations
import json
from pathlib import Path
import tempfile
from time import perf_counter

import cv2 as cv
import numpy as np
import pycolmap as pc

def angle(a,b):
    return float(np.degrees(np.arccos(np.clip(a @ b / (np.linalg.norm(a)*np.linalg.norm(b)), -1, 1))))

def poses_check(estimated, matrices):
    """Compare pose pairs directly, avoiding Sim3 fit on only three centers."""
    gt={}
    for i, p in matrices.items():
        P=np.loadtxt(p)
        _,R,C,*_=cv.decomposeProjectionMatrix(P.reshape(3,4))
        gt[i]=(R,(C[:3]/C[3]).ravel())
    pairs=[]
    for a,b in combinations(sorted(estimated.keys() & gt.keys()),2):
        r,c=estimated[a]; s,d=estimated[b]
        R,C=gt[a]; S,D=gt[b]
        # Check relative rotation and signed camera-local baseline directions.
        dev=(s@r.T)@(S@R.T).T
        rot=float(np.degrees(np.arccos(np.clip((np.trace(dev)-1)/2,-1,1))))
        shift=angle(r@(d-c),R@(D-C))
        pairs.append(dict(views=[a,b],relative_rotation_error_deg=rot,
                          baseline_direction_error_deg=shift))
    return pairs

def render(rec, arrays, names, dst):
    parts=[rec.images[key] for key in rec.reg_image_ids()]
    cloud=np.array([p.xyz for p in rec.points3D.values()]); colors=np.array([p.color[::-1] for p in rec.points3D.values()])
    if not len(cloud): return
    xyz=np.unique(np.clip(cloud, np.quantile(cloud,.015,axis=0),np.quantile(cloud,.985,axis=0)),axis=0)
    _,_,basis=np.linalg.svd(xyz-xyz.mean(axis=0),full_matrices=False)
    camera=np.array([p.projection_center() for p in parts])
    poster=np.full((540,1000,3),(20,28,40),np.uint8)
    for k,i in enumerate(range(min(5,len(arrays)))):
        row=arrays[i].copy()
        im=next((v for v in parts if names[v.name]==i),None)
        if im is not None:
            for q in im.points2D:
                if q.has_point3D():cv.circle(row,tuple(np.rint(q.xy).astype(int)),3,(40,245,65),-1)
        h,w=row.shape[:2]; ratio=min(190/w,165/h)
        pix=cv.resize(row,(round(w*ratio),round(h*ratio)),interpolation=cv.INTER_AREA)
        poster[32:32+pix.shape[0], k*200:k*200+pix.shape[1]]=pix
        cv.putText(poster,f"V{i+1} {('registered' if im else 'unregistered')}",(5+k*200,22),0,.53,(230,240,245),1,cv.LINE_AA)
    for k,axes in enumerate(((0,1),(0,2))):
        proj=cloud@basis[list(axes)].T; cams=camera@basis[list(axes)].T
        lo=np.min([np.quantile(proj,.015,axis=0),cams.min(axis=0)],axis=0)
        hi=np.max([np.quantile(proj,.985,axis=0),cams.max(axis=0)],axis=0)
        ratio=min(468/max(hi[0]-lo[0],1e-8),267/max(hi[1]-lo[1],1e-8))
        pixel=lambda p: tuple(np.rint((p-lo)*ratio+[15+k*500,242]).astype(int))
        for xy,color in zip(proj,colors):
            p=pixel(xy)
            if 5+k*500<=p[0]<495+k*500 and 219<=p[1]<527:
                cv.circle(poster,p,1,tuple(map(int,color)),-1)
        for q,p in zip(cams,parts):
            xy=pixel(q)
            cv.circle(poster,xy,5,(50,220,255),-1)
            cv.putText(poster,str(names[p.name]+1),(xy[0]+5,xy[1]+14),0,.45,(50,220,255),1)
        cv.putText(poster,('Sparse cloud principal plane' if k==0 else 'Cloud profile and camera centers'),
                   (10+k*500,225),0,.57,(230,240,245),1,cv.LINE_AA)
    cv.imwrite(str(dst),poster)

def run(paths,dst,truth=None):
    if not 2 <= len(paths) <= 16: raise ValueError('2–16 images')
    cv.setNumThreads(2); dst.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='sfm-local-') as tmp:
        tmp=Path(tmp); images=tmp/'images'; images.mkdir(); recdir=tmp/'sfm'; recdir.mkdir()
        arrays=[]; names={}; pmat={}
        for i,p in enumerate(paths):
            im=cv.imread(str(p)); h,w=im.shape[:2]
            scale=min(1.,1400/max(h,w)); im=cv.resize(im,(round(w*scale),round(h*scale)),interpolation=cv.INTER_AREA)
            name=f'{i+1:02}.png'; cv.imwrite(str(images/name),im); names[name]=i; arrays.append(im)
            if truth: pmat[i]=truth/(p.name+'.P')
        db=tmp/'db.sqlite'; t0=perf_counter()
        extraction=pc.FeatureExtractionOptions(num_threads=2,max_image_size=1400)
        extraction.sift.max_num_features=3500
        pc.extract_features(db,images,camera_mode=pc.CameraMode.PER_IMAGE,reader_options=pc.ImageReaderOptions(camera_model="SIMPLE_RADIAL"),
                            extraction_options=extraction,device=pc.Device.cpu)
        verify=pc.TwoViewGeometryOptions(); verify.ransac.random_seed=7
        pc.match_exhaustive(db,matching_options=pc.FeatureMatchingOptions(num_threads=2),
                            verification_options=verify,device=pc.Device.cpu)
        database=pc.Database.open(db)
        info=sorted(database.read_all_images(),key=lambda i:i.name)
        matches=[]
        for a,b in combinations(info,2):
            v=database.read_two_view_geometry(a.image_id,b.image_id) if database.exists_two_view_geometry(a.image_id,b.image_id) else None
            matches.append(dict(views=[names[a.name]+1,names[b.name]+1],verified=0 if v is None else len(v.inlier_matches)))
        database.close()
        opts=pc.IncrementalPipelineOptions()
        opts.num_threads=2; opts.random_seed=7; opts.use_prior_position=False; opts.extract_colors=True
        opts.min_model_size=2; opts.min_num_matches=15; opts.mapper.init_min_num_inliers=25
        opts.mapper.init_min_tri_angle=4.; opts.triangulation.ignore_two_view_tracks=False
        models=pc.incremental_mapping(db,images,recdir,options=opts)
        out=dict(input_views=len(paths),versions={'pycolmap':pc.__version__,'opencv':cv.__version__},
                 cpu_wall_s=round(perf_counter()-t0,2),pair_verified_matches=matches,models=[])
        for j,rec in enumerate(sorted(models.values(),key=lambda r:(-r.num_reg_images(),-r.num_points3D()))):
            rec.update_point_3d_errors()
            errors=[p.error for p in rec.points3D.values() if p.has_error()]
            cameras={names[rec.images[k].name]:(np.asarray(rec.images[k].cam_from_world().rotation.matrix()),
                                               np.asarray(rec.images[k].projection_center())) for k in rec.reg_image_ids()}
            out['models'].append(dict(views=[k+1 for k in sorted(cameras)],points=rec.num_points3D(),
                                      points_at_least_three_views=sum(p.track.length()>=3 for p in rec.points3D.values()),
                                      median_training_reprojection_px=None if not errors else float(np.median(errors)),
                                      independent_public_relative_pose=poses_check(cameras,pmat) if truth else None))
            if j==0:
                render(rec,arrays,names,dst/'colmap-panel.jpg')
                rec.export_PLY(dst/'colmap-local.ply')
    (dst/'colmap-summary.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('paths',nargs='+',type=Path)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--truth',type=Path)
    a=p.parse_args(); run(a.paths,a.out,a.truth)
