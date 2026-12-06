"""Offline VGGT input-to-geometry experiment.

The checkpoint/source are provided locally. RGB only enters VGGT, not camera
labels, image annotations, dimensions, or the independent SIFT checks.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
from unittest.mock import patch

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps
import torch

WEIGHTS_SHA = "d15bf50a8615c8225ed48b51ea5cac673d82442ec0309036df555a053253afe0"
UPSTREAM_COMMIT = "a288dd0f14786c93483e45524328726ab7b1b4ce"


def pixel_batch(paths, edge):
    frames, valid = [], []
    for path in paths:
        with Image.open(path) as raw:
            image = ImageOps.exif_transpose(raw).convert("RGB")
        image.thumbnail((edge, edge), Image.Resampling.BICUBIC)
        width, height = image.size
        left, top = (edge-width)//2, (edge-height)//2
        frame = np.ones((edge, edge, 3), np.uint8) * 255
        frame[top:top+height, left:left+width] = np.asarray(image)
        frames.append(frame)
        valid.append((left, top, left+width, top+height))
    return np.stack(frames), valid


def sift_features(frames, masks):
    rows = []
    sift = cv.SIFT_create(nfeatures=2000,contrastThreshold=.015)
    for frame,(l,t,r,b) in zip(frames,masks):
        gray = cv.cvtColor(frame,cv.COLOR_RGB2GRAY)
        mask = np.zeros_like(gray)
        mask[t+6:b-6,l+6:r-6] = 255
        keys,desc = sift.detectAndCompute(gray,mask)
        rows.append((np.asarray([p.pt for p in keys],dtype=np.float64).reshape(-1,2),desc))
    return rows


def rebase_features(features,source_bounds,target_bounds):
    """Preserve pixel centres across independent audit and inference grids."""
    rebased = []
    for (points,desc), source, target in zip(features,source_bounds,target_bounds):
        src, dst = np.asarray(source,dtype=float), np.asarray(target,dtype=float)
        scale=(dst[2:]-dst[:2])/(src[2:]-src[:2])
        points = ((points-src[:2]+.5)*scale) + dst[:2] - .5
        rebased.append((points,desc))
    return rebased


def mutual_sift(da,db):
    if da is None or db is None or min(len(da),len(db))<2:
        return []
    matcher = cv.BFMatcher(cv.NORM_L2)
    def ratio(first, second):
        return {m.queryIdx:(m.trainIdx,float(m.distance/(n.distance+1e-10)))
                for group in matcher.knnMatch(first,second,k=2) if len(group)==2
                for m,n in [group] if m.distance < .75*n.distance}
    ab,ba = ratio(da,db),ratio(db,da)
    return [(ia,ib,q) for ia,(ib,q) in ab.items() if ib in ba and ba[ib][0]==ia]


def held_out(depth,k,rt,fit_features,hold_feature,edge):
    """Fit only held-out camera pose; disjoint cells audit frozen shape."""
    coords,desc = hold_feature
    links = {}
    for i,(px,ds) in enumerate(fit_features):
        for j,h,quality in mutual_sift(ds,desc):
            source_pixel = px[j]
            u,v = np.clip(np.round(source_pixel).astype(int),0,edge-1)
            z = depth[i,v,u]
            if z<=1e-6 or (h in links and links[h][0]<=quality):
                continue
            point = (np.linalg.solve(k[i],np.r_[source_pixel,1.])*z-rt[i,:,3]) @ rt[i,:,:3]
            links[h]=(quality,point)
    ids = sorted(links)
    pixels = coords[ids]
    world = np.asarray([links[h][1] for h in ids],dtype=np.float64).reshape(-1,3)
    cells = (pixels//(edge/6)).astype(int)
    sealed = (cells.sum(axis=1)%2)==1
    row = dict(status="insufficient_correspondences",pose_candidates=int((~sealed).sum()),
               check_candidates=int(sealed.sum()))
    if min(sealed.sum(),(~sealed).sum()) < 12:
        return row
    # Public same-camera scene only: independently estimated common intrinsics
    # of the other views, not a held-out camera or a tuned focal length.
    camera = np.median(k,axis=0)
    try:
        good,rvec,tvec,inliers = cv.solvePnPRansac(
            world[~sealed],pixels[~sealed],camera,None,
            iterationsCount=2000,reprojectionError=3.,confidence=.999,flags=cv.SOLVEPNP_EPNP)
    except cv.error:
        row.update(status="degenerate_pose_fit")
        return row
    if not good or inliers is None or len(inliers)<12:
        row.update(status="pose_fit_failed")
        return row
    test=world[sealed]
    proj = cv.projectPoints(test,rvec,tvec,camera,None)[0].reshape(-1,2)
    rotation = cv.Rodrigues(rvec)[0]
    z = ((rotation@test.T)+tvec)[2]
    error=np.where(z>0,np.linalg.norm(proj-pixels[sealed],axis=1),np.inf)
    median=np.median(error)
    row.update(status="checked_unseen_view",pose_inliers=len(inliers),
               check_median_px=float(median) if np.isfinite(median) else None,
               check_within_3px=float(np.mean(error<=3)))
    return row


def projection_checks(depth, k, rt, i, j, x, y, edge):
    """Use frozen 2D correspondences to score a tested camera/shape pair."""
    Rj_i = rt[j,:,:3] @ rt[i,:,:3].T
    Tj_i = rt[j,:,3] - Rj_i @ rt[i,:,3]
    if np.linalg.norm(Tj_i) < 1e-8:
        return {"status":"collapsed_translation"}
    tx,ty,tz = Tj_i
    txmat = np.array([[0,-tz,ty],[tz,0,-tx],[-ty,tx,0]])
    f = np.linalg.inv(k[j]).T @ txmat @ Rj_i @ np.linalg.inv(k[i])
    xh,yh = (np.c_[xy,np.ones(len(xy))].T for xy in (x,y))
    fx,fty = f@xh,f.T@yh
    epi = np.abs(np.sum(yh*fx,axis=0)) / np.sqrt(
        np.maximum(1e-30,np.sum(fx[:2]**2+fty[:2]**2,axis=0)))
    sample = np.clip(np.round(x).astype(int),0,edge-1)
    zi = depth[i,sample[:,1],sample[:,0]]
    target_cam = (Rj_i @ np.linalg.solve(k[i],xh))*zi[None] + Tj_i[:,None]
    target_px = k[j] @ target_cam
    front = (target_cam[2] > 1e-6) & np.all(np.isfinite(target_px),axis=0)
    err = np.full(len(x),np.inf)
    err[front] = np.linalg.norm((target_px[:2,front]/target_px[2,front]).T-y[front],axis=1)
    return dict(status="checked_reference",sampson_median_px=float(np.median(epi)),
               depth_median_px=float(np.median(err)) if np.isfinite(np.median(err)) else None,
               depth_within_3px=float(np.mean(err<=3)),
               depth_front_count=int(front.sum()))


def diagnostics(depth, k, rt, features, edge):
    rows = []
    for i, j in combinations(range(len(features)), 2):
        a, da = features[i]
        b, db = features[j]
        row = dict(first=i+1, second=j+1, status="insufficient_reference")
        rows.append(row)
        if min(len(a), len(b)) < 2:
            continue

        mutual = [(ia,ib) for ia,ib,_ in mutual_sift(da,db)]
        row.update(mutual_matches=len(mutual))
        if len(mutual) < 16:
            continue
        ii,jj = np.array(mutual).T
        x,y = np.asarray(a)[ii],np.asarray(b)[jj]
        try:
            _, inliers = cv.findFundamentalMat(x,y,cv.USAC_MAGSAC,1.25*edge/252,0.999,10000)
        except cv.error:
            row.update(status="degenerate_epipolar_reference")
            continue
        if inliers is None:
            continue
        keep = inliers.ravel().astype(bool)
        x,y = x[keep],y[keep]
        row.update(reference_inliers=len(x))
        # One concentrated repetitive patch is not independent spatial support.
        bins_x = len(set(map(tuple,(x//(edge/4)).astype(int))))
        bins_y = len(set(map(tuple,(y//(edge/4)).astype(int))))
        row.update(occupied_cells=[bins_x,bins_y])
        if len(x) < 16 or min(bins_x,bins_y)<3:
            continue
        row.update(projection_checks(depth,k,rt,i,j,x,y,edge))
    return rows


def compare_frozen_pair(paths,baseline,pair,*,baseline_indices,baseline_edge,pair_edge,audit_edge):
    """Reuse the same verified RGB correspondences for two frozen inferences.

    The arrays are local outputs of --private-arrays, not data to publish.
    Public reports contain summary errors but no individual point positions.
    """
    cv.setNumThreads(1)
    cv.setRNGSeed(7)
    if len(paths)!=2:
        raise ValueError("Provide the same two photos used by both models, in order.")
    indices=list(baseline_indices)
    frames,masks=pixel_batch(paths,audit_edge)
    baseline_masks=baseline["masks"][indices]
    if (list(map(tuple,baseline_masks))!=pixel_batch(paths,baseline_edge)[1]
        or list(map(tuple,pair["masks"]))!=pixel_batch(paths,pair_edge)[1]):
        raise ValueError("Image layouts do not match the two saved models.")
    data=sift_features(frames,masks)
    known=[(i,j) for i,j,_ in mutual_sift(data[0][1],data[1][1])]
    if len(known)<16:
        return {"status":"insufficient_reference","mutual_matches":len(known)}
    a,b=np.asarray(known).T
    old=rebase_features(data,masks,baseline_masks)
    try:
        _,inliers=cv.findFundamentalMat(old[0][0][a],old[1][0][b],cv.USAC_MAGSAC,
                                       1.25*baseline_edge/252,0.999,10000)
    except cv.error:
        inliers=None
    if inliers is None:
        return {"status":"degenerate_epipolar_reference","mutual_matches":len(known)}
    keep=inliers.ravel().astype(bool)
    a,b=a[keep],b[keep]
    occupied=[len(set(map(tuple,(old[v][0][q]//(baseline_edge/4)).astype(int))))
              for v,q in enumerate((a,b))]
    if len(a)<16 or min(occupied)<3:
        return {"status":"insufficient_reference","mutual_matches":len(known),
                "reference_inliers":len(a),"occupied_cells":occupied}
    scores={}
    for z,edge,i,j,tag in [(baseline,baseline_edge,*indices,"baseline"),
                           (pair,pair_edge,0,1,"pair_only")]:
        f=rebase_features(data,masks,z["masks"][[i,j]])
        row=projection_checks(z["depth"],z["k"],z["rt"],i,j,f[0][0][a],f[1][0][b],edge)
        for k in ["sampson_median_px","depth_median_px"]:
            row[k.replace("_px","_pct_raster")]=None if row.get(k) is None else row[k]*100/edge
        scores[tag]=row
    return {"status":"checked_reference","audit_rgb_edge":audit_edge,
            "baseline_model_edge":baseline_edge,"pair_model_edge":pair_edge,
            "mutual_matches":len(known),"fixed_reference_matches":len(a),
            "occupied_cells":occupied,"neither_model_used_audit_features":True,
            "scores":scores}


def draw_candidate(path,depth,conf,k,rt,masks):
    """Review raw depth geometry, without publishing any original RGB pixels."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    palette=["#009999","#e6a754","#b382e8","#4d84de","#dc6892"]
    clouds=[]
    for i,(l,t,r,b) in enumerate(masks):
        v,u=np.mgrid[t+4:b-4:3,l+4:r-4:3]
        z=depth[i,v,u]
        c=conf[i,v,u]
        if not c.size:
            clouds.append(np.empty((0,3)))
            continue
        take=(z>0)&(c>=np.quantile(c,.6))
        pix=np.stack([u[take],v[take],np.ones(take.sum())])
        camera=np.linalg.solve(k[i],pix)*z[take][None]
        clouds.append(((camera-rt[i,:,3,None]).T @ rt[i,:,:3]))
    pooled=np.concatenate(clouds)
    if not len(pooled):
        raise ValueError("No provisional 3D points to render.")
    low,high=np.quantile(pooled,(.02,.98),axis=0)
    center=(low+high)*.5
    radius=max(float((high-low).max())*.5,1e-4)
    fig=Figure(figsize=(15,5.4),facecolor="white")
    FigureCanvasAgg(fig)
    for panel,(elev,azim,title) in enumerate(
        [(4,-94,"Quasi frontal"),(18,-45,"Trois quarts"),(67,-41,"Volume et profondeur")],1
    ):
        ax=fig.add_subplot(1,3,panel,projection="3d")
        for i,points in enumerate(clouds):
            good=np.all(np.abs(points-center)<=radius,axis=1)
            x,y,z=points[good].T
            ax.scatter(x,z,-y,s=2,alpha=.52,c=palette[i%len(palette)],depthshade=False)
        cx,cy,cz=center
        ax.set(xlim=(cx-radius,cx+radius),ylim=(cz-radius,cz+radius),
               zlim=(-cy-radius,-cy+radius),title=title)
        ax.set_box_aspect((1,1,1))
        ax.view_init(elev=elev,azim=azim)
        ax.set_axis_off()
    fig.suptitle("VGGT · géométrie brute provisoire (sans échelle métrique)",fontsize=19)
    fig.text(.5,.028,"Une couleur par vue · points éloignés et faible confiance écartés pour ce visuel uniquement",
             ha="center",fontsize=12)
    fig.subplots_adjust(left=.01,right=.99,top=.89,bottom=.07,wspace=0.01)
    fig.savefig(path,dpi=160)


def deny_network(event, _args):
    if event in {"socket.connect","socket.connect_ex","socket.getaddrinfo",
                 "socket.gethostbyname","socket.sendto"}:
        raise PermissionError("VGGT audit does not make network requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream",type=Path,required=True)
    parser.add_argument("--weights",type=Path,required=True,help="Local official research checkpoint")
    parser.add_argument("--edge",type=int,default=252)
    parser.add_argument("--audit-edge",type=int,
                        help="Separately sample audit RGB at higher resolution; never an input to VGGT")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--held-out",type=Path,action="append",default=[],
                        help="Entire unseen photograph, from the same camera as model inputs")
    parser.add_argument("--visualize",type=Path,help="Local neutral-color geometry contact sheet")
    parser.add_argument("--private-arrays",type=Path,help="Optional geometry, for local use only")
    parser.add_argument("images",type=Path,nargs="+")
    args = parser.parse_args()
    if args.edge < 112 or args.edge % 14 or not 2 <= len(args.images) <= 11:
        parser.error("Use an edge of at least 112, divisible by 14, and 2–11 images.")
    audit_edge = args.audit_edge or args.edge
    if not args.edge <= audit_edge <= 1800:
        parser.error("Audit edge must be between inference edge and 1800.")
    paths = args.images + args.held_out
    if len({p.resolve() for p in paths}) != len(paths):
        parser.error("The fitting and unseen image files must all be distinct.")
    print("Verifying local research checkpoint",flush=True)
    with args.weights.open("rb") as f:
        checkpoint_sha = sha256()
        while data := f.read(8*1024*1024):
            checkpoint_sha.update(data)
    if checkpoint_sha.hexdigest() != WEIGHTS_SHA:
        raise ValueError("Not the pinned official research checkpoint")
    rev = subprocess.check_output(["git","-C",str(args.upstream),"rev-parse","HEAD"],text=True).strip()
    if rev != UPSTREAM_COMMIT or subprocess.check_output(
        ["git","-C",str(args.upstream),"status","--porcelain","--untracked-files=no"]
    ):
        raise ValueError("Upstream must be the clean pinned checkout")
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    sys.addaudithook(deny_network)
    sys.path.insert(0,str(args.upstream.resolve()))
    from vggt.models.vggt import VGGT
    from vggt.utils.pose_enc import pose_encoding_to_extri_intri

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    cv.setNumThreads(1)
    cv.setRNGSeed(7)
    frames, masks = pixel_batch(args.images,args.edge)
    images = torch.from_numpy(np.ascontiguousarray(frames.transpose(0,3,1,2))).float()/255
    print("Loading pinned weights",flush=True)
    state = torch.load(args.weights,map_location="cpu",weights_only=True,mmap=True)
    # Only use the two required heads. This does not change the trunk or
    # camera/depth predictions, and avoids unused point/track weights.
    state = {k:v for k,v in state.items() if not k.startswith(("point_head.","track_head."))}
    # Construct with meta parameters to avoid a second copy of the ~5 GB model.
    # DINO evaluates its scalar drop-path schedule during construction.
    linspace = torch.linspace
    with patch.object(torch,"linspace",lambda *a, **kw: linspace(*a, **{"device":"cpu", **kw})), torch.device("meta"):
        model = VGGT(enable_point=False,enable_track=False).eval()
    model.load_state_dict(state,strict=True,assign=True)
    del state
    # The published normalization buffers are intentionally nonpersistent.
    for name,value in (("_resnet_mean",(.485,.456,.406)),("_resnet_std",(.229,.224,.225))):
        setattr(model.aggregator,name,torch.tensor(value).view(1,1,3,1,1))
    start = time.perf_counter()
    print(f"Inference: {len(images)} RGB inputs at {args.edge}px, CPU",flush=True)
    with torch.inference_mode():
        pred = model(images)
        extrinsic,intrinsic = pose_encoding_to_extri_intri(pred["pose_enc"],images.shape[-2:])
    elapsed = time.perf_counter()-start
    depth,conf,k,rt = [t[0].numpy() for t in (pred["depth"][...,0],pred["depth_conf"],intrinsic,extrinsic)]
    if not all(np.isfinite(arr).all() for arr in (depth,conf,k,rt)):
        raise ValueError("Nonfinite VGGT result")

    def audit_features(paths, low_frames, low_masks):
        if audit_edge==args.edge:
            return sift_features(low_frames,low_masks)
        frames_hi, masks_hi = pixel_batch(paths,audit_edge)
        return rebase_features(sift_features(frames_hi,masks_hi),masks_hi,low_masks)

    feature_rows = audit_features(args.images,frames,masks)
    rows = diagnostics(depth,k,rt,feature_rows,args.edge)
    hold_rows = []
    if args.held_out:
        hold_frames,hold_masks = pixel_batch(args.held_out,args.edge)
        fingerprints = {sha256(frame).digest() for frame in frames}
        if any(sha256(frame).digest() in fingerprints for frame in hold_frames):
            raise ValueError("An unseen image duplicates a fitting image after preprocessing.")
        features_hold=audit_features(args.held_out,hold_frames,hold_masks)
        for h,feature in enumerate(features_hold,1):
            hold_rows.append(dict(view=h,**held_out(depth,k,rt,feature_rows,feature,args.edge)))
    # Independent checks use original RGB but model has seen all these views;
    # neither high predicted confidence nor self-projected depth is a holdout.
    valid = np.concatenate([depth[i,t:b,l:r].ravel() for i,(l,t,r,b) in enumerate(masks)])
    report = dict(backend="VGGT-1B research",upstream=rev,checkpoint_sha256=WEIGHTS_SHA,
                  input_view_count=len(frames),input_edge=args.edge,audit_edge=audit_edge,threads=2,
                  fit_uses_owner_dimensions=False,fit_uses_manual_annotations=False,
                  inference_seconds=round(elapsed,2),
                  peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1),
                  non_padding_pixels=len(valid),
                  positive_depth_fraction=float(np.mean(valid>0)),
                  independent_rgb_pair_checks=rows, unseen_view_checks=hold_rows,
                  geometry_status="relative_experimental_not_metric")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    if args.private_arrays:
        np.savez_compressed(args.private_arrays,depth=depth,confidence=conf,k=k,rt=rt,masks=masks)
    if args.visualize:
        draw_candidate(args.visualize,depth,conf,k,rt,masks)
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
