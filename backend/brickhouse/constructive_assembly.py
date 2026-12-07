"""Finite witness-based constructive inspection, not structural verification.

The occupied boxes must describe actual modeled material, not the bounding
boxes of hollow, diagonal, or concave geometry. Split those parts into
multiple witnesses, and keep the opening itself empty. Interfaces express a
hypothesis about the role of contact; coincident parts do not establish that
a building can support a load.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from math import isfinite, prod

Vec3 = tuple[float, float, float]
_MODES = frozenset({"bear", "hang", "anchor", "side", "continuity"})
_STRUCTURAL_ROLES = {
    "ground", "masonry_web", "foundation", "pier", "hanger", "wall", "beam",
    "landing", "stair_flight", "deck",
}


@dataclass(frozen=True)
class Member:
    id: str
    role: str
    lo: Vec3
    hi: Vec3
    material: str | None = None


@dataclass(frozen=True)
class Interface:
    a: str
    b: str
    mode: str
    axis: int | None = None


@dataclass(frozen=True)
class ReservedVoid:
    id: str
    lo: Vec3
    hi: Vec3


@dataclass(frozen=True)
class StairAssembly:
    id: str
    decks: tuple[str, ...]
    candidate_carriers: tuple[str, ...] = ()


def _valid_bounds(lo, hi):
    return len(lo) == len(hi) == 3 and all(
        isfinite(l) and isfinite(h) and l < h for l, h in zip(lo, hi, strict=True)
    )


def _overlap(a, b):
    return tuple(min(a.hi[i], b.hi[i])-max(a.lo[i], b.lo[i]) for i in range(3))


def _interface(a, b, mode, axis, tol):
    overlap = _overlap(a, b)
    if mode in {"bear", "hang"}:
        gap = a.lo[2]-b.hi[2] if mode == "bear" else b.lo[2]-a.hi[2]
        choices = [(2, gap)]
    else:
        axes = [axis] if axis is not None else (range(2) if mode in {"side", "anchor"} else range(3))
        choices = [(k, max(b.lo[k]-a.hi[k], a.lo[k]-b.hi[k])) for k in axes]
        # Check whether the candidate faces actually overlap, not only
        # whether their planes are near.
        choices.sort(key=lambda t: (
            not all(overlap[j] > tol for j in range(3) if j != t[0]),
            abs(t[1]), t[0],
        ))
    k, gap = choices[0]
    projected = [overlap[j] for j in range(3) if j != k]
    area = prod(max(0., n) for n in projected)
    if min(projected) <= tol:
        state = "insufficient_face_overlap"
    elif gap > tol:
        state = "gap"
    elif gap < -tol:
        state = "interpenetration"
    else:
        state = "geometric_contact"
    material = (
        "unknown" if not a.material or not b.material else
        "same_label" if a.material == b.material else "material_transition"
    )
    return {"a": a.id, "b": b.id, "mode": mode, "state": state,
            "axis": k, "gap": gap, "projected_contact_area": area,
            "material_relation": material}


def _family(mode, masonry_chain):
    if mode == "hang":
        return "suspended"
    if mode == "anchor":
        return "wall_anchored"
    if masonry_chain:
        return "masonry_to_ground"
    return "on_discrete_or_other_bearing"


def _assembly(spec, parts, links, grounds):
    rows = []
    for deck in spec.decks:
        if deck not in parts:
            rows.append({"deck": deck, "carriers": [], "state": "not_modeled"})
            continue
        candidates = set(spec.candidate_carriers)
        paths = {}
        ungrounded = []
        for first, mode in sorted(links[deck]):
            if candidates and first not in candidates:
                continue
            masonry_chain = mode == "bear" and parts[first].role == "masonry_web"
            queue = deque([(first, [deck, first], masonry_chain)])
            seen = {(deck, False), (deck, True), (first, masonry_chain)}
            grounded = False
            while queue:
                current, path, masonry_chain = queue.popleft()
                if current in grounds:
                    grounded = True
                    family = _family(mode, masonry_chain)
                    previous = paths.get(family)
                    if previous is None or (len(path), path) < (len(previous), previous):
                        paths[family] = path
                    continue
                for target, carried_by in sorted(links[current]):
                    mason = (masonry_chain and carried_by == "bear"
                             and parts[target].role in {"masonry_web", "foundation", "ground"})
                    marker = target, mason
                    if marker not in seen and target not in path:
                        seen.add(marker)
                        queue.append((target, path+[target], mason))
            if not grounded:
                ungrounded.append(first)
        rows.append({"deck": deck,
                     "carriers": [{"family": key, "path": value}
                                  for key, value in sorted(paths.items())],
                     "ungrounded_candidates": sorted(set(ungrounded)),
                     "state": "geometric_link_to_ground" if paths else "ground_path_unconfirmed"})
    return {"id": spec.id, "decks": rows,
            "state": "geometric_model_has_ground_paths" if rows and all(
                r["state"] == "geometric_link_to_ground" for r in rows
            ) else "construction_unresolved"}


def inspect_assembly(members, *, interfaces=(), voids=(), grounds=(), assemblies=(), tolerance=.01):
    """Inspect explicit hypotheses with measured or assumed finite geometry.

    For bear/hang/anchor A is carried by B. Side/continuity contacts never
    imply a carrier path; same material labels do not imply monolithic work.
    Empty inspected voids mean no listed intrusion, not full coverage.
    """
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("Invalid construction tolerance")
    parts = {}
    ground_set = frozenset(grounds)
    for m in members:
        if not m.id or m.id in parts or not _valid_bounds(m.lo, m.hi):
            raise ValueError("Occupied witnesses need unique IDs and strictly ordered finite bounds")
        parts[m.id] = m
    if any(p not in parts or parts[p].role != "ground" for p in ground_set):
        raise ValueError("Explicit grounds must identify modeled ground witnesses")
    links = defaultdict(list)
    contacts = []
    for r in interfaces:
        if (r.mode not in _MODES or r.a == r.b or r.axis not in (0, 1, 2, None)
                or (r.mode in {"bear", "hang"} and r.axis not in (2, None))):
            raise ValueError("Invalid constructive interface")
        if r.a not in parts or r.b not in parts:
            contacts.append({"a": r.a, "b": r.b, "mode": r.mode, "state": "not_modeled"})
            continue
        a, b = parts[r.a], parts[r.b]
        result = _interface(a,b,r.mode,r.axis,tolerance)
        is_carrier = (
            r.mode in {"bear", "hang", "anchor"} and b.role in _STRUCTURAL_ROLES
            and (r.mode != "anchor" or b.role in {"wall", "beam", "masonry_web"})
            and (r.mode != "hang" or b.role in {"hanger", "beam", "wall"})
        )
        result["potential_carrier"] = is_carrier
        if is_carrier and result["state"] == "geometric_contact":
            links[r.a].append((r.b, r.mode))
        contacts.append(result)

    checks = []
    for v in voids:
        if not v.id or not _valid_bounds(v.lo, v.hi):
            raise ValueError("Reserved void needs strictly ordered finite bounds")
        solid, near = [], []
        for m in parts.values():
            overlap = _overlap(v, m)
            if min(overlap) > 1e-9:
                (solid if min(overlap) > tolerance else near).append(m.id)
        checks.append({"id": v.id, "intrusions": sorted(solid), "within_tolerance": sorted(near),
                       "state": "blocked_by_modeled_solid" if solid else
                                "ambiguous_clearance" if near else "clear_of_listed_members"})
    return {
        "interfaces": contacts,
        "voids": checks,
        "assemblies": [_assembly(a, parts, links, ground_set) for a in assemblies],
        "scope": "finite assumed occupancy and role hypotheses; no structural, legal or photographic certification",
    }
