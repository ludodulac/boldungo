"""Finite intersections for architecture-only plan/section inspection."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from brickhouse.render_inspection import MeshObject, Point


@dataclass(frozen=True)
class CutEdge:
    object_id: str
    rgb: tuple[int, int, int]
    a: Point
    b: Point


def section_edges(
    meshes: Iterable[MeshObject], *, axis: int, level: float, tolerance: float = 1e-8
) -> tuple[CutEdge, ...]:
    """Intersect the input mesh with a world-axis plane, not its bounding boxes.

    Coplanar faces are skipped (they do not bound a transverse cut).
    No cavities are filled: openings and gaps are actual absences of edges.
    """
    if axis not in (0, 1, 2) or not isfinite(level) or not 0 < tolerance <= 1e-3:
        raise ValueError("Invalid section plane")
    result = []
    for mesh in meshes:
        found = set()
        for face in mesh.triangles:
            dist = tuple(p[axis]-level for p in face)
            if not all(map(isfinite, dist)):
                raise ValueError("Non-finite mesh")
            if all(abs(v) <= tolerance for v in dist):
                continue
            hits = set()
            for i, j in ((0, 1), (1, 2), (2, 0)):
                a, b = face[i], face[j]
                da, db = dist[i], dist[j]
                if abs(da) <= tolerance:
                    hits.add(tuple(level if k == axis else float(x) for k, x in enumerate(a)))
                if da < -tolerance and db > tolerance or da > tolerance and db < -tolerance:
                    # Order endpoints lexically so adjacent faces interpolate identically.
                    if tuple(a) > tuple(b):
                        a, b, da, db = b, a, db, da
                    t = da/(da-db)
                    hits.add(tuple(level if k == axis else float(a[k]+t*(b[k]-a[k]))
                                   for k in range(3)))
            if len(hits) == 2:
                p, q = sorted(hits)
                if sum((a-b)**2 for a, b in zip(p, q, strict=True)) > tolerance**2:
                    found.add((p, q))
        result.extend(CutEdge(mesh.object_id, mesh.rgb, a, b) for a, b in sorted(found))
    return tuple(result)
