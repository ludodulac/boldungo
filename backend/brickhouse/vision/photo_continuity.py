"""Conservative inference from identified photo traces; no image semantics or plans.

Coordinates rectified on one surface are dimensionless. A role assigned by an
observer cannot be promoted to automatic recognition by measuring its trace.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite
from statistics import median


def project(point, h):
    """Apply a supplied same-plane projective map (no transfer across depth)."""
    x, y = point
    u, v, w = (a*x + b*y + c for a, b, c in h)
    if abs(w) < 1e-10:
        raise ValueError("point at infinity")
    return u/w, v/w


@dataclass(frozen=True)
class Trace:
    view: str
    frame: str
    points: tuple[tuple[float, float], tuple[float, float]]
    visible: bool = True

    def __post_init__(self):
        if not self.view or not self.frame or len(self.points) != 2 or any(
            len(p) != 2 or not all(isfinite(x) for x in p) for p in self.points
        ):
            raise ValueError("trace needs an identified view, frame and finite segment")
        if self.points[0] == self.points[1]:
            raise ValueError("zero-length trace")


def continuity(first, second, *, axis=1, sigma=2.0, shared_depth=False):
    """Test local alignment of two segments already in a comparable frame.

    Depth correspondence must be supported independently; passing distances
    is not proof of structural support or glass-door accessibility.
    """
    if axis not in (0, 1) or not isfinite(sigma) or sigma <= 0:
        raise ValueError("invalid measurement axis or tolerance")
    if (not first.visible or not second.visible or first.view != second.view
            or first.frame != second.frame or not shared_depth):
        return {"state": "unknown", "gap": None}
    p, q = sorted(first.points), sorted(second.points)
    pairs = sorted((hypot(a[0]-b[0], a[1]-b[1]), a, b) for a in p for b in q)
    distance, a, b = pairs[0]
    if distance > 4*sigma:
        return {"state":"unknown","gap":None}
    gap = abs(a[axis]-b[axis])
    return {"state": "compatible" if gap <= sigma else "separated", "gap": gap}


def repeated_offsets(segments, *, tangent, gravity, min_count=3, tolerance=.22):
    """Recover a run of repeated edges and signed rises in a common frame.

    Orient tangent along the candidate path and gravity upwards. Nonuniform
    traces indicate an unresolved example, not alternative invented treads.
    """
    if min_count < 3 or not 0 <= tolerance < 1:
        raise ValueError("invalid minimum count or tolerance")
    if (abs(hypot(*tangent)-1) > 1e-5 or abs(hypot(*gravity)-1) > 1e-5
            or abs(sum(x*y for x,y in zip(tangent,gravity))) > 1e-5):
        raise ValueError("directions must form an orthonormal image or rectified frame")
    if len(segments) < min_count or len({(s.view, s.frame) for s in segments}) != 1 or any(not s.visible for s in segments):
        return {"state":"unknown"}
    mids = [tuple((a+b)/2 for a,b in zip(*s.points)) for s in segments]
    dots = lambda p, d: sum(x*y for x,y in zip(p,d))
    v = sorted((dots(p,tangent),dots(p,gravity)) for p in mids)
    step = [(x1-x0,z1-z0) for (x0,z0),(x1,z1) in zip(v,v[1:])]
    dx, dz = (median(xs) for xs in zip(*step))
    if dx <= 0 or dz == 0 or any(abs(x-dx)>dx*tolerance or abs(z-dz)>abs(dz)*tolerance for x,z in step):
        return {"state":"unknown"}
    return {"state":"consistent", "count_visible_edges":len(v), "offset":dx, "rise":dz}


def scale_intersection(references):
    """Intersect one uncertainty range per independent architectural family.

    Multiple lengths of the same family never manufacture agreement. Neither
    pixels nor an unverified cross-plane projection may vote for scale.
    """
    families = {}
    for family, length, low, high, verified in references:
        if not family or not all(isfinite(x) for x in (length,low,high)) or not 0 < low <= high or length <= 0:
            raise ValueError("invalid length interval")
        if verified:
            families.setdefault(family, []).append((low/length, high/length))
    intervals = {k:(min(x[0] for x in v), max(x[1] for x in v)) for k,v in sorted(families.items())}
    if len(intervals) < 2:
        return {"state":"insufficient_families", "families":intervals, "interval":None}
    lo, hi = max(v[0] for v in intervals.values()), min(v[1] for v in intervals.values())
    return {"state":"conditional" if lo<=hi else "conflict", "families":intervals,
            "interval":(lo,hi) if lo<=hi else None}


def roof_fit(stations, *, tolerance=.06):
    """Compare one continuous face-plane slope to a change of slope.

    Each pair of samples is a transverse section in a common rectified scale.
    Never compare raw apparent roof slopes seen by different cameras.
    """
    if len(stations) < 2 or any(not s.get("registered", False) for s in stations):
        return {"state":"unknown"}
    slopes = []
    for s in stations:
        if not all(isfinite(s[n]) for n in ("run","fall")) or s["run"] <= 0 or s["fall"] < 0:
            raise ValueError("invalid roof section")
        slopes.append(s["fall"] / s["run"])
    return {"state":"compatible" if max(slopes)-min(slopes) <= tolerance else "different",
            "slopes":slopes}
