"""Measure image-space street clues without using owner measurements or the 3D model."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from brickhouse.vision.line_junction_proposals import propose

BENCH = Path(__file__).resolve().parents[1] / "frontend/benchmarks/real-house-5"
# Manually scoped region/rough direction; these are neither detector results
# nor physical measurements. ROIs stop at obstructions.
TRACKS = {
    1: {"base_paint": ((225, 994), (376, 998)), "curb": ((152, 1370), (568, 1131))},
    2: {"base_paint": ((233, 794), (579, 849)), "curb": ((305, 1196), (568, 1085)),
        "side_roof_eave": ((165, 39), (553, 382))},
}
POLE = ((605, 106), (649, 1045))  # tip visible; true grade connection not resolved
NO_METRIC_REASON = (
    "Image-space direction changes under perspective and camera rotation; "
    "there is no independently calibrated street plane or depth correspondence."
)


def edge_track(image, endpoints, *, tolerance=12.0, samples=21):
    """Median RGB jump along the normal of a seed; fit and check held-out pixels."""
    a, b = np.asarray(endpoints, dtype=float)
    d = b - a
    length = np.linalg.norm(d)
    if length <= 2 * tolerance or tolerance < 3 or samples < 7:
        raise ValueError("An edge track needs a finite, nontrivial search corridor.")
    u = d / length
    n = np.asarray([-u[1], u[0]])
    t = np.linspace(0.06, 0.94, samples)
    offsets = np.arange(-int(tolerance), int(tolerance) + 1)
    centers = a + t[:, None] * d
    xy = np.rint(centers[:, None, :] + offsets[None, :, None] * n).astype(int)
    if (xy < 0).any() or (xy[..., 0] >= image.shape[1]).any() or (xy[..., 1] >= image.shape[0]).any():
        raise ValueError("Edge corridor crosses the frame.")
    profiles = image[xy[..., 1], xy[..., 0]].astype(float)
    jumps = (profiles[:, 4:] + profiles[:, 3:-1] - profiles[:, :-4] - profiles[:, 1:-3]) / 2
    strength = np.linalg.norm(jumps, axis=2)
    top = strength.argmax(axis=1)
    positions = offsets[2:-2][top]
    empirical_jump = jumps[np.arange(samples), top]
    fit = np.arange(samples) % 2 == 0
    slope, intercept = np.polyfit(t[fit], positions[fit], 1)
    test = np.abs(positions[~fit] - (t[~fit] * slope + intercept))
    q1 = a + intercept * n
    q2 = b + (intercept + slope) * n
    support = (np.abs(positions - (t * slope + intercept)) <= 3).sum()
    return {
        "seed_px": [a.tolist(), b.tolist()], "search_half_width_px": tolerance,
        "endpoint_fit_px": np.round([q1, q2], 2).tolist(),
        "screen_angle_deg": round(float(np.degrees(np.arctan2(*(q2 - q1)[::-1]))), 2),
        "holdout_median_residual_px": round(float(np.median(test)), 2),
        "samples_within_3px": int(support),
        "samples": samples,
        "median_normal_jump_rgb": np.round(np.median(empirical_jump, axis=0), 2).tolist(),
        "locally_supported": bool(np.median(test) <= 3 and support >= .65 * samples
                                  and np.linalg.norm(np.median(empirical_jump, axis=0)) >= 5),
    }


def supporting_segments(segments, endpoints, *, max_deviation=9., max_angle=8.):
    """Select existing line-detector segments consistent with an image-space track."""
    a, b = np.asarray(endpoints, dtype=float)
    d = b - a
    length = np.linalg.norm(d)
    u = d / length
    n = np.asarray([-u[1], u[0]])
    supported = []
    for segment in segments:
        points = np.asarray(segment, dtype=float)
        change = points[1] - points[0]
        if np.linalg.norm(change) == 0:
            continue
        along = (points - a) @ u
        angle = np.degrees(np.arctan2(abs(change @ n), abs(change @ u)))
        start, end = max(0, min(along)), min(length, max(along))
        if (abs((points - a) @ n).max() <= max_deviation and angle <= max_angle
                and end > start):
            supported.append((start, end))
    start = end = coverage = 0.
    for left, right in sorted(supported):
        if left > end:
            coverage += end - start
            start = left
        end = max(right, end)
    coverage += end - start
    return {"segment_count": len(supported), "covered_fraction_union": round(coverage / length, 3)}


def run(bench=BENCH):
    import cv2

    parse = json.loads((bench / "manifest.json").read_text(encoding="utf-8"))
    photos = {row["photo_index"]: row["sha256"] for row in parse["photos"]}
    results = {}
    for idx, tracks in TRACKS.items():
        path = bench / f"{idx:02d}-original.jpg"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != photos[idx]:
            raise ValueError("Photograph does not match the pinned original.")
        bgr = cv2.imread(str(path))
        edges = propose(bgr)
        segments = np.asarray(edges["segments"]) / edges["scale"]
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        results[str(idx)] = {"photo_sha256": digest, "tracks": {}}
        for name, seed in tracks.items():
            track = edge_track(rgb, seed)
            results[str(idx)]["tracks"][name] = {
                **track, **supporting_segments(segments, track["endpoint_fit_px"]),
            }
        if idx == 2:
            results[str(idx)]["pole"] = {
                "endpoints_approximate_px": POLE,
                "visible_axis_span_px": round(float(np.linalg.norm(np.subtract(*POLE))), 2),
                **supporting_segments(segments, POLE, max_deviation=19.),
                "tip_visible": True, "ground_contact_confirmed": False,
                "observed": "Ladder-like recesses in a utility pole; exact model and installation unknown.",
                "scale_status": "abstain", "metric_height_m": None,
                "reason": "The base meets clutter/ground ambiguously, and class, installation depth, "
                          "and depth relative to the walls are not calibrated.",
            }
    return {
        "schema": "boldungo.street-photo-investigation.v1", "source": "image_only_semi_automatic",
        "opencv_version": cv2.__version__, "reviewed_photo_indices": [1, 2, 3, 4, 5],
        "image_angle_convention": "x right, y down; negative corresponds to upward toward image right",
        "scope": "Road strip in photos 1–2. Photos 3–5 document a distinct yard, "
                 "stairs and deck; no validated street-to-deck spatial tie.",
        "views": results,
        "facade_band_corner_continuity": "unverified: appearance on separate walls is not a matched corner feature",
        "street_grade_status": "abstain", "street_grade_pct": None, "grade_reason": NO_METRIC_REASON,
        "terrace_height_status": "abstain", "terrace_height_m": None,
        "terrain_geometry_promoted": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.dumps(run(), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
