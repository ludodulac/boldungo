"""Portable hypotheses about residential assemblies, not engineering design.

Boxes represent finite local geometric witnesses (usually inferred); a bounding
box of an oblique, concave or hollow element is not a suitable solid witness.
A catalogue variant proposes tests; neither a rule nor a match is an observation.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Mapping

from .architectural_join import CellBox
from .assembly_relations import Link, Part, infer_relationships
from .solid_void import Mouth, inspect_void

_STAIR_SOURCE = "https://www.gov.uk/government/publications/protection-from-falling-collision-and-impact-approved-document-k"
_DOOR_SOURCE = "https://www.access-board.gov/ada/guides/chapter-4-entrances-doors-and-gates/"
_PRIOR = "Broad working prior; not measured, a standard, or a construction prescription."


@dataclass(frozen=True)
class Prior:
    quantity: str
    minimum: float
    maximum: float
    rationale: str
    source: str | None = None
    unit: str = "m"


@dataclass(frozen=True)
class Slot:
    name: str
    roles: tuple[str, ...]
    function: str
    required: bool = True
    many: bool = False


@dataclass(frozen=True)
class Rule:
    kind: str
    first: str
    second: str
    explanation: str


@dataclass(frozen=True)
class Variant:
    family: str
    function: str
    slots: tuple[Slot, ...]
    rules: tuple[Rule, ...] = ()
    priors: tuple[Prior, ...] = ()
    alternatives: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()


def _s(name, roles, function, *, optional=False, many=False):
    return Slot(name, tuple(roles.split()), function, not optional, many)


def _r(kind, first, second, explanation):
    return Rule(kind, first, second, explanation)


def _p(quantity, low, high, source=None, *, unit="m"):
    return Prior(quantity, low, high, _PRIOR, source, unit)


_STAIR_DIM = (_p("riser", .12, .23, _STAIR_SOURCE), _p("tread", .20, .36, _STAIR_SOURCE),
              _p("clear_width", .65, 1.60), _p("landing_depth", .65, 2.00))
_DECK_DIM = (_p("usable_depth", 1.2, 6), _p("guard_height", .75, 1.25, _STAIR_SOURCE))
_OPENING_DIM = (_p("clear_width", .60, 1.45, _DOOR_SOURCE), _p("height", 1.65, 2.45, _DOOR_SOURCE))
_FLOOR = _s("base", "ground floor landing", "Walking surface below the cover")
_COVER = _s("cover", "deck slab floor", "Overhead cover, continuous through the tested section")
_SIDES = (_s("left", "wall", "Low lateral-side wall bounding the clear volume"),
          _s("right", "wall", "High lateral-side wall bounding the clear volume"))
_STAIR_BASE = (_s("lower", "stair_lower_endpoint", "Departure of the first flight"),
               _s("lower_level", "ground floor landing deck", "Level served at departure"),
               _s("upper", "stair_upper_endpoint", "Arrival of the last flight"),
               _s("upper_level", "floor landing deck", "Level served at arrival"))
_STAIR_ACCESS = (_r("meets_level", "lower", "lower_level", "Connected departure footprint and height"),
                 _r("meets_level", "upper", "upper_level", "Connected arrival footprint and height"))
_STAIR_REQUIREMENTS = ("Stair treads repeat with a consistent rise and going.",
                       "The whole route must be traversable; endpoint contact is not sufficient.")
_CATALOGUE = {
    "stair_straight": Variant("stairs", "One flight links two levels without a turn.",
        (*_STAIR_BASE, _s("flight", "stair_flight", "Continuous flight of steps"),
         _s("guard", "parapet guardrail", "Protects an exposed edge", optional=True)),
        _STAIR_ACCESS, _STAIR_DIM, ("stair_turning",), _STAIR_REQUIREMENTS),
    "stair_turning": Variant("stairs", "Two flights turn through an intermediate landing.",
        (*_STAIR_BASE, _s("first_flight", "stair_flight", "First flight"),
         _s("last_flight", "stair_flight", "Final flight, rotated relative to first"),
         _s("landing", "landing", "Intermediate turning floor"),
         _s("first_arrival", "stair_upper_endpoint", "First flight reaches landing"),
         _s("last_departure", "stair_lower_endpoint", "Last flight leaves landing")),
        (*_STAIR_ACCESS,
         _r("meets_level", "first_arrival", "landing", "Inbound landing connection"),
         _r("meets_level", "last_departure", "landing", "Outbound landing connection")),
        _STAIR_DIM, ("stair_straight",),
        (*_STAIR_REQUIREMENTS, "L and U variants need direction witnesses; a bounding box cannot decide the turn.")),
    "deck_timber": Variant("terrace", "Timber deck extends a usable elevated level.",
        (_s("deck", "deck", "Platelage"), _s("beam", "beam", "Shares deck load"),
         _s("post", "post", "Transfers beam load; need not be centered", many=True),
         _s("ground", "ground foundation", "Foundation contact"),
         _s("brace", "brace", "Diagonal stiffener", optional=True, many=True),
         _s("threshold", "door", "Level connection to interior", optional=True)),
        (_r("supports", "post", "beam", "Post top meets beam underside"),
         _r("supports", "beam", "deck", "Beam top meets deck underside"),
         _r("founded_on", "post", "ground", "Post foot meets foundation or ground"),
         _r("walkable_threshold", "threshold", "deck", "Verify access, not proximity alone")),
        (*_DECK_DIM, _p("decking_thickness", .02, .07)), ("terrace_concrete", "covered_bay"),
        ("Joists and deck edges need finite bearing witnesses.", "Do not infer structural capacity from contact.")),
    "terrace_concrete": Variant("terrace", "Elevated concrete terrace carried by a wall, pier or cantilever.",
        (_s("deck", "deck slab", "Overhead and usable walking surface"),
         _s("support", "wall post beam", "Direct contact at supported edge; cantilever is an alternative"),
         _s("threshold", "door", "Access threshold", optional=True)),
        (_r("under_contact", "support", "deck", "Supported, non-cantilever variant"),),
        (*_DECK_DIM, _p("slab_thickness", .09, .35)), ("deck_timber", "covered_bay"),
        ("A wall, edge beam or cantilever may be concealed; do not infer bearing merely from material appearance.",)),
    "post_beam_braced": Variant("support", "A braced support stack ties a beam to its footing.",
        (_s("post", "post", "Transfer to footing"), _s("beam", "beam", "Horizontal load distribution"),
         _s("foundation", "ground foundation", "End of modeled support path"),
         _s("brace", "brace", "Diagonal end contacts, possible Y pair", many=True)),
        (_r("supports", "post", "beam", "Finite upper contact"),
         _r("founded_on", "post", "foundation", "Finite lower contact")),
        (_p("post_cross_section", .08, .35), _p("beam_depth", .10, .45),
         _p("brace_angle", 25, 70, unit="deg")),
        constraints=("A Y brace has distinct upper contact points, which bounding-box overlap alone cannot verify.",)),
    "parapet": Variant("edge_protection", "Masonry guards the exposed edge of a usable level.",
        (_s("guard", "parapet", "Solid vertical continuation"), _s("level", "landing deck floor stair_flight", "Protected edge")),
        (_r("guards", "guard", "level", "Guard base and edge span"),),
        (_p("height", .75, 1.25, _STAIR_SOURCE), _p("wall_thickness", .08, .35)), ("guardrail",),
        ("Check joins at direction changes, free ends and door/stair breaks.",)),
    "guardrail": Variant("edge_protection", "Repeated uprights and a rail guard an exposed edge.",
        (_s("guard", "guardrail", "Edge barrier"), _s("level", "landing deck floor stair_flight", "Protected edge"),
         _s("posts", "post", "Uprights under the cap", optional=True, many=True)),
        (_r("guards", "guard", "level", "Guard base and edge span"),),
        (_p("height", .75, 1.25, _STAIR_SOURCE),), ("parapet",),
        ("Check finite span and gaps; a silhouette is not evidence that the route is adequately guarded.",)),
    "wall_door": Variant("opening", "An identified threshold can link two spaces.",
        (_s("opening", "door", "Non-solid witness bounding the doorway"), _s("wall", "wall", "Host wall"),
         _s("level", "floor deck landing ground", "Approach level")),
        (_r("hosted_in", "opening", "wall", "Host bounds, not a cut through the wall"),
         _r("walkable_threshold", "opening", "level", "Threshold reaches approach level")),
        _OPENING_DIM, ("wall_window", "recess"),
        ("Distinguish doorway opening from an opaque door leaf and from a painted panel.",)),
    "wall_window": Variant("opening", "Window set into a façade; not an access route.",
        (_s("opening", "window", "Non-solid witness bounding the window"), _s("wall", "wall", "Host wall"),
         _s("level", "floor landing deck", "Candidate level")),
        (_r("hosted_in", "opening", "wall", "Host bounds"),
         _r("serves_level", "opening", "level", "Sill offset does not identify a floor by itself")),
        (_p("height", .35, 2.25), _p("width", .30, 2.70), _p("sill_offset", .30, 1.65)),
        ("wall_door", "recess")),
    "recess": Variant("opening", "A niche bounds a void but terminates against a rear surface.",
        (*_SIDES, _COVER, _FLOOR, _s("back", "wall", "Identified rear closure"),
         _s("obstacles", "wall slab beam post obstacle", "Observed solid intrusions", optional=True, many=True)),
        priors=(_p("depth", .08, 2.0),), alternatives=("covered_bay", "wall_window"),
        constraints=("A visible darker region is not a depth or termination witness.",)),
    "roof_gable": Variant("roof", "Two sloped planes join at a ridge over gable end walls.",
        (_s("roof", "roof", "Roof bearing-edge witness"), _s("support", "wall beam", "Bearing wall or beam"),
         _s("gable", "gable", "Supports or encloses profile below verge"),
         _s("chimney", "chimney", "Optional flue; not mandatory where occluded", optional=True)),
        (_r("borne_by", "roof", "support", "Local bearing witness, not entire roof bounding box"),),
        (_p("pitch", 17, 58, unit="deg"), _p("eave_projection", .04, .75), _p("chimney_width", .25, 1.20)),
        ("roof_plane",), ("Opposed slopes meet at ridge and continue to eaves.", "A chimney needs its own host and evidence.")),
    "roof_plane": Variant("roof", "Single pitched or visually flat cover.",
        (_s("roof", "roof", "Single cover witness at base edge"), _s("support", "wall beam", "Bearing element")),
        (_r("borne_by", "roof", "support", "Local bearing witness"),),
        (_p("pitch", 0, 40, unit="deg"), _p("eave_projection", .02, .75)), ("roof_gable",)),
    "covered_bay": Variant("covered_space", "A clear space exists below a cover, delimited by surrounding work.",
        (*_SIDES, _COVER, _FLOOR, _s("back", "wall", "Possible terminal face", optional=True),
         _s("obstacles", "wall slab beam post obstacle", "Additional solids to test in the void", optional=True, many=True)),
        priors=(_p("clear_height", 1.30, 3.40), _p("clear_width", .60, 4.0)),
        alternatives=("raised_frame", "recess"),
        constraints=("Derive the void from solid faces, never from a standalone opening mesh or brightness.",
                     "An unobstructed model bay is not photographic proof of an exit or a walking route.")),
    "raised_frame": Variant("covered_space", "A porch or elevated volume spans between open supports.",
        (_s("deck", "deck", "Cover above open space"), _s("beam", "beam", "Carries floor"),
         _s("post", "post", "Discrete support", many=True), _s("ground", "ground foundation", "Support contact")),
        (_r("supports", "post", "beam", "Post supports beam"),
         _r("supports", "beam", "deck", "Beam supports deck"),
         _r("founded_on", "post", "ground", "Post reaches ground or foundation")),
        (_p("clear_height", 1.30, 3.40), _p("span", 1.0, 6.0)), ("covered_bay",),
        ("Unseen side regions need no walls unless independently evidenced.",)),
    "terrain_level_change": Variant("terrain", "Connect reference levels through slope, steps or retaining structure.",
        (_s("lower", "ground", "Local lower-grade witness"), _s("upper", "ground", "Local upper-grade witness"),
         _s("threshold", "door", "Useful fixed cross-check", optional=True),
         _s("retainer", "wall", "Potential break between distinct grades", optional=True)),
        (_r("below", "lower", "upper", "Test the difference between ground surface heights"),),
        (_p("grade_magnitude", 0, 45, unit="percent"),),
        constraints=("A curb, painted stripe or oblique projection is not a world-up ground measurement.",
                     "A level difference is not proof of a continuous slope.")),
}
CATALOGUE: Mapping[str, Variant] = MappingProxyType(_CATALOGUE)


def _overlap(a, b, d):
    return min(a.hi[d], b.hi[d]) - max(a.lo[d], b.lo[d])


def _finite_part(p):
    return (isinstance(p, Part) and bool(p.id) and p.evidence in {"assumed", "inferred", "observed"}
            and len(p.lo) == len(p.hi) == 3
            and all(isfinite(a) and isfinite(b) and a < b for a, b in zip(p.lo, p.hi, strict=True)))


def _rule_state(rule, a, b, tol):
    if rule.kind == "under_contact":
        gap = b.lo[2] - a.hi[2]
        return ("compatible" if abs(gap) <= tol and min(_overlap(a, b, d) for d in (0, 1)) > tol
                else "mismatch")
    if rule.kind == "below":
        delta = b.hi[2] - a.hi[2]
        return "compatible" if delta > tol else "mismatch" if delta < -tol else "unknown"
    # Delegate established geometric tests instead of duplicating their role or tolerances.
    key = (a.id, b.id, rule.kind)
    rows = infer_relationships((a, b), links=(Link(*key),), tolerance=tol)["relations"]
    return next(row["state"] for row in rows if (row["a"], row["b"], row["mode"]) == key)


def _void(parts, axis, inward, tol):
    names = ("left", "right", "base", "cover")
    if any(not parts[k] for k in names):
        return {"state": "unknown", "reason": "missing_boundary", "photo_evidence": "not_tested"}
    left, right, base, cover = [parts[k][0] for k in names]
    lat = 1 - axis
    # Intersect the actual extents along the bay; corner proximity or disjoint
    # face intervals are not enough. Caller selects a direction hypothesis.
    l = max(p.lo[axis] for p in (left, right, base, cover))
    h = min(p.hi[axis] for p in (left, right, base, cover))
    sides = (left.hi[lat], right.lo[lat])
    elevation = (base.hi[2], cover.lo[2])
    if min(h-l, sides[1]-sides[0], elevation[1]-elevation[0]) <= 2*tol:
        return {"state": "mismatch", "reason": "no_shared_clear_span", "photo_evidence": "not_tested"}
    # Demand finite support contact at both sides. A suspended slab or
    # cantilever that doesn't meet this variant may use another variant.
    for wall in (left, right):
        if (abs(wall.hi[2] - cover.lo[2]) > tol or wall.lo[2] > base.hi[2] + tol
                or _overlap(wall, cover, lat) <= tol):
            return {"state": "mismatch", "reason": "detached_side_cover", "wall": wall.id,
                    "photo_evidence": "not_tested"}
    if any(p.lo[lat] > sides[0]+tol or p.hi[lat] < sides[1]-tol for p in (base, cover)):
        return {"state": "mismatch", "reason": "base_or_cover_does_not_span", "photo_evidence": "not_tested"}
    face = l if inward == 1 else h
    depth = h-l
    back = parts["back"]
    if back:
        block = back[0]
        stop = (block.lo[axis]-face) if inward == 1 else (face-block.hi[axis])
        rear_extent = (block.hi[axis]-face) if inward == 1 else (face-block.lo[axis])
        spans = (block.lo[lat] <= sides[0]+tol and block.hi[lat] >= sides[1]-tol
                 and block.lo[2] <= elevation[0]+tol and block.hi[2] >= elevation[1]-tol)
        if spans and stop <= tol and rear_extent > tol:
            return {"state": "mismatch", "reason": "back_fills_mouth", "photo_evidence": "not_tested"}
        if not (spans and tol < stop <= depth+tol):
            return {"state": "unknown", "reason": "rear_not_a_tied_full_boundary",
                    "photo_evidence": "not_tested"}
        depth = min(stop, depth)
    # Tolerance-eroded prism: an exact shared boundary is not intrusion.
    mouth = Mouth(axis, face + inward*tol, inward,
                  (sides[0]+tol, sides[1]-tol), (elevation[0]+tol, elevation[1]-tol))
    if depth <= 2*tol:
        return {"state": "mismatch", "reason": "insufficient_clear_depth", "photo_evidence": "not_tested"}
    obstacles = parts["obstacles"]
    report = inspect_void(mouth, depth-2*tol, [CellBox(p.lo, p.hi) for p in obstacles], [])
    intrusions = [obstacles[i].id for i in report["masonry_intrusions"]]
    return {"state": "mismatch" if intrusions else ("backed_bay_in_model" if back else "clear_sample_in_model"),
            "mouth": {"axis": axis, "inward": inward, "plane": face, "lateral": sides,
                      "elevation": elevation}, "depth": depth,
            "clear_width": sides[1]-sides[0], "clear_height": elevation[1]-elevation[0],
            "occluding_parts": intrusions, "photo_evidence": "not_tested", "exit_verified": False}


def inspect_assembly(variant: str, bindings: Mapping[str, Part | tuple[Part, ...]], *,
                     axis=0, inward=1, tolerance=.02):
    """Test local finite witnesses for one variant; missing data abstains.

    Distinct named slots and every supplied member of a repeated slot are
    checked. This method neither segments photos nor validates structural loads.
    For a bay, left/right refer to the low/high coordinate on the lateral axis.
    """
    if variant not in CATALOGUE or axis not in (0, 1) or inward not in (-1, 1) or not (
            isfinite(tolerance) and tolerance > 0):
        raise ValueError("Invalid variant or geometric settings")
    spec = CATALOGUE[variant]
    extras = set(bindings) - {s.name for s in spec.slots}
    if extras:
        raise ValueError(f"Unknown slots: {sorted(extras)}")
    parsed, seen, missing = {}, set(), []
    for slot in spec.slots:
        items = bindings.get(slot.name, ())
        items = (items,) if isinstance(items, Part) else tuple(items)
        if len(items) > 1 and not slot.many:
            raise ValueError(f"Non-repeatable slot: {slot.name}")
        if not items and slot.required:
            missing.append(slot.name)
        for part in items:
            if not _finite_part(part) or part.role not in slot.roles or part.id in seen:
                raise ValueError(f"Invalid role, witness or reused ID in slot: {slot.name}")
            seen.add(part.id)
        parsed[slot.name] = items
    rows = []
    required = {slot.name for slot in spec.slots if slot.required}
    for rule in spec.rules:
        a, b = parsed[rule.first], parsed[rule.second]
        if not a or not b:
            needed = (not a and rule.first in required) or (not b and rule.second in required)
            rows.append({"kind": rule.kind, "slots": (rule.first, rule.second),
                         "state": "unknown" if needed else "not_tested_optional", "reason": "missing_witness"})
        for p in a:
            for q in b:
                rows.append({"kind": rule.kind, "slots": (rule.first, rule.second),
                             "parts": (p.id, q.id), "part_evidence": (p.evidence, q.evidence),
                             "state": _rule_state(rule, p, q, tolerance)})
    void = _void(parsed, axis, inward, tolerance) if variant in {"covered_bay", "recess"} else None
    state = ("mismatch" if any(r["state"] == "mismatch" for r in rows) or
             (void and void["state"] == "mismatch") else
             "unknown" if missing or any(r["state"] == "unknown" for r in rows) or
             (void and void["state"] == "unknown") else "compatible_model_checks_only")
    return {"variant": variant, "family": spec.family, "state": state,
            "missing": missing, "relations": rows, "void": void,
            "not_certified": ("material_identity", "load_capacity", "route_completeness", "photo_match")}


AXES = ("visual", "proportions", "identity", "orientation", "relations",
        "voids", "construction", "multiview")
CRITICAL_AXES = frozenset({"identity", "orientation", "relations", "voids", "construction", "multiview"})


@dataclass(frozen=True)
class Observation:
    """A normalized benefit in [0,1] and the ID of an identical review protocol.

    ID must freeze camera, targets, reserved views/region and measurement method
    where relevant. It is not computed from the model being compared.
    """
    value: float
    group: str


def compare_reviews(baseline: Mapping[str, Observation | None],
                    candidate: Mapping[str, Observation | None], *, epsilon=.001):
    """Compare by separate axes. Never buy a critical loss with silhouette.

    A provisional result can support investigation, never promotion. Losing
    previously comparable critical evidence also blocks the candidate.
    """
    if not isfinite(epsilon) or not 0 <= epsilon < 1:
        raise ValueError("Invalid review tolerance")
    if (set(baseline) | set(candidate)) - set(AXES):
        raise ValueError("Unknown evaluation axis")
    rows = {}
    for axis in AXES:
        base, cand = baseline.get(axis), candidate.get(axis)
        if any(not isinstance(o, Observation) or not o.group.strip() or
               not isfinite(o.value) or not 0 <= o.value <= 1 for o in (base, cand) if o is not None):
            raise ValueError("Invalid review observation")
        d = cand.value-base.value if base is not None and cand is not None and base.group == cand.group else None
        state = ("unmatched_protocol" if base and cand else "unknown") if d is None else (
                 "gained" if d > epsilon else "lost" if d < -epsilon else "unchanged")
        rows[axis] = {"state": state, "delta": d}
    vetoes = [axis for axis in AXES if axis in CRITICAL_AXES and (
        rows[axis]["state"] == "lost" or
        baseline.get(axis) is not None and rows[axis]["delta"] is None)]
    unresolved = [axis for axis in AXES if rows[axis]["delta"] is None]
    improvement = any(r["state"] == "gained" for r in rows.values())
    regression = any(r["state"] == "lost" for r in rows.values())
    status = ("rejected" if vetoes else "unchanged_or_worse" if not improvement else
              "tradeoff" if regression else "provisional_improvement" if unresolved else "non_regression_gain")
    return {"status": status, "axes": rows, "critical_vetoes": vetoes,
            "unresolved": unresolved, "total_score": None}


@dataclass(frozen=True)
class ScaleCue:
    quantity: str
    witness_group: str
    model_length: float
    prior: Prior


def compatible_scale(cues):
    """Consensus bands against heterogeneous soft priors, without scale assignment.

    Related cues in a witness group never provide multiple independent votes;
    all intervals remain visible, including conflicts. Input geometry and prior
    provenance belong to the caller, not to this plausibility screen.
    """
    bands = {}
    for cue in cues:
        p = cue.prior
        if (not cue.quantity or not cue.witness_group or p.unit != "m" or p.quantity != cue.quantity
                or not all(isfinite(x) for x in (cue.model_length, p.minimum, p.maximum))
                or not (cue.model_length > 0 and 0 < p.minimum <= p.maximum)):
            raise ValueError("Expected finite positive lengths and matching meter prior")
        bands.setdefault(cue.witness_group, []).append((p.minimum/cue.model_length, p.maximum/cue.model_length))
    flat = [band for group in bands.values() for band in group]
    widest_min = max((x[0] for x in flat), default=None)
    narrowest_max = min((x[1] for x in flat), default=None)
    state = ("unknown" if not flat else "soft_conflict" if widest_min > narrowest_max else
             "one_group_only" if len(bands) == 1 else "soft_agreement")
    return {"groups": bands, "agreement": (widest_min, narrowest_max)
            if state in {"one_group_only", "soft_agreement"} else None,
            "state": state, "assign_metric_scale": False}


def propose_assemblies(parts, variants, *, axis=0, inward=1, budget=64, tolerance=.02):
    """Enumerate bounded hypotheses from already role-labeled local witnesses.

    This is mechanism inference, not visual detection. Pass a local part group,
    not an entire city/block, and use inspect_assembly for multi-member slots.
    Optional slots are deliberately unbound: an optional back face, brace or
    threshold may not be assigned indiscriminately just because one exists.
    Compatible cases are *alternatives*, not selected truths. The work budget
    caps assignments generated (including repetitions rejected by identity).
    """
    from itertools import product

    if type(budget) is not int or not 1 <= budget <= 4096:
        raise ValueError("Invalid proposal budget")
    parts = tuple(parts)
    if any(not _finite_part(p) for p in parts) or len({p.id for p in parts}) != len(parts):
        raise ValueError("Expected distinct finite parts")
    variants = tuple(dict.fromkeys(variants))
    if (not variants or any(v not in CATALOGUE for v in variants)
            or axis not in (0, 1) or inward not in (-1, 1)
            or not isfinite(tolerance) or tolerance <= 0):
        raise ValueError("Invalid proposed variants or geometry")
    parts = sorted(parts, key=lambda p:p.id)
    streams = {}
    for variant in variants:
        slots = tuple(s for s in CATALOGUE[variant].slots if s.required)
        pools = [tuple(p for p in parts if p.role in s.roles) or (None,) for s in slots]
        # Product is lazy; alternate variants so one large role pool cannot
        # monopolize the whole allowance.
        streams[variant] = (slots, product(*pools))
    rows, tested, truncated = [], 0, False
    by_variant = dict.fromkeys(variants, 0)
    while streams and not truncated:
        for variant in tuple(streams):
            slots, stream = streams[variant]
            choice = next(stream, None)
            if choice is None:
                del streams[variant]
                continue
            if tested >= budget:
                truncated = True
                break
            tested += 1
            by_variant[variant] += 1
            bindings = {s.name: p for s, p in zip(slots, choice, strict=True) if p is not None}
            if len({p.id for p in bindings.values()}) != len(bindings):
                continue
            review = inspect_assembly(variant, bindings, axis=axis, inward=inward, tolerance=tolerance)
            rows.append({"variant": variant, "bindings": {s: p.id for s,p in bindings.items()},
                         "review": review, "status": "inferred_hypothesis_only"})
    return {"hypotheses": rows, "assignments_examined": tested, "attempts_by_variant": by_variant, "truncated": truncated,
            "selected": None, "scope": "role hypotheses supplied, not inferred from pixels"}


def check_brace(ends, post: Part, beam: Part, *, tolerance=.02):
    """Require distinct finite diagonal endpoints and local post/beam contacts.

    No stiffness or capacity is implied. A caller must first identify actual
    member endpoints, not silently use arbitrary corners of a box.
    """
    if not (_finite_part(post) and post.role == "post" and _finite_part(beam)
            and beam.role == "beam" and post.id != beam.id and isfinite(tolerance) and tolerance > 0):
        raise ValueError("Expected post and beam witnesses")
    if len(ends) != 2 or any(len(p) != 3 or not all(isfinite(x) for x in p) for p in ends):
        raise ValueError("Expected two finite brace endpoints")
    a,b = sorted(ends, key=lambda v:v[2])
    if b[2]-a[2] <= tolerance or max(abs(a[i]-b[i]) for i in (0,1)) <= tolerance:
        return {"state":"mismatch", "reason":"not_a_diagonal"}
    def touch(p, box):
        return all(lo-tolerance <= x <= hi+tolerance for x,lo,hi in zip(p,box.lo,box.hi,strict=True))
    touches = (touch(a, post), touch(b, beam))
    return {"state": "compatible_model_checks_only" if all(touches) else "mismatch",
            "post_endpoint": touches[0], "beam_endpoint": touches[1], "strength_verified": False}
