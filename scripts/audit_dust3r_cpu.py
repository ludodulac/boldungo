"""Replay a private/local DUSt3R-vs-SIFT experiment. Only aggregate JSON is written.

Place the official DUSt3R 224 linear checkpoint and upstream checkout on disk
before execution. No downloader, photo URL, model service, or owner dimensions.
"""
from __future__ import annotations

import argparse
from argparse import Namespace
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import sys
import time

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps
from scipy.spatial import cKDTree


def read_frame(path, size=224, patch=16):
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("RGB")
        w, h = im.size
        target = tuple(max(patch, patch * round(v * size / max(w, h) / patch)) for v in (w, h))
        # Deliberately keep the complete image (no center crop). At most 8px
        # axis rounding per image; errors below are in this processed frame.
        return np.asarray(im.resize(target, Image.Resampling.LANCZOS)).copy()


def load_weights(path, source, digest):
    import torch

    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Unexpected checkpoint hash")
    sys.path.insert(0, str(source.resolve()))
    from dust3r.model import AsymmetricCroCo3DStereo
    # Fixed public architecture, no eval(checkpoint['args'].model).
    model = AsymmetricCroCo3DStereo(
        pos_embed="RoPE100", img_size=(224, 224), head_type="linear", output_mode="pts3d",
        depth_mode=("exp", -float("inf"), float("inf")),
        conf_mode=("exp", 1, float("inf")), enc_embed_dim=1024, enc_depth=24,
        enc_num_heads=16, dec_embed_dim=768, dec_depth=12, dec_num_heads=12,
        landscape_only=False, patch_embed_cls="PatchEmbedDust3R",
    )
    with torch.serialization.safe_globals([Namespace]):
        ckpt = torch.load(path, weights_only=True, map_location="cpu", mmap=True)
    model.load_state_dict(ckpt["model"], strict=True, assign=True)
    return model.eval()


def model_matches(model, image_a, image_b):
    import torch

    def frame(im, instance):
        return {"img": torch.from_numpy(im).permute(2, 0, 1)[None].float() / 127.5 - 1,
                "true_shape": torch.tensor([im.shape[:2]]), "instance":[instance]}
    with torch.inference_mode():
        pa, pb = model(frame(image_a,"a"), frame(image_b,"b"))

    def extract(p, name):
        xyz = p[name][0].numpy().reshape(-1, 3)
        conf = p["conf"][0].numpy().ravel()
        keep = np.isfinite(xyz).all(axis=1) & np.isfinite(conf) & (conf >= 1.5) & (xyz[:, 2] > 0)
        return xyz[keep], np.flatnonzero(keep), float(np.median(conf[np.isfinite(conf)]))
    a, ia, ca = extract(pa, "pts3d")
    b, ib, cb = extract(pb, "pts3d_in_other_view")
    if min(len(a), len(b)) == 0:
        return np.empty((0, 2)), np.empty((0, 2)), [ca, cb]
    _, ab = cKDTree(b).query(a)
    _, ba = cKDTree(a).query(b)
    good = ba[ab] == np.arange(len(a))
    ia, ib = ia[good], ib[ab[good]]
    return (np.c_[ia % image_a.shape[1], ia // image_a.shape[1]].astype(float),
            np.c_[ib % image_b.shape[1], ib // image_b.shape[1]].astype(float), [ca, cb])


def mutual_directions(x, y, rev_x, rev_y, threshold=2.0):
    """Both independently ordered model forwards must support a pair."""
    if not len(rev_x) or not len(x):
        return x[:0], y[:0]
    distance, ix = cKDTree(np.c_[rev_x, rev_y]).query(np.c_[x,y])
    return x[distance<=threshold], y[distance<=threshold]


def sift_matches(a, b):
    sift = cv.SIFT_create()
    x, xd = sift.detectAndCompute(a, None)
    y, yd = sift.detectAndCompute(b, None)
    if xd is None or yd is None or min(len(xd), len(yd))<2:
        return np.empty((0,2)), np.empty((0,2))
    match = cv.BFMatcher()
    def side(p,q):
        return {m.queryIdx:m.trainIdx for m,n in match.knnMatch(p,q,k=2) if m.distance<.8*n.distance}
    xy, yx = side(xd,yd), side(yd,xd)
    pairs = [(x[i].pt,y[j].pt) for i,j in xy.items() if yx.get(j)==i]
    return np.array([a for a,_ in pairs]).reshape(-1,2), np.array([b for _,b in pairs]).reshape(-1,2)


def cells(xy, shape):
    return np.clip(np.floor(xy / [shape[1],shape[0]] * 6),0,5).astype(int)


def sampson(x, y, f):
    x = np.c_[x,np.ones(len(x))]
    y = np.c_[y,np.ones(len(y))]
    yf, xf = y @ f, x @ f.T
    normal = np.sum(yf[:,:2]**2+xf[:,:2]**2,axis=1)
    return np.sqrt(np.divide(np.sum(y*xf,axis=1)**2, normal,
                             out=np.full(len(x),np.inf),where=normal>1e-14))


def challenge(x, y, shape_x, shape_y, threshold=1.5, independent=None):
    """Disjoint source cells, plus capped fit density, challenge an F against H."""
    info = {"proposed":len(x),"status":"insufficient_spatial_support"}
    if not len(x):
        return info, (x, y)
    c = cells(x,shape_x)
    fit = c.sum(axis=1)%2==0
    held = ~fit
    if fit.sum()<16 or held.sum()<10 or len(np.unique(c[fit],axis=0))<4:
        return info, (x[:0],y[:0])
    # Cap near-identical samples per source cell; score all held cells.
    idx = np.concatenate([g[np.linspace(0,len(g)-1,min(len(g),128)).astype(int)]
                          for cell in np.unique(c[fit],axis=0)
                          if len(g:=np.flatnonzero(fit & (c==cell).all(axis=1)))])
    cv.setRNGSeed(7)
    try:
        f,_ = cv.findFundamentalMat(x[idx],y[idx],cv.USAC_MAGSAC,threshold,.999,10000)
    except cv.error:
        f = None
        info["fundamental_fit_error"] = "degenerate_opencv_fit"
    try:
        h,_ = cv.findHomography(x[idx],y[idx],cv.USAC_MAGSAC,threshold,maxIters=10000)
    except cv.error:
        h = None
        info["homography_fit_error"] = "degenerate_opencv_fit"
    info.update(fit_selected=len(idx), reserve=int(sum(held)))
    if f is None or f.shape!=(3,3):
        return info, (x[:0],y[:0])
    if independent is not None:
        ix, iy = independent
        ie = sampson(ix,iy,f)
        ir = cells(ix,shape_x).sum(axis=1)%2==1
        supported = ir & (ie<=threshold)
        info["separate_sift_native_raster_check"] = {
            "reserve":int(ir.sum()), "supported":int(supported.sum()),
            "support_cells":len(np.unique(cells(ix[supported],shape_x),axis=0)),
            "median_px":round(float(np.median(ie[ir])),3) if ir.any() and np.isfinite(ie[ir]).all() else None,
        }
    e = sampson(x,y,f)
    info["reserve_F_inliers"] = int(np.sum((e<=threshold)&held))
    finite = e[held & np.isfinite(e)]
    info["reserve_F_median_px"] = round(float(np.median(finite)),3) if len(finite) else None
    if h is not None:
        hp = cv.perspectiveTransform(x[None],h)[0]
        eh = np.linalg.norm(hp-y,axis=1)
        info["reserve_H_inliers"] = int(np.sum((eh<=threshold)&held))
        separated = ((e<=threshold)&(eh>3.0)&held)
        info["reserve_F_only_over_3px"] = int(sum(separated))
        info["reserve_F_only_cells"] = len(np.unique(c[separated],axis=0))
    good = e<=threshold
    reserve = good&held
    coverage = [len(np.unique(c[reserve],axis=0)),len(np.unique(cells(y[reserve],shape_y),axis=0))]
    info["reserve_cells"] = coverage
    if reserve.sum()>=12 and min(coverage)>=3 and reserve.sum()/held.sum()>=.35:
        info["status"] = "epipolar_candidate"
        if info.get("reserve_F_only_over_3px",0)>=12 and info.get("reserve_F_only_cells",0)>=3:
            info["status"] = "nonplanar_candidate"
        return info,(x[good],y[good])
    return info,(x[:0],y[:0])


def closed_tracks(edges, n, tolerance=2):
    """Check all three predicted associations; no transitive fake closure."""
    rows = []
    for a,b,c in combinations(range(n),3):
        x1,y1 = edges[a,b]
        x2,z2 = edges[a,c]
        y3,z3 = edges[b,c]
        if not min(len(x1),len(x2),len(y3)):
            continue
        d, j = cKDTree(x2).query(x1)
        e, k = cKDTree(y3).query(y1)
        good = (d<=tolerance)&(e<=tolerance)&(np.linalg.norm(z2[j]-z3[k],axis=1)<=tolerance)
        # One vote per 8x8 source patch, rather than per dense prediction.
        patches = len(np.unique(np.floor(x1[good]/8),axis=0))
        rows.append({"views":[a+1,b+1,c+1],"closed_8px_patches":patches})
    return rows


def deny_python_network(event, _):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname"}:
        raise PermissionError("DUSt3R inference is local only")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--upstream",type=Path,required=True)
    p.add_argument("--checkpoint",type=Path,required=True)
    p.add_argument("--sha256",required=True)
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--edge",type=int,choices=(224,336),default=224)
    p.add_argument("--check-native-sift",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("photos",type=Path,nargs="+")
    args = p.parse_args()
    if not 3<=len(args.photos)<=8 or not 1<=args.threads<=4:
        p.error("Expected 3-8 ordered photos and 1-4 CPU threads")
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    sys.addaudithook(deny_python_network)
    import torch
    torch.set_num_interop_threads(1)
    torch.set_num_threads(args.threads)
    cv.setNumThreads(args.threads)
    images = [read_frame(p,args.edge) for p in args.photos]
    tolerance_scale = args.edge/224
    native = ([read_frame(p,1536,patch=1) for p in args.photos] if args.check_native_sift else None)
    model = load_weights(args.checkpoint, args.upstream, args.sha256)
    trials = {key: {} for key in ("dust3r","sift_same_resolution")}
    rows = []
    for i,j in combinations(range(len(images)),2):
        a,b = images[i],images[j]
        start = time.perf_counter()
        x,y,conf = model_matches(model,a,b)
        ry,rx,rconf = model_matches(model,b,a)
        p_x,p_y = mutual_directions(x,y,rx,ry,2*tolerance_scale)
        print(f"views {i+1}/{j+1}: {len(x)} forward, {len(p_x)} bidirectional",flush=True)
        s_x,s_y = sift_matches(a,b)
        external = None
        if native is not None:
            xa,yb = sift_matches(native[i],native[j])
            def to_processed(coords, orig, reduced):
                return (coords+.5)*np.array(reduced.shape[1::-1])/np.array(orig.shape[1::-1])-.5
            external = to_processed(xa,native[i],a),to_processed(yb,native[j],b)
        row = {"views":[i+1,j+1],"dust_forwards_seconds":round(time.perf_counter()-start,2),
               "dust_direction_counts":[len(x),len(rx)],"network_confidence_medians":[conf,rconf]}
        for k,m1,m2 in (("dust3r",p_x,p_y),("sift_same_resolution",s_x,s_y)):
            row[k],trials[k][i,j] = challenge(m1,m2,a.shape,b.shape,1.5*tolerance_scale,
                                               independent=external if k=="dust3r" else None)
        rows.append(row)
    result = {"runtime":{"torch":torch.__version__,"device":"CPU","threads":args.threads},
              "checkpoint_sha256":args.sha256,"dimensions_wh":[list(im.shape[1::-1]) for im in images],
              "owner_dimensions_used":0,"human_annotations_used":0,"pairs":rows,
              "closed_tracks":{k:closed_tracks(v,len(images),2*tolerance_scale) for k,v in trials.items()},
              "scope":"Image-space hypothesis checks only; no metric scale, subject segmentation, or independent truth labels."}
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
