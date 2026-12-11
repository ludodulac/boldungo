"""Compare the vertical ordering and relative heights of named section surfaces.

This module consumes human- or sensor-identified witnesses, not architectural
drawings. It computes height by intersecting the actual finite model faces at
an interior XY sample, reports occlusions/ambiguities, and cannot certify depth
or scale from a single cross section.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable


@dataclass(frozen=True)
class LevelWitness:
    name: str
    x: float
    y: float
    prefixes: tuple[str, ...]


def top_at(meshes: Iterable[dict], witness: LevelWitness) -> float | None:
    """Highest vertical intersection of only the named surfaces, if present."""
    if not witness.prefixes or not all(isfinite(a) for a in (witness.x, witness.y)):
        raise ValueError("invalid level witness")
    hits = []
    x, y = witness.x, witness.y
    for m in meshes:
        if not any(m["id"] == p or m["id"].startswith(p + "-") for p in witness.prefixes):
            continue
        for face in m["faces"]:
            vertices = [m["vertices"][i] for i in face]
            # Floor/deck/roof faces must be supplied as convex polygons or triangles.
            for b, c in zip(vertices[1:], vertices[2:]):
                a = vertices[0]
                u = (b[0]-a[0], b[1]-a[1])
                v = (c[0]-a[0], c[1]-a[1])
                q = (x-a[0], y-a[1])
                det = u[0]*v[1]-v[0]*u[1]
                if abs(det) < 1e-10:
                    continue
                s = (q[0]*v[1]-q[1]*v[0])/det
                t = (u[0]*q[1]-u[1]*q[0])/det
                if s >= -1e-9 and t >= -1e-9 and s+t <= 1+1e-9:
                    hits.append(a[2] + s*(b[2]-a[2]) + t*(c[2]-a[2]))
    return max(hits) if hits else None


def compare_level_differences(measured: dict[str, float | None],
                              reference: dict[str, float | None],
                              pairs: Iterable[tuple[str, str]],
                              *, measured_span: float, reference_span: float,
                              relative_tolerance: float = .012) -> list[dict]:
    """Report differences in an independently selected, nonzero scale span.

    Missing or occluded witnesses cannot vote. Near-zero differences are
    compared as levels, not as evidence of a rise in either direction.
    """
    if not all(isfinite(q) and q > 0 for q in (measured_span, reference_span, relative_tolerance)):
        raise ValueError("nonpositive or invalid scale/tolerance")
    def sign(z: float) -> int:
        return int(z > relative_tolerance) - int(z < -relative_tolerance)
    out = []
    for a,b in pairs:
        ma,mb,ra,rb = (measured.get(a), measured.get(b), reference.get(a), reference.get(b))
        row = dict(first=a, second=b, status="unknown", model_delta=None, reference_delta=None)
        if all(v is not None and isfinite(v) for v in (ma,mb,ra,rb)):
            m, r = (mb-ma)/measured_span, (rb-ra)/reference_span
            status = ("compatible" if abs(m-r) <= relative_tolerance else
                      "different-order" if sign(m) != sign(r) else "different-height")
            row.update(status=status, model_delta=m, reference_delta=r)
        out.append(row)
    return out
