"""Audit sparse camera recovery from photographs only, locally, with CPU PyCOLMAP.

Requires pycolmap 4.2 and opencv-python-headless. Inputs are decoded and
re-encoded anonymously in a temporary directory. Only aggregate report data
leaves it: no image pixels, feature coordinates, camera poses, or 3D points.
"""
from __future__ import annotations

import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import numpy as np


SOURCE = "https://github.com/colmap/colmap/blob/main/python/README.md"
# Reviewed search regions in thumbnail pixels. These are selection masks,
# not homologous points, dimensions, or assumed multi-view calibration.
HOUSE_REGIONS = (
    ((342,760), ((5,252),(157,215),(317,234),(342,266),(342,521),(5,524))),
    ((342,760), ((27,0),(93,0),(314,208),(318,511),(24,630))),
    ((700,315), ((64,142),(226,131),(242,33),(488,22),(479,244),(411,285),
                 (261,292),(138,251),(76,294))),
    ((342,760), ((0,51),(58,35),(278,228),(270,326),(342,365),(342,519),
                 (270,533),(227,593),(75,652),(0,665))),
    ((342,760), ((37,95),(77,73),(104,146),(156,151),(292,273),(286,327),
                 (342,369),(342,573),(264,573),(166,631),(19,576),(32,437),(79,431))),
)


def connected_components(indices, edges):
    """Include isolated photos; an edge is not itself a calibrated model."""
    graph = {i: set() for i in indices}
    for a,b in edges:
        if a == b or a not in graph or b not in graph:
            raise ValueError("Invalid edge")
        graph[a].add(b)
        graph[b].add(a)
    out = []
    remaining = set(graph)
    while remaining:
        cluster = set()
        queue = [min(remaining)]
        while queue:
            i = queue.pop()
            if i not in cluster:
                cluster.add(i)
                queue.extend(graph[i] - cluster)
        out.append(sorted(cluster))
        remaining -= cluster
    return sorted(out, key=lambda x: (-len(x), x))


def _stats(values):
    return {"count":len(values),"median":float(median(values)),
            "p90":float(np.quantile(values,.9))} if values else {
                "count":0,"median":None,"p90":None}


def _coverage(cv2, xy, w, h):
    return round(cv2.contourArea(cv2.convexHull(xy.astype(np.float32))) / (w*h), 5) if len(xy) >= 3 else 0.


def _model_summary(colmap, rec, index):
    rec.update_point_3d_errors()
    cameras={i:rec.images[i].projection_center().reshape(3) for i in rec.reg_image_ids()}
    max_angles, errors = [], []
    three_view = 0
    for p in rec.points3D.values():
        members={e.image_id for e in p.track.elements} & cameras.keys()
        if len(members) >= 3:
            three_view += 1
        if p.has_error() and np.isfinite(p.error):
            errors.append(float(p.error))
        if len(members) >= 2:
            candidates=[colmap.calculate_triangulation_angle(cameras[a],cameras[b],p.xyz)
                        for a,b in combinations(sorted(members),2)]
            candidates=[float(np.degrees(v)) for v in candidates if np.isfinite(v)]
            if candidates:
                max_angles.append(max(candidates))
    return {"photos":sorted(index[rec.images[i].name] for i in cameras),
            "points_3d":rec.num_points3D(),"points_with_3_views":three_view,
            "track_mean_reprojection_px":_stats(errors),
            "track_max_parallax_deg":_stats(max_angles),
            "evaluation":"fit residual only, no independent camera/location/scale certification"}


def _holdout_p3(colmap, db_path, work, image_dir, index, put_options):
    # The reference model is refit on P4/P5 only. P3 descriptors and pair
    # geometries can propose ties, but P3 cannot change the reference cloud.
    opts=put_options(True)
    opts.image_names=["04.png","05.png"]
    directory=work/"holdout-reference-p45"
    directory.mkdir()
    recon=colmap.incremental_mapping(db_path,image_dir,directory,options=opts)
    result={"fit_images":[4,5],"heldout_pose_image":3,"shared_reference_scale":"arbitrary",
            "metric_scale_checked":False,"heldout_pose_not_used_for_scene_attachment":True}
    rec=next((r for r in recon.values()
              if sorted(index[r.images[i].name] for i in r.reg_image_ids())==[4,5]),None)
    if rec is None:
        return {**result,"status":"no_fit_pair"}
    result["reference_point_count"]=rec.num_points3D()
    db=colmap.Database.open(db_path)
    third=db.read_image_with_name("03.png")
    keypoints=db.read_keypoints(third.image_id)
    camera=db.read_camera(third.camera_id)
    anchors={}
    for i in sorted(rec.reg_image_ids()):
        if not db.exists_two_view_geometry(third.image_id,i):
            continue
        p=rec.images[i].points2D
        g=db.read_two_view_geometry(third.image_id,i)
        for a,b in g.inlier_matches:
            if p[int(b)].has_point3D():
                anchors.setdefault(int(a),set()).add(p[int(b)].point3D_id)
    db.close()
    chosen=[]
    used=set()
    for k,ids in sorted(anchors.items()):
        if len(ids)==1:
            point_id=next(iter(ids))
            if point_id not in used:
                chosen.append((k,point_id))
                used.add(point_id)
    result["unique_unambiguous_2d3d_ties"]=len(chosen)
    if len(chosen)<16:
        return {**result,"status":"insufficient_ties_for_disjoint_pose_check"}
    xy=np.float64([keypoints[k,:2] for k,_ in chosen])
    xyz=np.float64([rec.points3D[j].xyz for _,j in chosen])
    test=np.arange(len(chosen))%4==0
    result.update(pose_fit_candidate_ties=int((~test).sum()),reserve_check_ties=int(test.sum()),
                  pose_trials=[])
    est=colmap.AbsolutePoseEstimationOptions()
    est.ransac.max_error=3
    est.ransac.random_seed=7
    from copy import deepcopy
    for factor in (.7,1.,1.3):
        model=deepcopy(camera)
        model.focal_length *= factor
        solved=colmap.estimate_and_refine_absolute_pose(xy[~test],xyz[~test],model,est)
        row={"initial_focal_factor":factor,"pose_fit_inliers":0,"reserve_finite_reprojection_px":_stats([])}
        if solved:
            cam=solved["cam_from_world"] * xyz[test]
            pix=model.img_from_cam(cam)
            error=np.linalg.norm(pix-xy[test],axis=1)
            finite=np.isfinite(error)&(cam[:,2]>0)
            row.update(pose_fit_inliers=int(solved["num_inliers"]),
                       reserve_finite_reprojection_px=_stats(error[finite].tolist()),
                       reserve_positive_depth_count=int(finite.sum()))
        result["pose_trials"].append(row)
    result["status"]="sensitivity_only_not_certified"
    return result


def _trial(colmap, cv2, image_dir, index, dimensions, work, mask_path, *, label, guided, exploratory):
    work.mkdir()
    db_path = work / "features.db"
    extract = colmap.FeatureExtractionOptions(max_image_size=1536,num_threads=2)
    if guided:
        extract.sift.estimate_affine_shape=True
        extract.sift.domain_size_pooling=True
    reader = colmap.ImageReaderOptions(camera_model="SIMPLE_RADIAL")
    if mask_path is not None:
        reader.mask_path = mask_path
    colmap.extract_features(db_path,image_dir,camera_mode=colmap.CameraMode.PER_IMAGE,
                            reader_options=reader,extraction_options=extract,device=colmap.Device.cpu)
    matcher=colmap.FeatureMatchingOptions(num_threads=2,guided_matching=guided)
    if exploratory:
        matcher.sift.max_ratio=.85
    verification=colmap.TwoViewGeometryOptions()
    verification.ransac.random_seed=7
    verification.compute_relative_pose=True
    if exploratory:
        verification.min_num_inliers=12
        verification.ransac.max_error=2.5
    colmap.match_exhaustive(db_path,matching_options=matcher,
                           verification_options=verification,device=colmap.Device.cpu)
    db=colmap.Database.open(db_path)
    images=sorted(db.read_all_images(),key=lambda i:index[i.name])
    keypoints={i.image_id:db.read_keypoints(i.image_id) for i in images}
    pairs=[]
    for a,b in combinations(images,2):
        ai,bi=a.image_id,b.image_id
        a_num,b_num=index[a.name],index[b.name]
        nraw=len(db.read_matches(ai,bi)) if db.exists_matches(ai,bi) else 0
        if db.exists_two_view_geometry(ai,bi):
            result=db.read_two_view_geometry(ai,bi)
            inliers=result.inlier_matches
            model=colmap.TwoViewGeometryConfiguration(result.config).name
        else:
            inliers=np.empty((0,2),dtype=np.int32)
            model="NOT_ESTIMATED"
        sides=[_coverage(cv2,keypoints[i][inliers[:,col],:2],*dimensions[name])
               for i,col,name in ((ai,0,a.name),(bi,1,b.name))]
        pairs.append({"photos":[a_num,b_num],"descriptor_matches":nraw,
                      "verified_inliers":len(inliers),"configuration":model,
                      "min_inlier_hull_fraction":min(sides)})
    db.close()

    def mapper_options(relaxed):
        opts=colmap.IncrementalPipelineOptions()
        opts.num_threads=2
        opts.random_seed=7
        opts.use_prior_position=False
        opts.extract_colors=False
        opts.min_model_size=3
        if relaxed:
            opts.min_model_size=2
            opts.min_num_matches=12
            opts.mapper.init_min_num_inliers=16
            opts.mapper.init_min_tri_angle=4.
            opts.mapper.abs_pose_min_num_inliers=12
            opts.triangulation.ignore_two_view_tracks=False
        return opts

    def map_variant(relaxed):
        opts=mapper_options(relaxed)
        output=work/("mapper-exploratory" if relaxed else "mapper-default")
        output.mkdir()
        recon=colmap.incremental_mapping(db_path,image_dir,output,options=opts)
        return sorted((_model_summary(colmap,r,index) for r in recon.values()),
                      key=lambda x:(-len(x["photos"]),x["photos"],-x["points_3d"]))

    # Report the graph using a separate fixed threshold for comparability.
    # An epipolar topology remains exploratory, especially if planar or local.
    pair_edges=[p["photos"] for p in pairs if p["verified_inliers"]>=15]
    return {"name":label,"guidance":"reviewed photographic target regions" if mask_path else "all pixels",
            "features_per_photo":[len(keypoints[i.image_id]) for i in images],
            "pairs":pairs,"verified_graph_components_min15":connected_components(index.values(),pair_edges),
            "conservative_fit":map_variant(False),"exploratory_fit":map_variant(True),
            **({"heldout_transfer":_holdout_p3(colmap,db_path,work,image_dir,index,mapper_options)}
               if mask_path else {})}


def run(paths, *, house_regions=False):
    """Compute each trial from the given originals, with no external requests."""
    paths=tuple(Path(p) for p in paths)
    if not 3 <= len(paths) <= 8 or len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("Need 3–8 distinct photographs")
    if house_regions and len(paths)!=5:
        raise ValueError("The reviewed house masks require five photos in reviewed order.")
    hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    if len(set(hashes)) != len(paths):
        raise ValueError("Duplicate photo bytes")
    import cv2
    import pycolmap as colmap

    cv2.setNumThreads(2)
    with TemporaryDirectory(prefix="boldungo-sfm-") as tmp:
        temp=Path(tmp)
        image_dir=temp/"images"
        image_dir.mkdir()
        masks=temp/"masks"
        masks.mkdir()
        index,dimensions={},{}
        for n,path in enumerate(paths,1):
            # Leave orientation as stored by the decoder, but do not pass
            # metadata onward. Inputs have no GEO/prior in PyCOLMAP.
            pixels=cv2.imread(str(path),cv2.IMREAD_COLOR)
            if pixels is None or min(pixels.shape[:2]) < 64:
                raise ValueError(f"Undecodable or undersized photograph {n}")
            h,w=pixels.shape[:2]
            name=f"{n:02}.png"
            index[name]=n
            dimensions[name]=(w,h)
            if not cv2.imwrite(str(image_dir/name),pixels):
                raise OSError("Temporary image write failed.")
            if house_regions:
                (rw,rh),polygon=HOUSE_REGIONS[n-1]
                if abs(w/rw-h/rh)>.025*max(w/rw,h/rh):
                    raise ValueError("Review masks do not match input framing.")
                mask=np.zeros((h,w),np.uint8)
                contour=np.rint(np.array(polygon)*[w/rw,h/rh]).astype(np.int32)
                cv2.fillPoly(mask,[contour],255)
                if not cv2.imwrite(str(masks/(name+".png")),mask):
                    raise OSError("Temporary mask write failed.")
        trials=[_trial(colmap,cv2,image_dir,index,dimensions,temp/"full",None,
                       label="whole_frame_standard_sift",guided=False,exploratory=False)]
        trials.append(_trial(colmap,cv2,image_dir,index,dimensions,temp/"conditioned",
                            masks if house_regions else None,label="guided_affine_dsp_sift",
                            guided=True,exploratory=True))
    all_models=[m for t in trials for k in ("conservative_fit","exploratory_fit") for m in t[k]]
    maximum=max((len(m["photos"]) for m in all_models),default=0)
    return {"method":"cpu_pycolmap_incremental_structure_from_motion",
            "source":SOURCE,"pycolmap_version":colmap.__version__,"opencv_version":cv2.__version__,
            "photos":len(paths),"original_file_sha256":hashes,"trials":trials,
            "owner_measurements_used":0,"image_metadata_used":False,"max_registered_views_together":maximum,
            "shared_camera_fit_status":"fit_only_unvalidated" if maximum==len(paths) else "not_recovered",
            "independent_holdout":("P3 against a separately frozen P4/P5 fit; see heldout_transfer"
                                   if house_regions else "not_run; fitted reprojection is not an independent test"),
            "scene_attachment":"not_authorized_by_sparse_fit; no shared metric pose or architectural identity proved",
            "scope":"whole frame and structure-biased feature trials; the second changes both search region and feature method"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos",type=Path,nargs="+")
    parser.add_argument("--house-regions",action="store_true")
    parser.add_argument("--output",type=Path)
    opt=parser.parse_args()
    report=json.dumps(run(opt.photos,house_regions=opt.house_regions),indent=2,allow_nan=False)+"\n"
    if opt.output:
        opt.output.write_text(report)
    else:
        print(report,end="")


if __name__=="__main__":
    main()
