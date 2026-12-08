"""Local facade panels and provisional architectural assembly.

Coordinates in each elevation are dimensionless until mounted in a common
architectural frame. A geometric view link is not a semantic/assembly link.
No view or annotator is required to cover the whole building.
"""
from dataclasses import dataclass
from math import isfinite
from statistics import median

import numpy as np


def _quad(corners):
    q = np.asarray(corners, dtype=float)
    if q.shape != (4, 2) or not np.isfinite(q).all():
        raise ValueError("four finite ordered facade corners required")
    e = np.roll(q, -1, axis=0) - q
    a = e[:, 0] * np.roll(e[:, 1], -1) - e[:, 1] * np.roll(e[:, 0], -1)
    if not (np.all(a > 1e-8) or np.all(a < -1e-8)):
        raise ValueError("facade quadrilateral must be convex and nondegenerate")
    return q


def rectify(corners, pixels):
    """Map TL,TR,BR,BL to x=[0,1], z=[1,0]; no metric aspect inferred."""
    src = _quad(corners)
    rows, rhs = [], []
    for (x, y), (u, z) in zip(src, ((0, 1), (1, 1), (1, 0), (0, 0))):
        rows.extend(([x, y, 1, 0, 0, 0, -u*x, -u*y], [0, 0, 0, x, y, 1, -z*x, -z*y]))
        rhs.extend((u, z))
    p = np.asarray(pixels, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2 or not np.isfinite(p).all():
        raise ValueError("finite image points required")
    t = np.append(np.linalg.solve(rows, rhs), 1).reshape(3, 3)
    h = np.column_stack((p, np.ones(len(p)))) @ t.T
    if np.any(np.abs(h[:, 2]) < 1e-8):
        raise ValueError("point lies on rectification horizon")
    return h[:, :2] / h[:, 2:]


def plane_aspect(corners, normal, intrinsic):
    """Ratio from ray intersections, assuming coplanarity and one local normal.

    All returned lengths are up to a shared scalar even if the backend predicts
    metric depth. Validate the candidate against other observations before use.
    """
    q = _quad(corners)
    K = np.asarray(intrinsic, dtype=float)
    n = np.asarray(normal, dtype=float)
    if K.shape != (3, 3) or n.shape != (3,) or not np.isfinite(K).all() or not np.isfinite(n).all():
        raise ValueError("invalid camera or plane")
    l = np.linalg.norm(n)
    if l < 1e-8 or abs(np.linalg.det(K)) < 1e-8:
        raise ValueError("degenerate camera or plane")
    rays = np.column_stack((q, np.ones(4))) @ np.linalg.inv(K).T
    denom = rays @ (n / l)
    if np.any(np.abs(denom) < .02) or np.min(denom)*np.max(denom) <= 0:
        raise ValueError("plane passes through facade ray horizon")
    pts = rays / denom[:, None]
    e = np.roll(pts, -1, axis=0) - pts
    lengths = np.linalg.norm(e, axis=1)
    unit = e / lengths[:, None]
    aspect = float((lengths[0]+lengths[2])/(lengths[1]+lengths[3]))
    parallel = float(max(1+unit[0]@unit[2], 1+unit[1]@unit[3]))
    orthogonal = float(max(abs(unit[i] @ unit[(i+1) % 4]) for i in range(4)))
    imbalance = float(max(abs(lengths[i]-lengths[i+2])/max(lengths[i], lengths[i+2]) for i in range(2)))
    return {"aspect": aspect, "rectangular": parallel < .03 and orthogonal < .23 and imbalance < .25,
            "opposite_direction_error": parallel, "right_angle_error": orthogonal,
            "opposite_span_difference": imbalance, "metric": False}


@dataclass(frozen=True)
class ViewLink:
    a: str
    b: str
    held_matches: int
    coverage: tuple[float, float]
    independent_pose: bool
    source: str


def view_islands(views, links):
    """Make disjoint groups; unaudited correspondences cannot join groups."""
    groups = {v: {v} for v in views}
    accepted, candidates = [], []
    for link in links:
        if link.a not in groups or link.b not in groups or link.a == link.b:
            raise ValueError("unknown or repeated view")
        good = (len(link.coverage) == 2 and
                all(isfinite(x) and .06 <= x <= 1 for x in link.coverage) and
                link.held_matches >= 20 and link.independent_pose)
        if not good:
            candidates.append(link)
            continue
        union = groups[link.a] | groups[link.b]
        for v in union:
            groups[v] = union
        accepted.append(link)
    return (tuple(sorted({tuple(sorted(g)) for g in groups.values()})), accepted, candidates)


@dataclass(frozen=True)
class Span:
    family: str
    ratio: float
    low: float
    high: float
    source: str

    def __post_init__(self):
        if not (self.family and self.source and all(isfinite(i) for i in (self.low, self.ratio, self.high))
                and 0 < self.low <= self.ratio <= self.high):
            raise ValueError("invalid span interval")


def span_variants(estimates):
    """Preserve disagreement; correlated model outputs cast one family vote.

    Bounds are sensitivity ranges, not probability intervals.
    """
    by_family = {}
    for value in estimates:
        by_family.setdefault(value.family, []).append(value)
    if not by_family:
        raise ValueError("no span evidence")
    centers = [median(v.ratio for v in family) for family in by_family.values()]
    ranges = [(min(v.low for v in family), max(v.high for v in family)) for family in by_family.values()]
    lo, hi = max(r[0] for r in ranges), min(r[1] for r in ranges)
    conflict = lo > hi
    center = median(centers) if conflict else min(hi, max(lo, median(centers)))
    return {"central": center, "alternatives": sorted(set(centers + [center])),
            "shared_interval": None if conflict else (lo, hi), "conflict": conflict,
            "families": len(centers), "metric": False}


def mount_rectangular(spans, height):
    """Explicit orthogonal family with a shared eave datum, not a photo solve.

    Observed local width and the actual mounted width are both exported. The
    fourth panel closes the model but remains assumed if no photo supports it.
    """
    if not isfinite(height) or height <= 0 or set(spans) - {"front", "side", "garden", "closure"}:
        raise ValueError("invalid shell")
    front = spans.get("front", ())
    long = tuple(spans.get("side", ())) + tuple(spans.get("garden", ()))
    widths = {k: span_variants(v) for k, v in (("depth", front), ("length", long))}
    length, depth = (widths[k]["central"]*height for k in ("length", "depth"))
    panels = {"front": ((length,0), (length,depth)), "side": ((length,depth), (0,depth)),
              "closure": ((0,depth), (0,0)), "garden": ((0,0), (length,0))}
    residuals = {k: [(np.linalg.norm(np.subtract(*panels[k]))/height / m.ratio)-1 for m in evidence]
                 for k, evidence in spans.items()}
    return {"length": length, "depth": depth, "eave": height, "panels": panels, "span_evidence": widths,
            "relative_adjustments": residuals, "closure_status": "assumed" if "closure" not in spans else "inferred",
            "metric": False}
