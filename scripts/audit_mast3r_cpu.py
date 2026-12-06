"""Offline MASt3R-vs-SIFT pair and triangle audit. Never exports photo pixels or points.

Use a separately fetched, trusted official MASt3R checkout (including submodules)
and original checkpoint. The upstream checkpoint loader executes pickle/model
configuration code: do not use checkpoints from untrusted sources.
"""
from __future__ import annotations

import argparse
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import cv2 as cv
import numpy as np
from scipy.spatial import cKDTree


def nearly_unique(a, b, matcher, threshold=0.77):
    valid = {}
    for pair in matcher.knnMatch(a, b, k=2):
        if len(pair) == 2 and pair[0].distance < threshold * pair[1].distance:
            valid[pair[0].queryIdx] = pair[0].trainIdx
    return valid


def sift_matches(a, b):
    ka, da = a
    kb, db = b
    if da is None or db is None or min(len(da), len(db)) < 2:
        return np.zeros((0, 4))
    matcher = cv.BFMatcher(cv.NORM_L2)
    ab = nearly_unique(da, db, matcher)
    ba = nearly_unique(db, da, matcher)
    return np.asarray([(*ka[i].pt, *kb[j].pt) for i, j in ab.items()
                       if ba.get(j) == i], dtype=np.float64).reshape(-1, 4)


def prepare_matches(x, shape_a, shape_b):
    x = x[np.isfinite(x).all(axis=1)]
    # Match the author's 3-pixel border removal for both methods.
    shapes = np.array([*shape_a[::-1], *shape_b[::-1]])
    x = x[((x >= 3) & (x < shapes - 3)).all(axis=1)]
    return np.unique(x.astype(np.float64), axis=0)


def residuals(f, point_pairs):
    p = np.column_stack((point_pairs[:, :2], np.ones(len(point_pairs))))
    q = np.column_stack((point_pairs[:, 2:], np.ones(len(point_pairs))))
    fq = q @ f
    fp = p @ f.T
    numer = np.abs(np.sum(q * fp, axis=1))
    denom = np.sqrt(np.sum(fq[:, :2] ** 2 + fp[:, :2] ** 2, axis=1))
    return np.divide(numer, denom, out=np.full_like(numer, np.inf), where=denom > 1e-12)


def reprojection(h, x):
    if h is None or h.shape != (3, 3) or abs(np.linalg.det(h)) < 1e-12:
        return np.full(len(x), np.inf)
    p = np.column_stack((x[:, :2], np.ones(len(x))))
    q = np.column_stack((x[:, 2:], np.ones(len(x))))
    hq, hp = q @ np.linalg.inv(h).T, p @ h.T
    with np.errstate(divide="ignore", invalid="ignore"):
        d = np.maximum(np.linalg.norm(hq[:, :2] / hq[:, 2:] - p[:, :2], axis=1),
                       np.linalg.norm(hp[:, :2] / hp[:, 2:] - q[:, :2], axis=1))
    return np.where(np.isfinite(d), d, np.inf)


def audit_pair(x, shape_a, shape_b, seed):
    x = prepare_matches(x, shape_a, shape_b)
    # Reserve separate source spatial tiles, not random nearly coincident pixels.
    tile = (x[:, :2] // 32).astype(int)
    held = (tile[:, 0] + 3 * tile[:, 1]) % 4 == 0
    a, b = x[~held], x[held]
    report = {"reciprocal_matches": len(x), "fit_candidates": len(a),
              "reserved_candidates": len(b), "reserved_supported": 0,
              "reserved_off_dominant_homography": 0,
              "reserved_coverage_both": [0.0, 0.0],
              "fit_supported": 0, "edge_supported": False}
    if len(a) < 16 or len(b) < 8:
        return report, b[:0], b[:0]
    cv.setRNGSeed(seed)
    f, _ = cv.findFundamentalMat(a[:, :2], a[:, 2:], cv.USAC_MAGSAC, 1.5, 0.999, 10000)
    if f is None or f.shape != (3, 3):
        return report, b[:0], b[:0]
    h, hm = cv.findHomography(a[:, :2], a[:, 2:], cv.USAC_MAGSAC, 2.5,
                              maxIters=10000, confidence=.999)
    a_ok = residuals(f, a) <= 1.5
    b_ok = residuals(f, b) <= 1.5
    hb = b[b_ok]
    # Off-plane evidence is diagnostic. A homography may be absent, or just a
    # rough approximation of a plane plus distortion: this is not 3D proof.
    off = (reprojection(h, hb) > 3.0).sum() if h is not None else 0
    coverage = [round(cv.contourArea(cv.convexHull(y.astype(np.float32))) /
                      (shape[0] * shape[1]), 4) if len(y) >= 3 else 0.0
                for y, shape in ((hb[:, :2], shape_a), (hb[:, 2:], shape_b))]
    report.update(reserved_supported=len(hb), fit_supported=int(a_ok.sum()),
                  reserved_off_dominant_homography=int(off),
                  reserved_symmetric_homography_inliers=int((reprojection(h, b) <= 3).sum()),
                  dominant_homography_fit_inliers=int(hm.sum()) if hm is not None else 0,
                  reserved_coverage_both=coverage,
                  reserved_median_sampson_px=round(float(np.median(residuals(f, hb))), 3) if len(hb) else None,
                  edge_supported=bool(len(hb) >= 16 and len(hb) >= len(b) * .35
                                      and a_ok.sum() >= 24 and min(coverage) >= .02))
    all_ok = x[residuals(f, x) <= 1.5]
    return report, all_ok, hb


def loop_closures(ij, ik, jk, r=2.0):
    """Require all three associations to close and be mutually unique in 2px balls."""
    if not min(len(ij), len(ik), len(jk)):
        return 0
    ti = cKDTree(ik[:, :2])
    tj = cKDTree(jk[:, :2])
    closure = set()
    for ix, (p, q) in enumerate(zip(ij[:, :2], ij[:, 2:])):
        js = ti.query_ball_point(p, r)
        ks = tj.query_ball_point(q, r)
        if len(js) == len(ks) == 1 and np.linalg.norm(ik[js[0], 2:] - jk[ks[0], 2:]) <= r:
            closure.add((ix, js[0], ks[0]))
    unique = [{i: 0 for i in {row[k] for row in closure}} for k in range(3)]
    for row in closure:
        for i, j in enumerate(row):
            unique[i][j] += 1
    return sum(all(unique[i][j] == 1 for i, j in enumerate(row)) for row in closure)


def track_summary(results, ids):
    graph = {i: {i} for i in ids}
    for (i, j), (row, _, _) in results.items():
        if row["edge_supported"]:
            graph[i].add(j)
            graph[j].add(i)
    for k in ids:
        for i in ids:
            if k in graph[i]:
                graph[i].update(graph[k])
    tri = {}
    for i, j, k in combinations(ids, 3):
        pairs = [(i, j), (i, k), (j, k)]
        confirmed = all(results[p][0]["edge_supported"] for p in pairs)
        # Keep exploratory triangles visible. One link is not used to fit F;
        # other two may include fit points. No camera registration inferred.
        tri[f"{i}-{j}-{k}"] = {
            "all_candidate_closures_gated": loop_closures(*(results[p][1] for p in pairs)),
            "closure_with_reserved_ij_anchor": loop_closures(results[i, j][2], results[i, k][1], results[j, k][1]),
            "all_three_edges_supported": confirmed}
    return {"components": [list(x) for x in sorted({tuple(sorted(v)) for v in graph.values()})],
            "three_view_cycles": tri,
            "status": "pixel-cycle evidence only, not a reconstruction or metric control"}


def deny_network(event, args):
    # This experiment has no reason to contact any host during inference.
    # An audit hook denies network syscalls reached via Python's sockets; it
    # is not an OS-level sandbox for arbitrary third-party native extensions.
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname"}:
        raise PermissionError("The MASt3R audit is offline-only")


def house_mask(path, reference, polygon, shape):
    """Project a reviewed, coarse 2D ROI through the official 512px crop."""
    from PIL import Image, ImageOps

    with Image.open(path) as src:
        w, h = ImageOps.exif_transpose(src).size
    rw, rh = reference
    if abs(w / rw - h / rh) > .025 * max(w / rw, h / rh):
        raise ValueError("Reviewed ROI framing does not match the photograph")
    wr, hr = (round(value * 512 / max(w, h)) for value in (w, h))
    cw = 2 * ((wr // 2) // 8) * 8
    ch = 2 * ((hr // 2) // 8) * 8
    if wr == hr:
        ch = 3 * cw // 4
    if (ch, cw) != tuple(shape):
        raise ValueError("ROI transform does not match the actual official crop")
    xy = np.asarray(polygon, dtype=float) * [wr / rw, hr / rh] - [wr // 2 - cw // 2, hr // 2 - ch // 2]
    mask = np.zeros(shape, dtype=np.uint8)
    cv.fillPoly(mask, [np.rint(xy).astype(np.int32)], 1)
    return mask.astype(bool)


def compare_rois(rows, mask_a, mask_b):
    u = rows[:, :2].round().astype(int)
    v = rows[:, 2:].round().astype(int)
    a = mask_a[u[:, 1], u[:, 0]]
    b = mask_b[v[:, 1], v[:, 0]]
    return (a & b), {
        "both_inside": int((a & b).sum()),
        "either_endpoint_outside": int((~(a & b)).sum()),
        "both_outside": int((~a & ~b).sum()),
    }


def version(path):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()


def infer(args, *, inspect_reserved=None):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    if not args.checkpoint.is_file() or not (args.upstream / "mast3r/model.py").is_file():
        raise ValueError("Specify a local trusted official model and checkout")
    with args.checkpoint.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != args.checkpoint_sha256:
        raise ValueError("Checkpoint SHA-256 mismatch")
    sys.addaudithook(deny_network)
    sys.path.insert(0, str(args.upstream.resolve()))
    import torch

    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    cv.setNumThreads(args.threads)
    from mast3r.model import AsymmetricMASt3R
    from mast3r.fast_nn import fast_reciprocal_NNs
    from dust3r.inference import inference
    from dust3r.utils.image import load_images

    # Load trusted weights by reference instead of allocating another full
    # in-memory copy. The official checkpoint uses PyTorch ZIP format.
    start = time.monotonic()
    load = torch.load

    def mmap_load(file, *pos, **kw):
        if isinstance(file, (str, Path)) and Path(file).resolve() == args.checkpoint.resolve():
            kw.setdefault("mmap", True)
        return load(file, *pos, **kw)

    torch.load = mmap_load
    try:
        model = AsymmetricMASt3R.from_pretrained(str(args.checkpoint)).eval()
    finally:
        torch.load = load
    load_seconds = round(time.monotonic() - start, 2)

    sets = {}
    for name, paths in (("public", args.public), ("private", args.private)):
        if not paths:
            continue
        if not 2 <= len(paths) <= 12 or not all(p.is_file() for p in paths):
            raise ValueError("Use 2 to 12 explicit local photographs")
        images = load_images([str(p) for p in paths], size=512, verbose=False)
        if len(images) != len(paths):
            raise ValueError("All input photographs must have recognized formats")
        # SIFT and neural descriptors operate on exactly the same raster.
        shapes = [tuple(map(int, im["true_shape"][0])) for im in images]
        sift = cv.SIFT_create(nfeatures=4000)
        sf = [sift.detectAndCompute(np.uint8(np.round(((v["img"][0].mean(dim=0).numpy() + 1.) * 127.5).clip(0, 255))), None)
              for v in images]
        ms, ss, timings = {}, {}, {}
        ids = range(1, len(paths) + 1)
        masks = None
        diagnostics = {}
        matched_on_target = {}
        if args.posthoc_house_regions:
            from scripts.audit_independent_sfm import HOUSE_REGIONS
            ids = range(3, 6)
            masks = [house_mask(p, size, polygon, shape)
                     for p, (size, polygon), shape in zip(paths, HOUSE_REGIONS, shapes)]
        for i, j in combinations(ids, 2):
            start = time.monotonic()
            a, b = i - 1, j - 1
            with torch.inference_mode():
                out = inference([(images[a], images[b])], model, "cpu", batch_size=1, verbose=False)
                da, db = [out[k]["desc"][0] for k in ("pred1", "pred2")]
                u, v = fast_reciprocal_NNs(da, db, subsample_or_initxy1=8, device="cpu",
                                            dist="dot", block_size=2048)
            ms[i, j] = audit_pair(np.column_stack((u, v)), shapes[a], shapes[b], i * 31 + j)
            if inspect_reserved is not None and ms[i,j][0]["edge_supported"]:
                # In-process hook for testing a separate geometry solver
                # with frozen feature matches; never serialized by this tool.
                inspect_reserved(name,i,j,shapes[a],shapes[b],ms[i,j][2].copy())
            ss[i, j] = audit_pair(sift_matches(sf[a], sf[b]), shapes[a], shapes[b], i * 31 + j)
            if masks is not None:
                row, agreed, reserved = ms[i, j]
                clean, clean_counts = compare_rois(agreed, masks[a], masks[b])
                clean_reserved, reserved_counts = compare_rois(reserved, masks[a], masks[b])
                matched_on_target[i, j] = row, agreed[clean], reserved[clean_reserved]
                diagnostics[f"{i}-{j}"] = {"all_geometrically_compatible": clean_counts,
                                           "reserved_geometrically_compatible": reserved_counts}
            timings[f"{i}-{j}"] = round(time.monotonic() - start, 2)
            print(f"{name} {i}-{j}: MASt3R / SIFT reserved {ms[i,j][0]['reserved_supported']} / "
                  f"{ss[i,j][0]['reserved_supported']}", flush=True)
            del out, da, db
        sets[name] = {"views": len(paths), "inputs": [{"height": h, "width": w} for h, w in shapes],
                      "pair_seconds": timings, "mast3r": format_method(ms, ids), "sift": format_method(ss, ids)}
        if masks is not None:
            cycles = track_summary(matched_on_target, ids)["three_view_cycles"]
            for row in cycles.values():
                row.pop("all_three_edges_supported")  # edge gating was deliberately unmasked
            sets[name]["posthoc_region_diagnostics"] = {
                "limits": "coarse reviewed regions, may include context; not precise building or component masks; "
                          "used only after unmasked inference and geometry check",
                "pairs": diagnostics,
                "three_view_cycles_with_all_endpoints_inside": cycles,
            }
    return {"protocol": "offline MASt3R vs SIFT, MAGSAC fundamental matrices with fixed disjoint source tiles; "
            "no masks or owner measurements; no output pixels, keypoints, or photo names",
            "model_license": "CC BY-NC-SA 4.0; research-only experiment, not a production dependency",
            "upstream_commit": version(args.upstream),
            "dust3r_commit": version(args.upstream / "dust3r"),
            "croco_commit": version(args.upstream / "dust3r/croco"),
            "checkpoint_sha256": digest, "load_seconds": load_seconds, "torch": torch.__version__,
            "sets": sets}


def format_method(results, ids):
    return {"pairs": {f"{i}-{j}": row[0] for (i, j), row in results.items()},
            **track_summary(results, ids)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--checkpoint-sha256", required=True)
    parser.add_argument("--public", type=Path, nargs="+")
    parser.add_argument("--private", type=Path, nargs="+")
    parser.add_argument("--posthoc-house-regions", action="store_true",
                        help="rerun only P3/P4/P5 then measure membership in existing approximate building regions")
    parser.add_argument("--threads", type=int, choices=(1, 2), default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not (args.public or args.private):
        parser.error("Provide explicitly ordered --public and/or --private inputs")
    if args.posthoc_house_regions and (args.public or len(args.private or []) != 5):
        parser.error("--posthoc-house-regions requires exactly the five original private photos in order")
    args.output.write_text(json.dumps(infer(args), indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
