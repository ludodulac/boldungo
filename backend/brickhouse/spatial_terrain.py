"""Compete local grade hypotheses without confusing raster slopes for gravity.

All distances are in the input coherent scene's relative units. A distinct
validation group is a caller assertion about independent reconstruction
provenance, not something inferred from different photo/camera names.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import atan, degrees, isfinite

import numpy as np


_ROLE_USE = {
    "surface": "candidate ground xyz; exclude non-ground before fitting",
    "curb": "boundary cue; top and bottom must not be conflated",
    "sidewalk": "local surface cue; may differ from adjoining ground",
    "threshold": "access level cue; not necessarily at the ground",
    "paint": "facade datum cue only if its geometry is corroborated",
    "plinth": "terrain contact cue only where interface is visible",
    "pole": "vertical direction cue; not a height or gravity guarantee",
}
_ALLOWED_SOURCES = {"photo_multiview", "public_multiview", "synthetic"}
_GRADE_ROLES = {"surface", "sidewalk"}


@dataclass(frozen=True)
class GroundSample:
    xyz: tuple[float, float, float] | None
    view: str
    source: str = "photo_multiview"
    role: str = "surface"
    evidence_group: str = ""
    cue_id: str = ""
    photographs: tuple[str, ...] = ()


def _basis(up, reference):
    up = np.array(up, dtype=float, copy=True)
    if up.shape != (3,) or not np.isfinite(up).all() or np.linalg.norm(up) < 1e-10:
        raise ValueError("up must be a nonzero finite 3-vector")
    up /= np.linalg.norm(up)
    ref = np.asarray(reference if reference is not None else (1., 0., 0.), float)
    if ref.shape != (3,) or not np.isfinite(ref).all():
        raise ValueError("reference_axis must be a finite 3-vector")
    x = ref - (ref @ up) * up
    if np.linalg.norm(x) < 1e-8:
        if reference is not None:
            raise ValueError("reference_axis cannot parallel up")
        ref = np.array([0., 1., 0.])
        x = ref - (ref @ up) * up
    x /= np.linalg.norm(x)
    return np.array([x, np.cross(up, x), up])


def _design(xy):
    return np.column_stack((np.ones(len(xy)), xy))


def _coefs(a, z, tolerance):
    if np.linalg.matrix_rank(a) != a.shape[1]:
        return None
    beta = np.linalg.lstsq(a, z, rcond=None)[0]
    for _ in range(6):
        w = np.sqrt(np.minimum(1., tolerance / np.maximum(np.abs(z - a @ beta), 1e-12)))
        beta = np.linalg.lstsq(a * w[:, None], z * w, rcond=None)[0]
    return beta


def _groups_error(xyz, samples, predict):
    if not len(xyz):
        return None, {}
    error = np.abs(xyz[:, 2] - predict(xyz[:, :2]))
    values = {}
    for sample, value in zip(samples, error, strict=True):
        values.setdefault(sample.evidence_group or "untracked", []).append(float(value))
    by_group = {k: {"count": len(v), "median": float(np.median(v)), "p90": float(np.quantile(v, .9))}
                for k, v in values.items()}
    return float(np.mean([x["median"] for x in by_group.values()])), by_group


def _candidate(name, a, xyz, tolerance, *, axis=None, cut=None):
    e = 0 if axis is None else 1
    beta = _coefs(a, xyz[:, 2], tolerance)
    if beta is None:
        return None
    dev = np.abs(xyz[:, 2] - a @ beta)
    return {
        "kind": name, "coefficients": beta.tolist(), "cut_axis": axis, "cut": cut,
        "parameter_count": len(beta) + e, "fit_median": float(np.median(dev)),
        "fit_objective": float(np.median(dev) + .25*np.quantile(dev, .9) + .22*tolerance*(len(beta) + e)),
    }


def _predict(h, xy):
    beta = np.asarray(h["coefficients"])
    if h["kind"] == "level":
        return np.full(len(xy), beta[0])
    a = _design(xy)
    axis, cut = h["cut_axis"], h["cut"]
    if h["kind"] == "broken_grade":
        a = np.column_stack((a, np.maximum(0., xy[:, axis] - cut)))
    elif h["kind"] == "terraced":
        a = np.column_stack((a, xy[:, axis] >= cut))
    return a @ beta


def grade_height(hypothesis, x, y):
    """Height in the level-aligned frame, within the observed footprint only.

    The caller must enforce object/coverage masks; the envelope is not a
    license to fill holes, cross a wall, or extrapolate unseen terrain.
    """
    return float(_predict(hypothesis, np.array([[x, y]], float))[0])


def _summarize_model(h, uncertainty):
    slope = np.array(h["coefficients"][1:3])
    if not len(slope):
        slope = np.zeros(2)
    slopes = [slope]
    if h["kind"] == "broken_grade":
        second = slope.copy()
        second[h["cut_axis"]] += h["coefficients"][3]
        slopes.append(second)
    h["grade_angles_deg"] = [degrees(atan(float(np.linalg.norm(s)))) for s in slopes]
    h["gravity_uncertainty_deg"] = uncertainty
    h["absolute_slope_supported"] = None if uncertainty is None else [
        angle > uncertainty for angle in h["grade_angles_deg"]
    ]
    if h["kind"] == "terraced":
        h["height_jump_relative"] = h["coefficients"][3]


def investigate_terrain(fit, reserve, *, up=(0, 0, 1), up_error_deg=None,
                        reference_axis=None, tolerance=.015):
    """Fit on fit points only; evaluate already-frozen hypotheses on reserve.

    Relative hypotheses do not claim a metric scale or a continuous/safe
    walking surface. `up_error_deg` bounds external frame error if known, not
    the model-fit error. Raw photo features can enter as role-tagged cues with
    xyz=None. They are never used as height samples. Pass unique physical IDs
    when possible so that an identical point cannot leak into the reserve.
    """
    if not (isfinite(tolerance) and tolerance > 0):
        raise ValueError("tolerance must be finite and positive")
    if up_error_deg is not None and not (isfinite(up_error_deg) and 0 <= up_error_deg < 90):
        raise ValueError("up_error_deg must be in [0,90)")
    frame = _basis(up, reference_axis)
    context = []
    rejected = {"owner_or_untrusted": 0, "missing_or_invalid_xyz": 0, "context_only": 0, "repeated_or_leaked": 0}
    seen_ids, seen_xyz = set(), set()

    def screen(samples):
        # Dedup exact coordinates and IDs, including those
        # shared across fit/reserve (a purported holdout cannot re-score them).
        xyz, accepted = [], []
        for sample in samples:
            if sample.source not in _ALLOWED_SOURCES:
                rejected["owner_or_untrusted"] += 1
                continue
            if sample.role not in _GRADE_ROLES:
                context.append({"role": sample.role, "view": sample.view, "usage": _ROLE_USE.get(
                    sample.role, "unclassified context cue")})
                rejected["context_only"] += 1
                continue
            p = np.asarray(sample.xyz, float)
            if p.shape != (3,) or not np.isfinite(p).all():
                rejected["missing_or_invalid_xyz"] += 1
                continue
            key = tuple(p)
            if (sample.cue_id and sample.cue_id in seen_ids) or key in seen_xyz:
                rejected["repeated_or_leaked"] += 1
                continue
            if sample.cue_id:
                seen_ids.add(sample.cue_id)
            seen_xyz.add(key)
            accepted.append(sample)
            xyz.append(p @ frame.T)
        return np.asarray(xyz, float).reshape(-1, 3), accepted

    xyz, train = screen(fit)
    held_xyz, held = screen(reserve)
    train_groups = {s.evidence_group for s in train if s.evidence_group}
    def photos(sample):
        return set(sample.photographs or ((sample.view,) if sample.view else ()))

    fit_views = set().union(*(photos(t) for t in train))
    synthetic_only = all(t.source == "synthetic" for t in train)
    real_only = all(t.source != "synthetic" for t in train)
    tracked_fit = bool((real_only or synthetic_only) and train_groups and fit_views
                       and all(t.evidence_group and photos(t) for t in train))
    independent = np.array([
        bool(tracked_fit and s.evidence_group and s.evidence_group not in train_groups
             and photos(s) and not (photos(s) & fit_views)
             and (s.source == "synthetic") == synthetic_only)
        for s in held
    ], bool)
    report = {
        "status": "insufficient_ground",
        "metric_validated": False, "terrain_extent_certified": False,
        "frame": frame.tolist(), "up_uncertainty_deg": up_error_deg, "tolerance": tolerance,
        "fit_points": len(train), "reserve_points": len(held), "independent_reserve_points": int(independent.sum()),
        "rejected": rejected, "context_cues": context, "hypotheses": [], "selected": None,
        "extent_xy": None,
    }
    if len(train) < 6:
        return report
    xy = xyz[:, :2]
    base = _design(xy)
    if np.linalg.matrix_rank(base) < 3:
        report["status"] = "degenerate_ground_coverage"
        return report
    report["extent_xy"] = [xy.min(axis=0).tolist(), xy.max(axis=0).tolist()]
    simple = [_candidate("level", base[:, :1], xyz, tolerance), _candidate("plane", base, xyz, tolerance)]
    complex_candidates = {}
    for axis in (0, 1):
        for cut in np.unique(np.quantile(xy[:, axis], [.20, .30, .40, .50, .60, .70, .80])):
            lower = xy[:, axis] < cut
            # A cut needs two spatially supported panels; one outlier or line
            # cannot create a step.
            if min(int(lower.sum()), int((~lower).sum())) < 5:
                continue
            if min(np.linalg.matrix_rank(base[lower]), np.linalg.matrix_rank(base[~lower])) < 3:
                continue
            for kind, term in [("broken_grade", np.maximum(0., xy[:, axis] - cut)), ("terraced", ~lower)]:
                h = _candidate(kind, np.column_stack((base, term)), xyz, tolerance, axis=axis, cut=float(cut))
                if h and (kind not in complex_candidates or h["fit_objective"] < complex_candidates[kind]["fit_objective"]):
                    h["fit_side_support"] = [int(lower.sum()), int((~lower).sum())]
                    complex_candidates[kind] = h
    candidates = sorted(simple + list(complex_candidates.values()), key=lambda h: h["fit_objective"])
    chosen, baseline = candidates[0], min(simple, key=lambda h: h["fit_objective"])
    for h in candidates:
        _summarize_model(h, up_error_deg)
        predict = lambda xy, h=h: _predict(h, xy)
        h["reserve_group_median"], h["reserve_by_group"] = _groups_error(held_xyz, held, predict)
        indep_samples = [s for s, ok in zip(held, independent, strict=True) if ok]
        h["independent_group_median"], h["independent_by_group"] = _groups_error(
            held_xyz[independent], indep_samples, predict)
        if h["cut_axis"] is not None:
            sides = held_xyz[independent, h["cut_axis"]] < h["cut"]
            h["independent_side_support"] = [int(sides.sum()), int((~sides).sum())]
    n = report["independent_reserve_points"]
    if chosen["cut_axis"] is not None:
        gain = (baseline["independent_group_median"] - chosen["independent_group_median"]) if n else 0
        both_sides = min(chosen["independent_side_support"]) >= 3
        stable_groups = all(v["p90"] <= baseline["independent_by_group"][k]["p90"] + tolerance
                            for k, v in chosen["independent_by_group"].items())
        aligned = chosen["independent_group_median"] is not None and chosen["independent_group_median"] <= tolerance
        if n >= 6 and both_sides and stable_groups and aligned and gain > tolerance * .5:
            report["status"] = "independent_relative_discontinuity_candidate"
        else:
            report["status"] = "surface_break_unconfirmed"
            chosen = baseline
    else:
        consistent = (n >= 6 and chosen["independent_group_median"] is not None
                      and chosen["independent_group_median"] <= tolerance
                      and all(v["p90"] <= 2 * tolerance for v in chosen["independent_by_group"].values()))
        report["status"] = "independent_relative_surface_candidate" if consistent else "provisional_relative_surface"
    report["selected"] = chosen["kind"]
    report["hypotheses"] = candidates
    return report


def review_raster_cue(start, end, role, *, horizontal_vanishing_points=(),
                      vertical_vanishing_point=None, angle_tol_deg=4.):
    """Challenge visual slant with projective direction witnesses, never z values.

    Coordinates and homogeneous vanishing points must share a pixel frame;
    w=0 represents a direction at infinity. A mismatched curb could be a
    grade, a different horizontal heading, a curved edge or a bad hypothesis.
    A matching cue does not certify its 3D direction or the ground under it.
    """
    if not (isfinite(angle_tol_deg) and 0 < angle_tol_deg < 90):
        raise ValueError("angle_tol_deg must be between zero and 90")
    a, b = np.asarray(start, float), np.asarray(end, float)
    if a.shape != (2,) or b.shape != (2,) or not np.isfinite([a, b]).all():
        raise ValueError("cue endpoints must be finite xy pairs")
    d = b - a
    length = float(np.linalg.norm(d))
    if length <= 1e-10:
        raise ValueError("cue endpoints must differ")
    d /= length
    mid = (a + b) / 2
    vanishing_points = ([vertical_vanishing_point] if role == "pole" and vertical_vanishing_point is not None
                        else [] if role == "pole" else horizontal_vanishing_points)
    angles = []
    for vanishing in vanishing_points:
        p = np.asarray(vanishing, float)
        if p.shape != (3,) or not np.isfinite(p).all() or np.linalg.norm(p) <= 1e-10:
            raise ValueError("vanishing points must be finite homogeneous 3-vectors")
        witness = p[:2] - p[2] * mid
        norm = float(np.linalg.norm(witness))
        if norm <= 1e-10:
            continue
        angle = degrees(float(np.arccos(np.clip(abs(float(d @ witness)) / norm, 0, 1))))
        angles.append(angle)
    nearest = min(angles) if angles else None
    status = ("unconstrained" if nearest is None else
              "compatible_with_projection" if nearest <= angle_tol_deg else "direction_requires_review")
    return {"role": role, "status": status, "closest_angle_deg": nearest, "grade_inferred": False,
            "usage": _ROLE_USE.get(role, "unclassified context cue")}


def classify_raster_ground_edges(lines, semantic):
    """Offer curb, plinth, threshold and upright pole hypotheses from ADE20K.

    Adjacent semantic support is a proposal, not detection truth. A paint
    boundary on uniform wall labels is deliberately not identified by color.
    The returned endpoints can be challenged with `review_raster_cue`.
    """
    lines = np.asarray(lines, float)
    sem = np.asarray(semantic)
    if lines.size == 0:
        return []
    if lines.ndim != 3 or lines.shape[1:] != (2, 2) or not np.isfinite(lines).all():
        raise ValueError("lines must be finite Nx2x2 pixel endpoints")
    if sem.ndim != 2 or min(sem.shape) < 16 or not np.issubdtype(sem.dtype, np.integer):
        raise ValueError("expected integer ADE20K map in the line coordinates")
    ground = [6, 9, 11, 13, 46, 52, 91, 94]
    building = [0, 1, 25]
    opening = [14, 58]
    poles = [87, 93]
    height, width = sem.shape
    delta = max(3, .007 * min(height, width))
    proposed = []
    for line in lines:
        a, b = line
        d = b - a
        length = np.linalg.norm(d)
        if length < 2 * delta:
            continue
        uv = a + np.linspace(.10, .90, 15)[:, None] * d
        normal = delta * np.array([-d[1], d[0]]) / length
        loc = np.rint(np.stack((uv + normal, uv - normal, uv))).astype(int)
        valid = (((loc >= 0) & (loc < (width, height))).all(axis=(0, 2)))
        if valid.sum() < 12:
            continue
        sample = loc[:, valid]
        left, right, center = sem[sample[..., 1], sample[..., 0]]

        def transitions(xs, ys):
            return ((np.isin(left, xs) & np.isin(right, ys)) |
                    (np.isin(right, xs) & np.isin(left, ys)))

        options = {
            "curb": transitions([6], [11, 9, 13, 52]),
            "plinth": transitions(building, ground),
            "threshold": transitions(opening, ground),
        } if abs(d[1]) < .75*length else {
            "pole": np.isin(center, poles) | np.isin(left, poles) | np.isin(right, poles)
        }
        role, support = max(((k, float(v.mean())) for k, v in options.items()), key=lambda pair: pair[1])
        if support >= .60:
            proposed.append({"role": role, "endpoints": line.tolist(), "segmentation_agreement": support,
                             "tilt_deg_in_raster": degrees(atan(abs(float(d[1])) / max(abs(float(d[0])), 1e-12))),
                             "observed_height": None,
                             "usage": _ROLE_USE[role]})
    return proposed
