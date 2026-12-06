"""Public Sceaux transfer: fit structure from images, then localize sealed views.

Only the published intrinsic matrix is supplied; neither source poses,
owner measurements, nor a reference model enter the fit.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path
import shutil

import cv2 as cv
import numpy as np
import pycolmap as pc

from scripts import benchmark_external_massings as mass

SOURCE = "https://github.com/openMVG/ImageDataset_SceauxCastle"
SOURCE_COMMIT = "fde7f5faba555e3c54700477c304488613346a19"
SEALED = ("100_7103.JPG", "100_7105.JPG")


def graph_subset(nodes, counts, *, min_support=30, neighbors=2):
    """Retain a maximum-strength forest and strong local edges, not fake bridges."""
    root = {n: n for n in nodes}
    def find(n):
        while root[n] != n:
            n = root[n]
        return n

    edges = sorted(((int(v), *sorted(k)) for k,v in counts.items() if v>=min_support),
                   key=lambda row: (-row[0], row[1], row[2]))
    kept = set()
    for _,a,b in edges:
        if find(a) != find(b):
            root[find(a)] = find(b)
            kept.add((a,b))
    for node in root:
        kept.update([tuple(edge[1:]) for edge in edges if node in edge[1:]][:neighbors])
    return kept


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(directory, names, matrix, out):
    out.mkdir()
    for name in names:
        if "/" in name or "\\" in name:
            raise ValueError("Expected plain file names")
        rgb = cv.imread(str(directory/name),cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
        if rgb is None or rgb.shape[:2] != (2128,2832):
            raise ValueError(f"Unexpected size in {name}")
        # Preserve published lens geometry with one known scale factor. Strip EXIF
        # and location before extraction, ensuring no pose priors can be loaded.
        frame=cv.resize(rgb,(1416,1064),interpolation=cv.INTER_AREA)
        if not cv.imwrite(str(out/name),frame,[cv.IMWRITE_JPEG_QUALITY,96]):
            raise OSError("Could not write resized image")
    db=out.with_suffix(".db")
    params=(matrix[0,0],matrix[1,1],matrix[0,2],matrix[1,2])
    opts=pc.ImageReaderOptions(camera_model="PINHOLE",camera_params=",".join(map(str,params)))
    pc.extract_features(db,out,camera_mode=pc.CameraMode.SINGLE,reader_options=opts,
                        extraction_options=pc.FeatureExtractionOptions(num_threads=4,max_image_size=1416),
                        device=pc.Device.cpu)
    return db


def rebuild(db, directory, out):
    out.mkdir()
    opts=pc.IncrementalPipelineOptions(num_threads=4,random_seed=3,min_model_size=3,
         ba_refine_focal_length=False,ba_refine_principal_point=False,ba_refine_extra_params=False,
         use_prior_position=False,extract_colors=False)
    opts.mapper.init_min_tri_angle=5
    opts.mapper.abs_pose_refine_focal_length=False
    opts.mapper.abs_pose_refine_extra_params=False
    models=pc.incremental_mapping(db,directory,out,options=opts)
    selected=max(models.values(),key=lambda m:(m.num_reg_images(),m.num_points3D()), default=None)
    summary=sorted(({"registered":m.num_reg_images(),"points":m.num_points3D(),
                     "mean_reprojection_px":m.compute_mean_reprojection_error()}
                    for m in models.values()),key=lambda r:-r["registered"])
    return selected,summary


def mutual_sift(a,b):
    if min(len(a),len(b))<2:
        return []
    sift=cv.BFMatcher(cv.NORM_L2)
    def good(x,y):
        return {m.queryIdx:(m.trainIdx,float(m.distance/(n.distance+1e-10)))
                for group in sift.knnMatch(x,y,k=2) if len(group)==2
                for m,n in [group] if m.distance<.77*n.distance}
    ab,ba=good(a,b),good(b,a)
    return [(i,j,ratio) for i,(j,ratio) in ab.items() if j in ba and ba[j][0]==i]


def feature_rows(db, img_id):
    return (np.asarray(db.read_keypoints(img_id)[:,:2],dtype=float),
            np.ascontiguousarray(db.read_descriptors(img_id).data,dtype=np.float32))


def select_correspondences(candidates):
    """Deterministic priority: multiple matching cameras, then descriptor margin."""
    groups=collections.defaultdict(list)
    for i,point,quality in candidates:
        groups[(i,point)].append(quality)
    ordered=sorted(groups,key=lambda pair:(-len(groups[pair]),min(groups[pair]),*pair))
    used_key,used_point,selected=set(),set(),[]
    for key,point in ordered:
        if key in used_key or point in used_point:
            continue
        selected.append((key,point))
        used_key.add(key)
        used_point.add(point)
    return selected


def localize(hold, fit, scene, names, k):
    images=[scene.image(i) for i in scene.reg_image_ids()]
    training=[]
    for im in images:
        _,desc=feature_rows(fit,im.image_id)
        ids=[int(p.point3D_id) if p.has_point3D() else None for p in im.points2D]
        if len(desc)!=len(ids):
            raise ValueError("Mismatch between database keypoints and scene tracks")
        training.append((desc,ids))
    rows,frames=[],[]
    for name in names:
        i=hold.read_image_with_name(name).image_id
        xy,desc=feature_rows(hold,i)
        candidates=[]
        for t,ids in training:
            candidates.extend((a,ids[b],score) for a,b,score in mutual_sift(desc,t)
                              if ids[b] is not None)
        selected=select_correspondences(candidates)
        pixels=np.asarray([xy[i] for i,_ in selected],dtype=float).reshape(-1,2)
        world=np.asarray([scene.point3D(n).xyz for _,n in selected],dtype=float).reshape(-1,3)
        # Entire photographs held out from shape fit. Within each, use disjoint
        # image cells for camera localization and checking fixed 3D landmarks.
        cells=np.floor(pixels/105).astype(int)
        verification=(cells.sum(axis=1)%2)==1
        report={"name":name,"matched":len(world),"pose_points":int((~verification).sum()),
                "check_points":int(verification.sum()),"pose_status":"not_registered"}
        rows.append(report)
        if min(verification.sum(),(~verification).sum())<12:
            continue
        camera=pc.Camera(model="PINHOLE",width=1416,height=1064,
                         params=np.array((k[0,0],k[1,1],k[0,2],k[1,2])))
        opts=pc.AbsolutePoseEstimationOptions()
        opts.ransac.max_error=3.
        opts.ransac.random_seed=3
        res=pc.estimate_and_refine_absolute_pose(pixels[~verification],world[~verification],camera,opts)
        if not res or res["num_inliers"]<12:
            continue
        rt=res["cam_from_world"].matrix()
        p=k@rt
        pred,z=mass.project(p,world[verification])
        errors=np.linalg.norm(pred-pixels[verification],axis=1)
        errors=np.where(z>0,errors,np.inf)
        finite=errors[np.isfinite(errors)]
        report.update(pose_status="registered",pose_inliers=int(res["num_inliers"]),
                      check_front_points=len(finite),
                      check_median_px=float(np.median(finite)) if len(finite) else None,
                      check_p90_px=float(np.quantile(finite,.90)) if len(finite) else None,
                      check_fraction_within_3px=float(np.mean(errors<=3)))
        # Novel stereo tracks must not have model-track links in either view,
        # even if excluded from the final pose correspondence selection.
        linked={a for a,_,_ in candidates}
        fresh=np.array([i for i in range(len(xy)) if i not in linked],dtype=int)
        frames.append({"p":p,"eye":(-rt[:,:3].T@rt[:,3]),"desc":desc[fresh],
                       "positions":xy[fresh],"name":name})
    return rows,frames


def reconstruct(directory,out):
    all_names=sorted(p.name for p in directory.glob("*.JPG"))
    if len(all_names)!=11 or not set(SEALED)<=set(all_names):
        raise ValueError("Expected the pinned openMVG 11-photo sequence")
    matrices=np.loadtxt(directory/"K.txt")
    if matrices.shape!=(3,3):
        raise ValueError("Bad calibration")
    k=np.diag((.5,.5,1.))@matrices
    train=[x for x in all_names if x not in SEALED]
    train_db=extract(directory,train,k,out/"fit")
    hold_db=extract(directory,SEALED,k,out/"holdout")
    pc.match_exhaustive(train_db,device=pc.Device.cpu,
                        matching_options=pc.FeatureMatchingOptions(num_threads=4))
    with pc.Database.open(train_db) as db:
        pairids,counts=db.read_two_view_geometry_num_inliers()
        count=dict(zip(map(pc.pair_id_to_image_pair,pairids),counts,strict=True))
        nodes={i.image_id:i.name for i in db.read_all_images()}
    keep=graph_subset(nodes,count)
    compact=out/"overlap.db"
    shutil.copyfile(train_db,compact)
    with pc.Database.open(compact) as db:
        for i,j in count.keys()-keep:
            db.delete_two_view_geometry(i,j)
            db.delete_matches(i,j)
    result={"input":SOURCE,"source_commit":SOURCE_COMMIT,
            "fit":train,"holdout":list(SEALED),"source_sha256":{name:digest(directory/name) for name in all_names},
            "source_intrinsics_sha256":digest(directory/"K.txt"),"supplied_intrinsics_only":True,
            "used_pose_priors":False,"owner_dimensions_used":False,"scale_metric":False,
            "topology_status":"visible_front_only_rear_closure_unsupported",
            "results":{},
            "overlap_edges":[{"views":[nodes[a],nodes[b]],"inliers":int(v),"kept":(a,b) in keep}
                             for (a,b),v in sorted(count.items())]}
    for mode,db in (("exhaustive",train_db),("overlap_guided",compact)):
        scene,models=rebuild(db,out/"fit",out/f"{mode}-model")
        record={"components":models,"verified_edges":len(count) if mode=="exhaustive" else len(keep)}
        result["results"][mode]=record
        if scene is None or scene.num_reg_images()<4:
            continue
        with pc.Database.open(hold_db) as h,pc.Database.open(train_db) as f:
            local,frames=localize(h,f,scene,SEALED,k)
        record["heldout_localization"]=local
        images=[scene.image(i) for i in scene.reg_image_ids()]
        cloud=np.stack([q.xyz for q in scene.points3D.values() if q.track.length()>=3])
        center=np.median(cloud,axis=0)
        ninety=np.quantile(np.linalg.norm(cloud-center,axis=1),.92)
        cloud=cloud[np.linalg.norm(cloud-center,axis=1)<=1.32*ninety]
        views=[{"p":k@im.cam_from_world().matrix(),"eye":im.projection_center(),
                "up":-im.cam_from_world().matrix()[1,:3],"size":(1416,1064)} for im in images]
        up=np.mean([v["up"] for v in views],axis=0)
        up/=np.linalg.norm(up)
        lateral=images[len(images)//2].cam_from_world().matrix()[0,:3]
        shells,_,scale=mass.fit_closed(cloud,up,lateral,np.stack([v["eye"] for v in views]))
        if len(frames)==2:
            fresh,err=mass.triangulate(*frames)
            good=np.linalg.norm(fresh-center,axis=1)<1.25*scale
            fresh,err=fresh[good],err[good]
            record["holdout_fresh_stereo_points"]=len(fresh)
            if len(fresh)>=12:
                record["holdout_fresh_stereo_median_reprojection_px"]=float(np.median(err))
                record["fresh_stereo_shell_distance"]={n:mass.score_surface(h,fresh,scale)
                                                        for n,(_,h) in shells.items()}
        for name,(v,h) in shells.items():
            mass.write_obj(out/f"{mode}-{name}.obj",v,h)
        if mode=="overlap_guided":
            mass.board(out/"external-sceaux-shells.webp","Sceaux",shells,cloud,up,lateral,scale)
            chosen=[views[i] for i in np.linspace(0,len(views)-1,3,dtype=int)]
            facets=mass.observed_surface(cloud,chosen,scale)
            if len(facets):
                mass.surface_assets(out,"sceaux",cloud,facets,chosen[1],scale)
                record["open_mesh_faces"]=len(facets)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    opts=parser.parse_args()
    opts.output.mkdir(parents=True,exist_ok=False)
    cv.setNumThreads(3)
    result=reconstruct(opts.images,opts.output)
    (opts.output/"external-sceaux-results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
