#!/usr/bin/env python3
"""Offline DSINE v02 normals audit. Camera frame: right, down, forward.

Pass original images explicitly, in order. Other site files and owner sketches
are not read. No training or network is performed. Keep dense outputs local.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageOps


def infer(args):
    import torch
    import torch.nn.functional as F

    torch.set_num_threads(args.threads)
    sys.path.insert(0, str(args.upstream.resolve()))
    import geffnet
    from models.dsine import v02

    settings = SimpleNamespace(
        NNET_encoder_B=5, NNET_decoder_NF=2048, NNET_decoder_BN=False,
        NNET_decoder_down=8, NNET_learned_upsampling=True, NNET_output_dim=3,
        NNET_feature_dim=64, NNET_hidden_dim=64, NRN_prop_ps=5,
        NRN_num_iter_train=5, NRN_num_iter_test=5, NRN_ray_relu=True,
    )
    # Upstream initialises an unrelated pretrained encoder and allocates its
    # pixel grid on CUDA: use full local checkpoint and construct on CPU.
    make_encoder = geffnet.create_model
    make_coordinates = v02.get_pixel_coords

    class CPUGrid:
        def __init__(self, tensor):
            self.tensor = tensor

        def to(self, device):
            if device != 0:
                raise RuntimeError(f"Unexpected DSINE allocator: {device!r}")
            return self.tensor

    def model_without_download(name, pretrained=False, **kwargs):
        return make_encoder(name, pretrained=False, **kwargs)

    def coordinates(h, w):
        return CPUGrid(make_coordinates(min(h, args.max_side + 32),
                                        min(w, args.max_side + 32)))

    with patch.object(geffnet, "create_model", model_without_download), patch.object(
        v02, "get_pixel_coords", coordinates
    ):
        model = v02.DSINE_v02(settings)
    params = torch.load(args.checkpoint, map_location="cpu", weights_only=True)["model"]
    model.load_state_dict({k.removeprefix("module."): v for k, v in params.items()})
    model.eval()
    args.out.mkdir(parents=True, exist_ok=True)
    metadata = {
        "method": "DSINE v02, local CPU",
        "max_side": args.max_side,
        "fov_degrees": args.fov,
        "fov_axis": "longest image dimension",
        "note": "Camera-frame normal angles, not surface identity or world geometry.",
        "images": [],
    }
    mean = torch.tensor([.485, .456, .406])[None, :, None, None]
    std = torch.tensor([.229, .224, .225])[None, :, None, None]
    for i, path in enumerate(args.images, 1):
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
            source_size = image.size
            image.thumbnail((args.max_side, args.max_side), Image.Resampling.LANCZOS)
        w, h = image.size
        left = (-w % 32) // 2
        top = (-h % 32) // 2
        pad = (left, -w % 32 - left, top, -h % 32 - top)
        x = torch.from_numpy(np.array(image)).permute(2, 0, 1)[None].float() / 255.
        x = (F.pad(x, pad) - mean) / std
        normals = []
        start = time.monotonic()
        for fov in args.fov:
            f = max(w, h) / (2 * math.tan(math.radians(fov / 2)))
            K = torch.tensor([[[f, 0, (w - 1) / 2 + left],
                               [0, f, (h - 1) / 2 + top], [0, 0, 1.]]])
            with torch.inference_mode():
                last = model(x, intrins=K, mode="test")[-1][0, :, top:top+h, left:left+w]
            y = last.permute(1, 2, 0).contiguous().numpy()
            if not np.all(np.isfinite(y)):
                raise RuntimeError("DSINE produced invalid normals")
            normals.append(y)
        stack = np.stack(normals)
        np.savez_compressed(args.out / f"p{i}.npz", normals=stack, fov=args.fov,
                            image_size=source_size)
        dots = np.clip(np.sum(stack[0] * stack[-1], axis=-1), -1, 1)
        spread = np.rad2deg(np.arccos(dots))
        row = dict(image=f"P{i}", source_size=source_size, normal_size=[w, h],
                   source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                   fov_endpoint_spread_deg=dict(zip(["p50", "p90", "p99"],
                       [round(float(s), 2) for s in np.percentile(spread, [50, 90, 99])])),
                   elapsed_s=round(time.monotonic()-start, 2))
        metadata["images"].append(row)
        print(json.dumps(row), flush=True)
    (args.out / "summary.json").write_text(json.dumps(metadata, indent=2) + "\n")


def compare_photo_regions(out, zones, surface_classes, raster_w, raster_h):
    """Compare normals within each camera. Never infer cross-camera identity."""
    from itertools import combinations
    import cv2

    def axis_angle(a, b):
        return np.rad2deg(np.arccos(np.clip(np.abs(np.sum(a * b, axis=-1)), 0, 1)))

    def degrees(values):
        return [round(float(value), 2) for value in values]

    report = {}
    for view, patches in zones.items():
        with np.load(out / f"p{view}.npz", allow_pickle=False) as record:
            normal_stack, fov = record["normals"], record["fov"]
        _, h, w, _ = normal_stack.shape
        normal_stack /= np.maximum(1e-8, np.linalg.norm(normal_stack, axis=-1, keepdims=True))
        patch_stats, medians = {}, {}
        for tag, (kind, polygon) in patches.items():
            if kind not in surface_classes:
                continue
            xy = np.rint((np.asarray(polygon) + .5) * [w/raster_w, h/raster_h] - .5)
            mask = np.zeros((h, w), np.uint8)
            cv2.fillPoly(mask, [xy.astype(np.int32)], 1)
            mask = cv2.erode(mask, np.ones((5, 5), np.uint8)).astype(bool)
            if np.count_nonzero(mask) < 9:
                continue
            vals = normal_stack[:, mask]
            center = np.median(vals, axis=1)
            center /= np.maximum(1e-8, np.linalg.norm(center, axis=-1, keepdims=True))
            medians[tag] = center
            patch_stats[tag] = dict(
                pixels=int(np.count_nonzero(mask)),
                median_normals_camera=center.round(4).tolist(),
                internal_dispersion_p90_deg=degrees(np.percentile(
                    axis_angle(vals, center[:, None]), 90, axis=1)),
                max_median_axis_change_deg=degrees([max(axis_angle(a,b)
                    for a,b in combinations(center, 2))])[0],
                endpoint_pixel_change_p50_p90_deg=degrees(np.percentile(
                    axis_angle(vals[0], vals[-1]), [50, 90])),
            )
        report[view] = {
            "fov_degrees": fov.tolist(), "patches": patch_stats,
            "paired_axis_angles_deg": {f"{tag}/{other}": degrees(axis_angle(
                medians[tag], medians[other])) for tag, other in combinations(medians, 2)},
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-side", default=544, type=int)
    parser.add_argument("--threads", default=2, type=int)
    parser.add_argument("--fov", default=[45, 60, 75], type=float, nargs="+")
    parser.add_argument("--regions", action="store_true",
                        help="After inference, compare photo-only reviewer patches.")
    parser.add_argument("--images", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    if args.max_side < 32 or args.threads < 1:
        parser.error("max side must be at least 32 and threads positive")
    if len(args.fov) < 2 or not all(0 < x < 180 for x in args.fov):
        parser.error("at least two camera angles in (0, 180) are required")
    from scripts.audit_vggt_cpu import deny_network
    from scripts.benchmark_independent_house import validate_photos
    originals = validate_photos(args.images[0].parent)
    if [p.resolve() for p in args.images] != [p.resolve() for p in originals.values()]:
        parser.error("Pass exactly the five hash-checked originals in order")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    sys.addaudithook(deny_network)
    infer(args)
    if args.regions:
        from scripts.benchmark_oriented_surfaces import H, W, SURFACES, ZONES
        stats = compare_photo_regions(args.out, ZONES, SURFACES, W, H)
        (args.out / "regions.json").write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    main()
