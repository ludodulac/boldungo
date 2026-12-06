"""Public terrain transfer from stereo points (offline SegFormer ground masks).

Shape fit and independent scoring use disjoint images. Sceaux holdout camera
poses are localized to the fit frame; Herz-Jesu-P8 uses published matrices.
Neither camera up nor a ground mask gives a metric gravity datum.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

import cv2 as cv
import numpy as np

from brickhouse.spatial_terrain import GroundSample, investigate_terrain
from brickhouse.vision.hybrid_subject import load_local_ade20k
from scripts import benchmark_external_massings as mass
from scripts import benchmark_hybrid_external as hybrid


def deny_network(event, _):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.connect_ex",
                 "socket.gethostbyname", "socket.sendto"}:
        raise PermissionError("This audit cannot transmit any input.")


def segment(directory, names, predict):
    masks = {}
    for name in names:
        bgr = cv.imread(str(directory/name), cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
        # Exclude stairs, vertical foundation, and indoor floor.
        rgb = cv.cvtColor(bgr, cv.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        ratio = min(1., 1024/max(h,w))
        rgb = cv.resize(rgb, (round(w*ratio), round(h*ratio)), interpolation=cv.INTER_AREA)
        labels = predict(rgb)
        mask = np.isin(labels, [6, 9, 11, 13, 46, 52, 91, 94])
        # Prevent projector/crop rounding at semantic boundaries from deciding.
        masks[name] = cv.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    return masks


def offer(points, frames, masks):
    support = np.zeros(len(points), int)
    front = np.zeros(len(points), int)
    for f in frames:
        mask = masks[f["file"]]
        h, w = mask.shape
        xy, z = mass.project(f["p"], points)
        xy = xy * np.array([w, h]) / f["size"]
        valid = (z > 0)&(xy[:,0] >= 0)&(xy[:,0] < w)&(xy[:,1] >= 0)&(xy[:,1] < h)
        uv = xy[valid].astype(int)
        front += valid
        support[valid] += mask[uv[:,1], uv[:,0]]
    return (support >= 2)&(support >= np.ceil(.6*front))


def collect_sceaux(path, temp):
    groups, fit_frames, hold, errors, source = hybrid.sceaux(path, temp)
    fit_names = sorted(set(n for group in source["groups"] for n in group))
    for f, name in zip(fit_frames, fit_names, strict=True):
        f["file"] = name
    # The helper returns held points but not projection matrices. Obtain
    # precisely the same independent pose solutions from its saved databases.
    import pycolmap as pc
    from scripts import benchmark_independent_transfer as transfer
    k = np.diag((.5,.5,1.))@np.loadtxt(path/"K.txt")
    model_dirs = sorted((temp/"reconstruction").iterdir())
    recs = [pc.Reconstruction(str(p)) for p in model_dirs
            if p.is_dir() and (p/"images.bin").exists()]
    if not recs:
        raise ValueError("Sceaux helper did not persist its calibrated model")
    rec = max(recs, key=lambda r:r.num_reg_images())
    with pc.Database.open(temp/"hold.db") as h, pc.Database.open(temp/"fit.db") as f:
        _, held_frames = transfer.localize(h, f, rec, source["sealed"], k)
    for f in held_frames:
        f.update(file=f["name"], size=(1416,1064))
    return groups, fit_frames, hold, errors, source, held_frames


def collect_herz(path):
    groups, fit_frames, hold, errors, source = hybrid.herzjesu(path)
    # A second local SIFT pass yields the sealed camera projections and names.
    held = [f for f in mass.load_views(path) if f["file"] in source["sealed"]]
    return groups, fit_frames, hold, errors, source, held


def benchmark(directory, predict, groups, fit_frames, hold, errors, source, held_frames):
    fit_names = [f["file"] for f in fit_frames]
    held_names = [f["file"] for f in held_frames]
    if set(fit_names)&set(held_names) or len(held_names) != 2:
        raise ValueError("Benchmark requires disjoint source photos")
    masks = segment(directory, fit_names+held_names, predict)
    cloud = np.concatenate(groups)
    center = np.median(cloud, axis=0)
    # Relative normalized coordinates are chosen using all fit geometry only.
    scale = float(np.linalg.norm(np.ptp(np.quantile(cloud, [.025,.975], axis=0), axis=0)))
    up = hybrid.unit(np.mean([f["up"] for f in fit_frames], axis=0))
    right = fit_frames[len(fit_frames)//2]["right"]
    fit_mask = offer(cloud, fit_frames, masks)
    hold_mask = offer(hold, held_frames, masks)
    # Crop gross outliers in a fit-only frame, not with a fitted grade.
    fit_mask &= np.linalg.norm(cloud-center, axis=1) < 1.25*scale
    hold_mask &= np.linalg.norm(hold-center, axis=1) < 1.25*scale
    fit_points = hybrid.unique_points((cloud[fit_mask]-center)/scale, .004)
    held_points = hybrid.unique_points((hold[hold_mask]-center)/scale, .004)
    r = investigate_terrain(
        [GroundSample(tuple(p), "+".join(fit_names), "public_multiview", evidence_group="fit", photographs=tuple(fit_names)) for p in fit_points],
        [GroundSample(tuple(p), "+".join(held_names), "public_multiview", evidence_group="sealed-stereo", photographs=tuple(held_names))
         for p in held_points],
        up=up, reference_axis=right, tolerance=.015)
    r.update(
        source=source["data"], fit_photos=fit_names, holdout_photos=held_names,
        input_sha256=source["sha256"],
        ground_membership="Offline SegFormer ADE20K; registration and triangulation from existing benchmark.",
        fit_perspective_frame="Mean fit camera up only; no verified gravity and no absolute grade.",
        unmasked_fit_points=len(cloud), unmasked_reserve_points=len(hold),
        stereo_median_reprojection_px=float(np.median(errors)) if len(errors) else None)
    if "sealed_localization" in source:
        r["sealed_localization"] = source["sealed_localization"]
    return r


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sceaux", type=Path, required=True)
    parser.add_argument("--herz", type=Path, required=True)
    parser.add_argument("--segformer-local", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    import torch
    torch.set_num_threads(3)
    cv.setNumThreads(3)
    sys.addaudithook(deny_network)
    predict = load_local_ade20k(args.segformer_local)
    with tempfile.TemporaryDirectory() as work:
        result = {
            "Sceaux": benchmark(args.sceaux, predict, *collect_sceaux(args.sceaux, Path(work))),
            "Herz-Jesu-P8": benchmark(args.herz, predict, *collect_herz(args.herz)),
        }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out = args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(f"Wrote {out} characters to {args.out}")


if __name__ == "__main__":
    main()
