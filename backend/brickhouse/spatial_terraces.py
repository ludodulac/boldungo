"""Plan and sectional diagnostics for one or more provisional terrace footprints.

Inputs are *hypotheses in one scene frame*, not measurements nor declarations
of load-bearing capacity. Coordinates use a horizontal XY plane and vertical Z.
Inventory flags are deliberately false by default: unseen is not missing.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite
from typing import TypeAlias

XY: TypeAlias = tuple[float, float]
Interval: TypeAlias = tuple[float, float]


@dataclass(frozen=True)
class Deck:
    id: str
    polygon: tuple[XY, ...]
    z: float  # finished surface
    thickness: float
    material: str | None = None
    access_edges: tuple[int, ...] = ()  # explicitly designated non-railed edges


@dataclass(frozen=True)
class Support:
    id: str
    xy: XY  # axis of vertical support; not an entire bearing footprint
    top_z: float


@dataclass(frozen=True)
class WallContact:
    id: str
    a: XY
    b: XY
    z_min: float
    z_max: float
    acts_as_barrier: bool = False  # independently supplied hypothesis


@dataclass(frozen=True)
class Rail:
    id: str
    a: XY
    b: XY
    z: float  # base level, rather than top of handrail


@dataclass(frozen=True)
class UndersideProbe:
    id: str
    xy: XY
    ground_z: float | None
    obstruction_top_z: float | None = None  # top of ground-connected solid fill only
    obstructions_complete: bool = False


def _sub(a: XY, b: XY) -> XY:
    return a[0] - b[0], a[1] - b[1]


def _cross(a: XY, b: XY) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _dot(a: XY, b: XY) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _edges(poly: tuple[XY, ...]) -> tuple[tuple[XY, XY], ...]:
    return tuple(zip(poly, poly[1:] + poly[:1]))


def _validate_tolerance(tolerance: float) -> None:
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance must be finite and positive")


def _boundary_overlap(a: XY, b: XY, c: XY, d: XY, tol: float) -> Interval | None:
    """Distance interval along AB matched by CD, not mere endpoint proximity."""
    direction = _sub(b, a)
    length = hypot(*direction)
    if length <= tol or hypot(*_sub(d, c)) <= tol:
        return None
    axis = direction[0] / length, direction[1] / length
    u, v = _sub(c, a), _sub(d, a)
    if max(abs(_cross(axis, u)), abs(_cross(axis, v))) > tol:
        return None
    lo, hi = sorted((_dot(axis, u), _dot(axis, v)))
    lo, hi = max(0.0, lo), min(length, hi)
    return (lo, hi) if hi > lo else None


def _segment_distance(p: XY, a: XY, b: XY) -> float:
    direction = _sub(b, a)
    length_sq = _dot(direction, direction)
    if length_sq == 0:
        return hypot(*_sub(p, a))
    relative = _sub(p, a)
    t = max(0.0, min(1.0, _dot(relative, direction) / length_sq))
    return hypot(relative[0] - t * direction[0], relative[1] - t * direction[1])


def _intersects(a: XY, b: XY, c: XY, d: XY, tol: float) -> bool:
    values = (
        _cross(_sub(b, a), _sub(c, a)),
        _cross(_sub(b, a), _sub(d, a)),
        _cross(_sub(d, c), _sub(a, c)),
        _cross(_sub(d, c), _sub(b, c)),
    )
    if values[0] * values[1] < 0 and values[2] * values[3] < 0:
        return True
    return min(
        _segment_distance(a, c, d), _segment_distance(b, c, d),
        _segment_distance(c, a, b), _segment_distance(d, a, b),
    ) <= tol


def _point_status(p: XY, edges: tuple[tuple[XY, XY], ...], tol: float) -> str:
    if any(_segment_distance(p, a, b) <= tol for a, b in edges):
        return "edge"
    crossings = sum(
        1 for (ax, ay), (bx, by) in edges
        if (ay > p[1]) != (by > p[1]) and p[0] < ax + (bx - ax) * (p[1] - ay) / (by - ay)
    )
    return "interior" if crossings % 2 else "outside"


def _validated_polygon(deck: Deck, tol: float) -> tuple[tuple[tuple[XY, XY], ...], float]:
    polygon = deck.polygon
    if len(polygon) < 3 or not all(isfinite(v) for p in polygon for v in p):
        raise ValueError("a deck requires at least three finite vertices")
    if not isfinite(deck.z) or not isfinite(deck.thickness) or deck.thickness <= 0:
        raise ValueError("deck level and thickness must be finite, thickness positive")
    edges = _edges(polygon)
    if any(hypot(*_sub(b, a)) <= tol for a, b in edges):
        raise ValueError("a deck edge is degenerate")
    for i, (a, b) in enumerate(edges):
        for j in range(i + 1, len(edges)):
            c, d = edges[j]
            if j == i + 1 or (i == 0 and j == len(edges) - 1):
                # Adjacent edges may meet only at their shared endpoint.
                if (span := _boundary_overlap(a, b, c, d, tol * 1e-6)) and span[1] - span[0] > tol:
                    raise ValueError("adjacent deck edges backtrack")
            elif _intersects(a, b, c, d, tol * 1e-6):
                raise ValueError("a deck footprint must be a simple polygon")
    # Translate before summation for scenes with a distant coordinate origin.
    origin = polygon[0]
    area = abs(sum(_cross(_sub(a, origin), _sub(b, origin)) for a, b in edges)) / 2
    if area <= tol * tol:
        raise ValueError("deck footprint has no meaningful area")
    if any(type(i) is not int or i < 0 or i >= len(edges) for i in deck.access_edges):
        raise ValueError("deck access edge index outside footprint")
    return edges, area


def _gaps(intervals: list[Interval], length: float, tol: float) -> list[Interval]:
    cursor = 0.0
    gaps = []
    for lo, hi in sorted(intervals):
        if lo > cursor + tol:
            gaps.append((cursor, lo))
        cursor = max(cursor, hi)
    if length > cursor + tol:
        gaps.append((cursor, length))
    return gaps


def analyze_terrace(
    deck: Deck,
    *,
    supports: tuple[Support, ...] = (),
    walls: tuple[WallContact, ...] = (),
    rails: tuple[Rail, ...] = (),
    underside_probes: tuple[UndersideProbe, ...] = (),
    support_inventory_complete: bool = False,
    rail_inventory_complete: bool = False,
    tolerance: float = 0.02,
) -> dict:
    """Inspect plan, coverage and geometric contacts without certifying construction."""
    _validate_tolerance(tolerance)
    for wall in walls:
        if not all(isfinite(v) for v in (*wall.a, *wall.b, wall.z_min, wall.z_max)) or wall.z_min > wall.z_max:
            raise ValueError("wall endpoints and ordered Z limits must be finite")
    if any(not all(isfinite(v) for v in (*rail.a, *rail.b, rail.z)) for rail in rails):
        raise ValueError("rail endpoints and base must be finite")
    if any(not all(isfinite(v) for v in (*support.xy, support.top_z)) for support in supports):
        raise ValueError("support position and top must be finite")
    edges, area = _validated_polygon(deck, tolerance)
    bottom = deck.z - deck.thickness
    edge_reports = []
    for i, (a, b) in enumerate(edges):
        dx, dy = _sub(b, a)
        length = hypot(dx, dy)
        wall_spans = []
        rail_spans = []
        for wall in walls:
            if wall.z_min <= deck.z + tolerance and wall.z_max >= deck.z - tolerance:
                if span := _boundary_overlap(a, b, wall.a, wall.b, tolerance):
                    wall_spans.append((wall, span))
        for rail in rails:
            if abs(rail.z - deck.z) <= tolerance:
                if span := _boundary_overlap(a, b, rail.a, rail.b, tolerance):
                    rail_spans.append((rail.id, span))
        protection_spans = [
            span for wall, span in wall_spans
            if wall.acts_as_barrier and wall.z_max > deck.z + tolerance
        ] + [span for _, span in rail_spans]
        gaps = _gaps(protection_spans, length, tolerance)
        rail_gaps = _gaps([span for _, span in rail_spans], length, tolerance)
        state = (
            "access" if i in deck.access_edges else
            "covered" if not gaps else
            "gap" if rail_inventory_complete else "unknown"
        )
        edge_reports.append({
            "index": i, "a": a, "b": b, "length": length,
            # Obliquity is measured in the supplied scene frame, never inferred
            # from an image line or a global axis assumed to be north.
            "oblique_in_scene_frame": min(abs(dx), abs(dy)) > tolerance,
            "wall_contacts": [{"id": w.id, "span": s} for w, s in wall_spans],
            "rail_spans": [{"id": name, "span": s} for name, s in rail_spans],
            "rail_gaps": rail_gaps, "protection_gaps": gaps, "state": state,
        })
    support_reports = []
    for support in supports:
        at = _point_status(support.xy, edges, tolerance)
        gap = bottom - support.top_z
        state = (
            "outside" if at == "outside" else "gap" if gap > tolerance
            else "penetrating" if gap < -tolerance else "contact_candidate"
        )
        support_reports.append({"id": support.id, "footprint": at, "vertical_gap": gap, "state": state})
    contact_count = sum(r["state"] == "contact_candidate" for r in support_reports)
    underside_reports = []
    for probe in underside_probes:
        levels = (probe.ground_z, probe.obstruction_top_z)
        if not all(isfinite(v) for v in probe.xy) or any(v is not None and not isfinite(v) for v in levels):
            raise ValueError("probe coordinates and known heights must be finite")
        at = _point_status(probe.xy, edges, tolerance)
        known = [v for v in levels if v is not None]
        ceiling_gap = bottom - max(known) if known and at != "outside" else None
        state = (
            "outside" if at == "outside" else
            "blocked_at_probe" if ceiling_gap is not None and ceiling_gap <= tolerance else
            "clearance_estimate" if probe.ground_z is not None and probe.obstructions_complete else
            "upper_bound_only" if ceiling_gap is not None else "unknown"
        )
        underside_reports.append({"id": probe.id, "state": state, "vertical_gap": ceiling_gap})
    return {
        "id": deck.id, "plan_area": area, "deck_top": deck.z, "deck_bottom": bottom, "material": deck.material,
        "edges": edge_reports, "supports": support_reports, "underside": underside_reports,
        "vertical_support_state": (
            "contact_candidate" if contact_count else
            "no_modeled_support_contact" if support_inventory_complete else "unknown"
        ),
        "load_path_verified": False, "code_compliance_verified": False, "walkability_verified": False,
    }


def analyze_deck_joint(first: Deck, second: Deck, *, tolerance: float = 0.02) -> dict:
    """Find shared boundary intervals, retaining level/material discontinuities."""
    _validate_tolerance(tolerance)
    first_edges, _ = _validated_polygon(first, tolerance)
    second_edges, _ = _validated_polygon(second, tolerance)
    def winding(edges: tuple[tuple[XY, XY], ...]) -> int:
        origin = edges[0][0]
        return 1 if sum(_cross(_sub(a, origin), _sub(b, origin)) for a, b in edges) > 0 else -1

    first_winding, second_winding = winding(first_edges), winding(second_edges)
    overlap = any(_point_status(a, second_edges, tolerance) == "interior" for a, _ in first_edges) or any(
        _point_status(c, first_edges, tolerance) == "interior" for c, _ in second_edges
    )
    shared = []
    for i, (a, b) in enumerate(first_edges):
        for j, (c, d) in enumerate(second_edges):
            ab, cd = _sub(b, a), _sub(d, c)
            if (
                _cross(ab, _sub(c, a)) * _cross(ab, _sub(d, a)) < 0
                and _cross(cd, _sub(a, c)) * _cross(cd, _sub(b, c)) < 0
                and min(abs(_cross(ab, _sub(k, a))) for k in (c, d)) > tolerance * hypot(*ab)
                and min(abs(_cross(cd, _sub(k, c))) for k in (a, b)) > tolerance * hypot(*cd)
            ):
                overlap = True
            if span := _boundary_overlap(a, b, c, d, tolerance):
                if span[1] - span[0] > tolerance:
                    # Opposite interior normals distinguish adjacency from
                    # coincident edges of two overlapping/identical footprints.
                    if _dot(ab, cd) * first_winding * second_winding < 0:
                        shared.append({"first_edge": i, "second_edge": j, "span": span})
                    else:
                        overlap = True
    level_change = second.z - first.z
    return {
        "first": first.id, "second": second.id, "shared_boundary": shared,
        "signed_level_change": level_change if shared or overlap else None,
        "material_change": first.material != second.material if shared and first.material and second.material else None,
        "state": (
            "overlapping_plan_not_a_joint" if overlap else
            "no_shared_boundary" if not shared else
            "level_change_needs_transition" if abs(level_change) > tolerance else "same_level_contact_candidate"
        ),
        "walkability_verified": False,
    }
