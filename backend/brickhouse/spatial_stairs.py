"""Experimental stair circulation on supplied geometry; no photo or code-compliance claims."""

from dataclasses import dataclass
from math import acos, degrees, dist, hypot, isfinite
from typing import Sequence

XY = tuple[float, float]
XYZ = tuple[float, float, float]
EPS = 1e-8


@dataclass(frozen=True)
class Flight:
    """Uphill endpoints at the first riser foot and the end of the last tread."""

    start: XYZ
    end: XYZ
    width: float
    steps: int


@dataclass(frozen=True)
class Landing:
    """Walkable horizontal polygon, ordered around the perimeter without holes."""

    polygon: tuple[XY, ...]
    z: float
    thickness: float = 0.0


@dataclass(frozen=True)
class Obstacle:
    """Occupied axis-aligned box from model geometry."""

    label: str
    low: XYZ
    high: XYZ


@dataclass(frozen=True)
class Boundary:
    """Observed or modeled horizontal extent of a wall/parapet at one flight side.

    along_start and along_end are distances from the lower ascending endpoint.
    Boundary evidence is not proof of structural support or adequate protection.
    """

    flight_index: int
    side: str
    along_start: float
    along_end: float
    lateral_gap: float
    role: str


def _cross(a: XY, b: XY) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _sub(a: XY, b: XY) -> XY:
    return (a[0] - b[0], a[1] - b[1])


def _at(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _edge_parameter(a: XY, b: XY, c: XY, d: XY) -> list[float]:
    ab, cd, ac = _sub(b, a), _sub(d, c), _sub(c, a)
    denom = _cross(ab, cd)
    if abs(denom) > EPS:
        t, u = _cross(ac, cd) / denom, _cross(ac, ab) / denom
        return [max(0.0, min(1.0, t))] if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS else []
    length_sq = sum(x * x for x in ab)
    if length_sq <= EPS**2 or abs(_cross(ac, ab)) > EPS:
        return []
    return [
        max(0.0, min(1.0, t))
        for p in (c, d)
        if -EPS <= (t := sum(x * y for x, y in zip(_sub(p, a), ab)) / length_sq) <= 1 + EPS
    ]


def _point_in(p: XY, polygon: tuple[XY, ...]) -> bool:
    inside = False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        if abs(_cross(_sub(b, a), _sub(p, a))) <= EPS and all(
            min(s, t) - EPS <= x <= max(s, t) + EPS for x, s, t in zip(p, a, b)
        ):
            return True
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (
            (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]
        ):
            inside = not inside
    return inside


def _inside_segment(a: XY, b: XY, polygon: tuple[XY, ...]) -> bool:
    if not (_point_in(a, polygon) and _point_in(b, polygon)):
        return False
    cuts = sorted({0.0, 1.0}.union(*(
        _edge_parameter(a, b, c, d) for c, d in zip(polygon, polygon[1:] + polygon[:1])
    )))
    return all(_point_in(_at(a, b, (x + y) / 2), polygon) for x, y in zip(cuts, cuts[1:]))


def _box_intersection(a: XYZ, b: XYZ, box: Obstacle, radius: float, headroom: float) -> bool:
    # Minkowski inflation by an axis-aligned pedestrian prism, intentionally conservative.
    low = (box.low[0] - radius, box.low[1] - radius, box.low[2] - headroom)
    high = (box.high[0] + radius, box.high[1] + radius, box.high[2])
    enter, leave = 0.0, 1.0
    for origin, target, lo, hi in zip(a, b, low, high):
        lo, hi = lo + EPS, hi - EPS
        delta = target - origin
        if abs(delta) <= EPS:
            if not lo < origin < hi:
                return False
        else:
            t, u = sorted(((lo - origin) / delta, (hi - origin) / delta))
            enter, leave = max(enter, t), min(leave, u)
            if enter > leave:
                return False
    return True


def _clear(a: XYZ, b: XYZ, obstacles: Sequence[Obstacle], radius: float, headroom: float) -> bool:
    return not any(_box_intersection(a, b, obstacle, radius, headroom) for obstacle in obstacles)


def _path_on_landing(a: XY, b: XY, landing: Landing, obstacles, radius, headroom, tolerance) -> list[XYZ] | None:
    """Small deterministic visibility graph; no inference outside the measured polygon."""
    polygon, z = landing.polygon, landing.z
    if not (_point_in(a, polygon) and _point_in(b, polygon)):
        return None
    # Prefer the fewest bends. Interior samples let a route go around concave edges
    # or obstacles rather than rejecting a landing on its direct line alone.
    xs, ys = zip(*polygon)
    n = 8
    interior = [
        (min(xs) + (max(xs) - min(xs)) * i / n, min(ys) + (max(ys) - min(ys)) * j / n)
        for i in range(1, n)
        for j in range(1, n)
    ]
    nodes = [a, b] + [
        p for p in interior
        if _point_in(p, polygon)
        and all(_point_in(q, polygon) for q in (
            (p[0] + radius, p[1] + radius), (p[0] + radius, p[1] - radius),
            (p[0] - radius, p[1] + radius), (p[0] - radius, p[1] - radius),
        ))
    ]
    frontier = [0]
    prev = {0: -1}

    def safe_connector(p, q):
        if not _inside_segment(p, q, polygon):
            return False
        if not _clear((*p, z), (*q, z), obstacles, radius, headroom):
            return False
        length = dist(p, q)
        if length <= EPS:
            return all(_point_in((p[0] + dx, p[1] + dy), polygon)
                       for dx in (-radius, radius) for dy in (-radius, radius))
        # The flight footprint supports the entry/exit. On the landing interior
        # test the width of the moving person rather than only the centerline.
        trim = min(.49, (radius + tolerance) / length)
        nx, ny = -(q[1] - p[1]) / length, (q[0] - p[0]) / length
        start, end = _at(p, q, trim), _at(p, q, 1 - trim)
        return all(
            _inside_segment((start[0] + n * nx * radius, start[1] + n * ny * radius),
                            (end[0] + n * nx * radius, end[1] + n * ny * radius), polygon)
            for n in (-1, 1)
        )

    for i in frontier:
        for j, p in enumerate(nodes):
            if j not in prev and safe_connector(nodes[i], p):
                prev[j] = i
                frontier.append(j)
        if 1 in prev:
            route = [1]
            while route[-1] != 0:
                route.append(prev[route[-1]])
            return [(*nodes[i], z) for i in reversed(route)]
    return None


def _boundary_report(lengths: list[float], boundaries: Sequence[Boundary], tolerance: float) -> list[dict]:
    result = []
    for i, length in enumerate(lengths):
        for side in ("left", "right"):
            spans = [
                (max(0.0, item.along_start), min(length, item.along_end))
                for item in boundaries
                if item.flight_index == i and item.side == side and abs(item.lateral_gap) <= tolerance
                and item.role in {"parapet", "wall", "guardrail"}
                and item.along_end > 0 and item.along_start < length
            ]
            endpoint = 0.0
            gaps = []
            for lo, hi in sorted(spans):
                if lo > endpoint + tolerance:
                    gaps.append([endpoint, lo])
                endpoint = max(hi, endpoint)
            if endpoint < length - tolerance:
                gaps.append([endpoint, length])
            result.append({
                "flight_index": i, "side": side,
                "status": "modeled_continuity" if spans and not gaps else "unknown",
                "unconfirmed_intervals": gaps,
            })
    return result


def inspect_stairs(
    flights: Sequence[Flight], landings: Sequence[Landing] = (),
    obstacles: Sequence[Obstacle] = (), boundaries: Sequence[Boundary] = (),
    *, radius: float = .22, headroom: float = 1.8, tolerance: float = .045,
    min_tread: float = .15, max_riser: float = .28, obstacles_complete: bool = False,
    endpoints_connected: tuple[bool | None, bool | None] = (None, None),
) -> dict:
    """Inspect an uphill route through a proposed stair geometry.

    Uses one chosen path per landing and a bounding prism, not a normative test,
    exhaustive reachability solver or assertion that a configuration exists in photos.
    Caller must express uncertainty about incomplete surroundings / start and end.
    """
    scalars = (radius, headroom, tolerance, min_tread, max_riser)
    if not flights or not all(isfinite(x) and x > 0 for x in scalars):
        raise ValueError("Provide at least one flight and finite positive thresholds")
    if len(endpoints_connected) != 2 or any(x is not True and x is not False and x is not None for x in endpoints_connected):
        raise ValueError("Endpoint checks require exactly two true/false/unknown states")
    for landing in landings:
        if len(landing.polygon) < 3 or not all(isfinite(x) for p in landing.polygon for x in p) or not isfinite(landing.z):
            raise ValueError("Landing needs a finite polygon")
    for obstacle in obstacles:
        if not all(isfinite(a) and isfinite(b) and a < b for a, b in zip(obstacle.low, obstacle.high)):
            raise ValueError("Obstacle needs strictly ordered finite bounds")
    if not all(isfinite(x) for b in boundaries for x in (b.along_start, b.along_end, b.lateral_gap)):
        raise ValueError("Boundary needs finite extents")
    vectors = [_sub(f.end[:2], f.start[:2]) for f in flights]
    lengths = [hypot(*u) for u in vectors]
    issues, turns, segments, sections = [], [], [], []
    for i, (f, length) in enumerate(zip(flights, lengths)):
        if not (all(isfinite(x) for x in (*f.start, *f.end, f.width)) and length > EPS
                and f.end[2] > f.start[2] and f.width > 0
                and type(f.steps) is int and f.steps > 0):
            raise ValueError("Each flight must ascend with positive width, length and integer step count")
        tread, riser = length / f.steps, (f.end[2] - f.start[2]) / f.steps
        sections.append({"flight_index": i, "tread": tread, "riser": riser, "width": f.width, "steps": f.steps})
        if f.width < 2 * radius:
            issues.append({"code": "flight_too_narrow", "flight_index": i, "status": "blocked"})
        if tread < min_tread or riser > max_riser:
            issues.append({"code": "step_proportions_outside_trial", "flight_index": i, "status": "unknown"})
        # Distinguish the risers from the horizontal treads rather than skating up a ramp.
        last = f.start
        for j in range(f.steps):
            upper = _at(f.start, f.end, (j + 1) / f.steps)
            nose = (last[0], last[1], upper[2])
            segments.extend((("riser", i, last, nose), ("tread", i, nose, upper)))
            last = upper
        if i + 1 >= len(flights):
            continue
        next_f = flights[i + 1]
        if not (isfinite(lengths[i + 1]) and lengths[i + 1] > EPS):
            raise ValueError("Each flight needs finite positive plan length")
        u, v = vectors[i], vectors[i + 1]
        angle = degrees(acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(u, v)) / (length * lengths[i + 1])))))
        turns.append(angle)
        matched = False
        for landing in landings:
            if max(abs(f.end[2] - landing.z), abs(next_f.start[2] - landing.z)) > tolerance:
                continue
            path = _path_on_landing(f.end[:2], next_f.start[:2], landing, obstacles, radius, headroom, tolerance)
            if path is not None:
                connectors = [f.end, *path, next_f.start]
                segments.extend(("landing", i, a, b) for a, b in zip(connectors, connectors[1:]))
                matched = True
                break
        if not matched:
            if angle <= 12 and dist(f.end, next_f.start) <= EPS:
                continue
            issues.append({"code": "unsupported_or_obstructed_connection", "flight_index": i,
                           "status": "blocked" if obstacles_complete else "unknown"})
    for i, endpoint in enumerate(endpoints_connected):
        if endpoint is not True:
            issues.append({"code": "lower_contact" if i == 0 else "upper_contact",
                           "status": "blocked" if endpoint is False else "unknown"})
    collisions = set()
    for role, i, a, b in segments:
        for obstacle in obstacles:
            if _box_intersection(a, b, obstacle, radius, headroom):
                collisions.add((i, obstacle.label))
    for i, label in sorted(collisions):
        issues.append({"code": "path_intersects_obstacle", "flight_index": i, "obstacle": label, "status": "blocked"})
    if not obstacles_complete:
        issues.append({"code": "unmodeled_surroundings", "status": "unknown"})
    configuration = "straight" if not turns or all(t <= 12 for t in turns) else "compound"
    if len(turns) == 1:
        if 70 <= turns[0] <= 110:
            configuration = "L"
        elif turns[0] >= 155:
            configuration = "U"
    status = "blocked" if any(item["status"] == "blocked" for item in issues) else (
        "unknown" if issues else "modeled_route_clear"
    )
    return {
        "configuration": configuration, "turns_deg": turns, "status": status, "issues": issues,
        "sections": sections, "route": [
            {"role": role, "flight_index": i, "start": a, "end": b} for role, i, a, b in segments
        ],
        "boundaries": _boundary_report(lengths, boundaries, tolerance),
    }

