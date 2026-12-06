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

def _sort_line(points):
    """Orient lines from left to right, or top to bottom when near vertical."""
    q = np.asarray(points, dtype=float).reshape(2, 2)
    d = q[1] - q[0]
    axis = 0 if abs(d[0]) >= abs(d[1]) else 1
    return q if d[axis] >= 0 else q[::-1]


def _edge_pool(image):
    """Combine the existing LSD detector with a longer-gap Canny/Hough search."""
    import cv2

    proposal = propose(image)
    scale = proposal["scale"]
    # The proposal produces coordinates in the resized image. Independently
    # search that frame for edges that survive gaps (clutter, shadow, plants).
    scaled = cv2.resize(image, tuple(proposal["size"]), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(scaled, cv2.COLOR_BGR2GRAY)
    canny = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0), 35, 105)
    hough = cv2.HoughLinesP(canny, 1, np.pi / 360, 40, minLineLength=65, maxLineGap=25)
    pool = [(line, "lsd") for line in proposal["segments"]]
    if hough is not None:
        segments = sorted(hough.reshape(-1, 2, 2), key=lambda p: -np.linalg.norm(p[1] - p[0]))
        pool.extend((line, "canny_hough") for line in segments[:160])
    return [(_sort_line(line) / scale, method) for line, method in pool]


def _same_edge(a, b, *, offset=8., degrees=4.):
    """Compare only the line over its measured overlap; ignore intercepts outside it."""
    u = a[1] - a[0]
    length = np.linalg.norm(u)
    u /= length
    n = np.asarray([-u[1], u[0]])
    t = (b - a[0]) @ u
    x = (b - a[0]) @ n
    begin, end = max(0., t.min()), min(length, t.max())
    if end <= begin or abs(t[1] - t[0]) < 1:
        return None
    d = np.interp([begin, end], t if t[0] < t[1] else t[::-1],
                  x if t[0] < t[1] else x[::-1])
    angle = abs(np.degrees(np.arctan((x[1] - x[0]) / (t[1] - t[0]))))
    if angle > degrees or np.max(np.abs(d)) > offset:
        return None
    return float((end - begin) / min(length, abs(t[1] - t[0])))


def _trim(points, width, height, margin):
    """Trim Canny line borders so the later perpendicular scan is in bounds."""
    end = points[1] - points[0]
    limits = [0., 1.]
    for dim, frame in enumerate((width, height)):
        if abs(end[dim]) < 1e-8:
            if not margin <= points[0, dim] <= frame - 1 - margin:
                return None
            continue
        crossings = sorted(((margin - points[0, dim]) / end[dim],
                            (frame - 1 - margin - points[0, dim]) / end[dim]))
        limits = [max(limits[0], crossings[0]), min(limits[1], crossings[1])]
    if limits[0] >= limits[1]:
        return None
    return points[0] + np.asarray(limits)[:, None] * end


def detect_exterior_cues(image, *, candidate_limit=10):
    """Suggest multiple 2D cues from a whole photograph without image-specific coordinates.

    Coordinate/angle filters are broad hypotheses about image composition, not
    semantic labels, camera calibration or proof of scale. Independent detector
    paths run on the same image and therefore are *not* independent metric
    references. Portability to framing/cameras outside the tested set is open.
    """
    import cv2

    if type(candidate_limit) is not int or not 1 <= candidate_limit <= 30:
        raise ValueError("Invalid exterior candidate budget.")
    pool = _edge_pool(image)
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    h, w = image.shape[:2]
    frame = max(w, h)
    filters = {name: [] for name in ("upright_shaft", "foreground_edge", "base_band_edge",
                                     "roof_edge", "structure_edge")}
    current_limit = 5 * candidate_limit
    for line, method in pool:
        a, b = line
        delta = b - a
        length = np.linalg.norm(delta)
        angle = abs(np.degrees(np.arctan2(*delta[::-1])))
        acute = min(angle, 180 - angle)
        mid_y = np.mean(line[:, 1]) / h
        roles = []
        if acute >= 77 and length >= .14 * h:
            roles.append("upright_shaft")
        if 9 <= acute <= 57 and mid_y >= .60 and length >= .115 * frame:
            roles.append("foreground_edge")
        if acute <= 21 and .38 <= mid_y <= .85 and length >= .085 * frame:
            roles.append("base_band_edge")
        if acute <= 53 and mid_y < .42 and length >= .115 * frame:
            roles.append("roof_edge")
        if acute <= 65 and .40 <= mid_y <= .82 and length >= .10 * frame:
            roles.append("structure_edge")
        for role in roles:
            filters[role].append((length, method, line))

    out = {}
    tolerance = float(max(4, round(.007 * frame)))
    for role, possibilities in filters.items():
        ranked = sorted(possibilities, key=lambda x: -x[0])[:current_limit]
        evaluated = []
        for length, method, raw in ranked:
            line = _trim(raw, w, h, int(tolerance) + 2)
            if line is None or np.linalg.norm(line[1] - line[0]) <= 3 * tolerance:
                continue
            track = edge_track(rgb, line, tolerance=tolerance, samples=21)
            if any((_same_edge(np.asarray(item["endpoint_fit_px"]), line, offset=tolerance * .7) or 0.) >= .65
                   for item in evaluated):
                continue
            track["detector"] = method
            track["length_px"] = round(float(np.linalg.norm(line[1] - line[0])), 2)
            track["support_score"] = round(float(track["length_px"] / frame
                * track["samples_within_3px"] / track["samples"]
                * (1 if track["locally_supported"] else .48)), 5)
            evaluated.append(track)
        out[role] = sorted(evaluated, key=lambda d: -d["support_score"])[:candidate_limit]

    # Expose an alternate interpretation when a parallel boundary shares the run.
    # A curb pair can also be a paving seam; a shaft pair can be a wall pipe or
    # a mullion, and a roof-edge pair can be a fascia instead of a gutter.
    out["parallel_pairs"] = {}
    for family, role, lo, hi in (
        ("utility_pole_or_pipe", "upright_shaft", .005, .045),
        ("curb_or_paving_seam", "foreground_edge", .002, .045),
        ("paint_or_material_transition", "base_band_edge", .004, .036),
        ("gutter_or_fascia", "roof_edge", .0018, .027),
        ("terrace_edge_or_parapet", "structure_edge", .003, .095),
    ):
        out["parallel_pairs"][family] = _edge_pairs(out[role], frame, lo, hi)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    for pair in out["parallel_pairs"]["utility_pole_or_pipe"]:
        a, b = [out["upright_shaft"][i]["endpoint_fit_px"] for i in pair["indices"]]
        pair["crossbar_probe"] = shaft_crossbar_probe(gray, a, b)
    for item in out["structure_edge"]:
        if item["locally_supported"]:
            item["picket_probe"] = rail_picket_probe(gray, item["endpoint_fit_px"])
    out["roof_upright_junctions"] = _eave_end_junctions(out["roof_edge"], out["upright_shaft"], frame)
    return out


def _edge_pairs(lines, frame, low, high):
    pairs = []
    for i, current in enumerate(lines):
        a = np.asarray(current["endpoint_fit_px"])
        v = a[1] - a[0]
        length = np.linalg.norm(v)
        u = v / length
        n = np.asarray([-u[1], u[0]])
        for j in range(i + 1, len(lines)):
            other = lines[j]
            b = np.asarray(other["endpoint_fit_px"])
            if not (current["locally_supported"] and other["locally_supported"]):
                continue
            t = (b - a[0]) @ u
            x = (b - a[0]) @ n
            begin, end = max(0., t.min()), min(length, t.max())
            if end - begin < max(.075 * frame, .45 * min(length, abs(t[1] - t[0]))):
                continue
            offsets = np.interp([begin, end], t if t[0] < t[1] else t[::-1],
                                x if t[0] < t[1] else x[::-1])
            if offsets[0] * offsets[1] <= 0 or min(abs(offsets)) < low * frame or max(abs(offsets)) > high * frame:
                continue
            # This tolerance admits visible perspective convergence; no
            # assertion that separation in the physical object is constant.
            if abs(np.degrees(np.arctan((offsets[1] - offsets[0]) / (end - begin)))) > 8:
                continue
            jump1 = np.asarray(current["median_normal_jump_rgb"])
            jump2 = np.asarray(other["median_normal_jump_rgb"])
            pairs.append({"indices": [i, j], "overlap_px": round(end - begin, 2),
                          "screenspace_separations_px": np.round(np.abs(offsets), 2).tolist(),
                          "opposite_contrast_polarity": bool(jump1 @ jump2 < 0)})
    return sorted(pairs, key=lambda p: -p["overlap_px"])[:10]
def _eave_end_junctions(roof, uprights, frame):
    """Suggest image junctions at a roof-line/vertical-edge termination.

    Candidate alternatives are drainage, masonry corner, occluding object,
    or coincidental alignment. A near intersection is not a resolved contact.
    """
    leads = []
    max_gap = .028 * frame
    for i, eave in enumerate(roof):
        if not eave["locally_supported"]:
            continue
        a, b = np.asarray(eave["endpoint_fit_px"])
        for j, upright in enumerate(uprights):
            if not upright["locally_supported"]:
                continue
            c, d = np.asarray(upright["endpoint_fit_px"])
            if c[1] > d[1]:
                c, d = d, c
            v, w = b - a, d - c
            det = v[0] * w[1] - v[1] * w[0]
            if abs(det) < .42 * np.linalg.norm(v) * np.linalg.norm(w):
                continue
            t, u = np.linalg.solve(np.asarray([v, -w]).T, c - a)
            t_gap = max(0., -t, t - 1.) * np.linalg.norm(v)
            u_gap = abs(u) * np.linalg.norm(w)
            if t_gap > max_gap or u_gap > max_gap:
                continue
            terminus = min(abs(t), abs(t - 1.)) * np.linalg.norm(v)
            if terminus > .08 * frame:
                continue
            leads.append({"roof_index": i, "upright_index": j,
                          "point_px": np.round(a + t * v, 2).tolist(),
                          "roof_endpoint_distance_px": round(float(terminus), 2),
                          "upright_top_distance_px": round(float(u_gap), 2)})
    return sorted(leads, key=lambda x: x["roof_endpoint_distance_px"] + x["upright_top_distance_px"])[:8]


def shaft_crossbar_probe(gray, a, b):
    """Probe the section between a pair of detected shaft boundaries.

    Seek repeated, similarly spaced dark/light transitions on the shaft but
    not in neighboring strips. Such texture can be consistent with openings
    in the shaft; it does not identify a standard, type or real spacing.
    """
    import cv2

    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    a, b = (q if q[0, 1] <= q[1, 1] else q[::-1] for q in (a, b))
    y_start, y_stop = max(a[0, 1], b[0, 1]), min(a[1, 1], b[1, 1])
    if y_stop - y_start < .15 * max(gray.shape):
        return None
    y = np.arange(np.ceil(y_start), np.floor(y_stop))
    p = np.sort([np.interp(y, q[:, 1], q[:, 0]) for q in (a, b)], axis=0)
    center, width = p.mean(axis=0), p[1] - p[0]
    if min(width) < 6 or min(center - 1.15 * width) < 0 or max(center + 1.15 * width) >= gray.shape[1] - 1:
        return None
    # Compare center, left and right in identical normalization. Symmetric
    # sample grids avoid mistaking edges parallel to the shaft for crossbars.
    offsets = np.linspace(-.19, .19, 7)
    profiles = []
    for lateral in [0., -.95, .95]:
        x = center[:, None] + width[:, None] * (offsets + lateral)[None, :]
        strip = cv2.remap(gray.astype(np.float32), x.astype(np.float32),
                          np.repeat(y[:, None], len(offsets), axis=1).astype(np.float32), cv2.INTER_LINEAR)
        z = np.median(strip, axis=1)
        profiles.append(z)

    # Fit periodicity on an upper interval, check the selected period on a
    # disjoint lower interval. Use both neighboring strips as clutter controls.
    lo = int(max(10, .45 * np.median(width)))
    hi = int(min(len(y) / 5, 1.95 * np.median(width)))
    split = len(y) // 2
    if hi <= lo + 1 or split < 3 * lo:
        return None

    def correlation(z, lag):
        x, y = z[:-lag], z[lag:]
        x, y = x - x.mean(), y - y.mean()
        norm = np.linalg.norm(x) * np.linalg.norm(y)
        return float(x @ y / norm) if norm > 1e-8 else 0.

    def fit_period(upper, lower):
        def highpass(z):
            blur = cv2.GaussianBlur(z[:, None], (1, 0), sigmaX=0.,
                                    sigmaY=max(2., float(np.median(width)) / 3))[:, 0]
            return z - blur

        # Never smooth across the boundary between fit and holdout.
        upper = highpass(upper)
        lower = [highpass(z) for z in lower]
        offsets = range(lo, hi + 1)
        fit = np.asarray([correlation(upper, k) for k in offsets])
        peaks = [i for i in range(1, len(fit) - 1) if fit[i] > fit[i - 1] and fit[i] >= fit[i + 1]]
        if not peaks:
            return None
        best = max(peaks, key=lambda i: fit[i])
        lag = lo + best
        held = [correlation(z, lag) for z in lower]
        return {"lag_samples": lag, "fit_correlation": round(float(fit[best]), 3),
                "holdout_correlation": round(held[0], 3),
                "holdout_adjacent_controls": [round(x, 3) for x in held[1:]],
                "repeat_candidate": bool(fit[best] >= .25 and held[0] >= .25
                                         and held[0] - max(held[1:]) >= .18)}

    # Competing hypotheses: unchanging period in the image versus period
    # changing in proportion to projected width (constant object width only
    # assumed in this alternative, not inferred). The latter does NOT rectify
    # the pole metrically, and taper may violate the assumption.
    fixed = fit_period(profiles[0][:split], [z[split:] for z in profiles])
    projected_width_steps = np.cumsum(np.median(width) / width)
    step = (projected_width_steps[-1] - projected_width_steps[0]) / (len(y) - 1)
    resample_at = projected_width_steps[0] + np.arange(len(y)) * step
    fit_grid = resample_at[resample_at <= projected_width_steps[split-1]]
    held_grid = resample_at[resample_at >= projected_width_steps[split:][0]]
    warped = None
    if min(len(fit_grid), len(held_grid)) >= 2 * hi:
        warp_fit = np.interp(fit_grid, projected_width_steps[:split], profiles[0][:split])
        warp_held = [np.interp(held_grid, projected_width_steps[split:], z[split:]) for z in profiles]
        warped = fit_period(warp_fit, warp_held)
    return {"tested_span_px": len(y), "constant_image_period": fixed, "width_scaled_period": warped,
            "repeat_candidate": any(x and x["repeat_candidate"] for x in (fixed, warped))}



def rail_picket_probe(gray, edge):
    """Look for repeated strips beneath a long edge, but not above it.

    A consistently spaced run can suggest a balustrade; louvers, cladding or
    a fence are retained alternatives. No projected size becomes metric.
    """
    import cv2

    a, b = np.asarray(edge, dtype=float)
    a, b = (a, b) if a[0] <= b[0] else (b, a)
    v = b - a
    length = np.linalg.norm(v)
    if length < .12 * max(gray.shape) or v[0] < .65 * length:
        return None
    samples = int(length)
    s = np.linspace(.035,.965,samples)
    normal = np.asarray([-v[1], v[0]]) / length
    rows = a + s[:, None] * v
    def profile(offsets):
        grid = rows[:,None,:] + np.asarray(offsets)[None,:,None] * normal
        if np.any(grid < 0) or np.any(grid[:,:,0] >= gray.shape[1]-1) or np.any(grid[:,:,1] >= gray.shape[0]-1):
            return None
        values = cv2.remap(gray.astype(np.float32), grid[:,:,0].astype(np.float32),
                           grid[:,:,1].astype(np.float32), cv2.INTER_LINEAR)
        z = np.median(values, axis=1)
        return z - cv2.GaussianBlur(z[:,None], (1,0), sigmaX=0., sigmaY=max(1., length*.011))[:,0]

    distances = np.linspace(.032, .088, 9) * length
    control, below, lower = profile(-distances), profile(distances), profile(distances + .065 * length)
    if any(v is None for v in (control, below, lower)):
        return None
    num = max(3, samples // 3)
    gap = max(4, int(samples * .025))
    def corr(z, lag):
        x, y = z[:-lag], z[lag:]
        x, y = x - x.mean(), y - y.mean()
        norm = np.linalg.norm(x)*np.linalg.norm(y)
        return float(x @ y/norm) if norm > 1e-8 else 0.

    offsets = range(max(4,int(.012*samples)), min(num//3,int(.065*samples))+1)
    fit = [corr(below[:num-gap], lag) for lag in offsets]
    peak_indices = [i for i in range(1,len(fit)-1)
                    if fit[i]>fit[i-1] and fit[i]>=fit[i+1]]
    if not peak_indices:
        return None
    best = max(peak_indices,key=lambda i:fit[i])
    lag = offsets[best]
    held = corr(below[num+gap:], lag)
    independent = corr(lower[num+gap:], lag)
    against = corr(control[num+gap:], lag)
    return {"period_px": round(.93 * lag * length / (samples-1),2),
            "fit_correlation": round(fit[best],3),
            "holdout_correlation": round(held,3),
            "lower_strip_correlation": round(independent,3),
            "above_control_correlation": round(against,3),
            "picket_candidate": bool(fit[best] >= .26 and held >= .27 and independent >= .22
                                     and min(held,independent)-against >= .23)}


def run_automatic(bench=BENCH):
    """Read only pinned input pixels and their hashes; no per-view seeds or owner data."""
    import cv2

    parse = json.loads((bench / "manifest.json").read_text(encoding="utf-8"))
    results = {}
    for entry in parse["photos"]:
        idx = entry["photo_index"]
        path = bench / f"{idx:02d}-original.jpg"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError("Photograph does not match the pinned original.")
        pixels = cv2.imread(str(path))
        if pixels is None:
            raise ValueError("Pinned photograph is not decodable.")
        results[str(idx)] = {"photo_sha256": digest, "size_wh": list(pixels.shape[:2][::-1]),
                             "candidates": detect_exterior_cues(pixels)}
    signals = {
        "utility_pole": ("upright_shaft", "utility_pole_or_pipe", "vertical_candidate", "paired_shaft_edges"),
        "curb": ("foreground_edge", "curb_or_paving_seam", "foreground_edge", "parallel_edges"),
        "paint_band": ("base_band_edge", "paint_or_material_transition", "color_edge", "paired_band_edges"),
        "terrain": ("foreground_edge", "curb_or_paving_seam", "foreground_edge", "paired_foreground_edges"),
        "gutter": ("roof_edge", "gutter_or_fascia", "eave_line", "paired_roof_edges"),
        "construction": ("structure_edge", "terrace_edge_or_parapet", "linear_edge", "paired_structure_edges"),
    }
    observations, signal_views = {}, {}
    for family, (role, pair, single_key, pair_key) in signals.items():
        a = [idx for idx, view in results.items()
             if any(item["locally_supported"] for item in view["candidates"][role])]
        b = [idx for idx, view in results.items() if view["candidates"]["parallel_pairs"][pair]]
        observations[family] = {single_key: True if a else None, pair_key: True if b else None}
        signal_views[family] = {single_key: a, pair_key: b}
    repeat_views = [idx for idx, view in results.items()
                    if any((p["crossbar_probe"] or {}).get("repeat_candidate")
                           for p in view["candidates"]["parallel_pairs"]["utility_pole_or_pipe"])]
    observations["utility_pole"]["repeated_internal_contrast"] = True if repeat_views else None
    signal_views["utility_pole"]["repeated_internal_contrast"] = repeat_views
    picket_views = [idx for idx, view in results.items()
                    if any((p.get("picket_probe") or {}).get("picket_candidate")
                           for p in view["candidates"]["structure_edge"])]
    observations["construction"]["repeated_pickets_below_edge"] = True if picket_views else None
    signal_views["construction"]["repeated_pickets_below_edge"] = picket_views
    junction_views = [idx for idx, view in results.items() if view["candidates"]["roof_upright_junctions"]]
    observations["gutter"]["roof_upright_candidate"] = True if junction_views else None
    signal_views["gutter"]["roof_upright_candidate"] = junction_views
    return {"schema": "boldungo.exterior-cue-discovery.v1", "source": "image_only_annotation_free_candidates",
            "opencv_version": cv2.__version__, "views": results, "observations": observations,
            "signal_views": signal_views,
            "limits": ["Automatic tracks and pairs are visual proposals, not object identifications.",
                       "Pixel holdouts validate local contrast only and overlap in the same image is not independent.",
                       "No object class, material, cross-view identity, metric relationship or dimensions promoted."]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--automatic", action="store_true", help="Search all views without manually seeded tracks.")
    args = parser.parse_args()
    payload = json.dumps(run_automatic() if args.automatic else run(), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
