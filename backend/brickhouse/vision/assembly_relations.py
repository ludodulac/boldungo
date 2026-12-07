"""Role-aware geometric witnesses for provisional architectural assemblies.

Inputs are normalized, finite axis-aligned witness boxes, not envelopes of
non-convex parts. An opening is a witness for an aperture, not solid material.
Outputs describe conditional geometry, not structural or safety validation.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

Vec3 = tuple[float, float, float]
_EVIDENCE = {"assumed": 0, "inferred": 1, "observed": 2}
_LEVELS = {"floor", "landing", "deck", "ground"}
_RULES = {
    "hosted_in": ({"window", "door"}, {"wall"}),
    "serves_level": ({"window"}, _LEVELS - {"ground"}),
    "meets_level": ({"stair_lower_endpoint", "stair_upper_endpoint"}, _LEVELS),
    "walkable_threshold": ({"door"}, _LEVELS),
    "supports": ({"post"}, {"beam"}),
    "founded_on": ({"post"}, {"ground", "foundation"}),
    "guards": ({"parapet", "guardrail"}, {"floor", "landing", "deck", "stair_flight"}),
    "borne_by": ({"roof"}, {"wall", "beam"}),
}
_AUTO_MODES = (*_RULES, "beam_supports_deck")
_UNIQUE_MODES = {"hosted_in", "serves_level", "meets_level"}


@dataclass(frozen=True)
class Part:
    id: str
    role: str
    lo: Vec3
    hi: Vec3
    evidence: str = "assumed"


@dataclass(frozen=True)
class Link:
    a: str
    b: str
    mode: str
    evidence: str = "assumed"


def _spec(mode, a, b):
    if mode == "beam_supports_deck" or (mode == "supports" and a.role == "beam"):
        return a.role == "beam" and b.role == "deck"
    source, target = _RULES[mode]
    return a.role in source and b.role in target


def _overlap(a, b):
    return [min(x, y)-max(u, v) for x, y, u, v in zip(a.hi, b.hi, a.lo, b.lo, strict=True)]


def _side_separation(a, b, axis):
    return max(a.lo[axis]-b.hi[axis], b.lo[axis]-a.hi[axis])


def _walk_connection(overlap, tol):
    # Positive footprint in both dimensions OR a useful abutting edge. Never
    # infer access just from near-equal height or point/corner contact.
    return min(overlap[:2]) >= -tol and max(overlap[:2]) > 2*tol


def _classify(a, b, mode, tol, transition_tol):
    o = _overlap(a, b)
    if mode == "hosted_in":
        normal = min(range(2), key=lambda k: b.hi[k]-b.lo[k])
        u = 1-normal
        plausible = (
            o[normal] >= -tol and
            b.lo[u]-tol <= a.lo[u] <= a.hi[u] <= b.hi[u]+tol and
            b.lo[2]-tol <= a.lo[2] <= a.hi[2] <= b.hi[2]+tol
        )
        return ("compatible" if plausible else "mismatch",
                {"wall_normal_axis": normal, "normal_overlap": o[normal],
                 "void_not_verified": True})

    if mode in {"serves_level", "walkable_threshold", "meets_level"}:
        gap = a.lo[2]-b.hi[2]
        details = {"level_difference": gap, "footprint_overlap": o[:2]}
        if not _walk_connection(o, tol):
            return "mismatch", {**details, "reason": "disconnected_footprint"}
        if mode == "serves_level":
            plausible = -tol <= gap <= max(2*(a.hi[2]-a.lo[2]),tol)
            return ("unknown" if plausible else "mismatch",
                    {**details, "reason": "window_sill_offset_does_not_identify_floor"})
        return ("compatible" if abs(gap)<=transition_tol else "mismatch",
                {**details, "reason": "modeled_transition_only" if abs(gap)<=transition_tol else "elevation_step",
                 "maximum_assumed_transition": transition_tol})

    if mode == "guards":
        axis = min(range(2), key=lambda k: a.hi[k]-a.lo[k])
        span_axis = 1-axis
        gap = _side_separation(a,b,axis)
        span = max(0.,o[span_axis])
        fraction = min(1.,span/(b.hi[span_axis]-b.lo[span_axis]))
        base_gap = a.lo[2]-b.hi[2]
        # An offset rail or a rail embedded deep inside the deck isn't a
        # plausible side protection merely because the boxes intersect.
        near_edge = min(abs(a.lo[axis]-b.lo[axis]), abs(a.hi[axis]-b.hi[axis]),
                        abs(a.hi[axis]-b.lo[axis]), abs(a.lo[axis]-b.hi[axis])) <= tol
        compatible = near_edge and gap<=tol and abs(base_gap)<=tol and span>2*tol
        return ("compatible" if compatible else "mismatch",
                {"guarded_span_fraction_of_edge": fraction, "side_separation": gap,
                 "base_difference":base_gap, "edge_axis":span_axis,
                 "full_route_or_adequacy_not_verified":True})

    if mode == "supports" and a.role in {"post","beam"}:
        gap = b.lo[2]-a.hi[2]
    else:
        gap = a.lo[2]-b.hi[2]
    footprint = [max(0.,d) for d in o[:2]]
    return ("compatible" if abs(gap)<=tol and min(footprint)>tol else "mismatch",
            {"contact_difference":gap, "bearing_spans":footprint,
             "load_capacity_not_verified":True})


def infer_relationships(parts, *, links=(), tolerance=.01, transition_tolerance=None):
    """Investigate geometric candidates and multi-part paths.

    Explicit links constrain nothing by fiat: they add a candidate to test.
    Per-part evidence is separate from the evidence that a relation exists.
    Empty/missing witnesses abstain. Same-height but disconnected assemblies
    do not pass. No automatic observations or physical certifications.
    """
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("Invalid relation tolerance")
    if transition_tolerance is None:
        transition_tolerance = tolerance
    if not isfinite(transition_tolerance) or transition_tolerance <= 0:
        raise ValueError("Invalid walking transition tolerance")
    by_id = {}
    for p in parts:
        if (not p.id or p.id in by_id or p.evidence not in _EVIDENCE or
            len(p.lo) != 3 or len(p.hi) != 3 or
            any(not isfinite(l) or not isfinite(h) or h<=l for l,h in zip(p.lo,p.hi,strict=True))):
            raise ValueError("Parts need unique IDs, valid evidence and finite positive boxes")
        by_id[p.id] = p

    chosen = {}
    for row in links:
        if row.mode not in _RULES or row.evidence not in _EVIDENCE or row.a == row.b:
            raise ValueError("Invalid relation hypothesis")
        key = (row.a,row.b,row.mode)
        if key in chosen:
            raise ValueError("Duplicate explicit relation hypothesis")
        chosen[key] = row.evidence

    ordered=sorted(by_id.values(),key=lambda p:p.id)
    for mode in _AUTO_MODES:
        normalized = "supports" if mode == "beam_supports_deck" else mode
        for a in ordered:
            for b in ordered:
                if a.id==b.id or not _spec(mode,a,b):
                    continue
                # Automatic candidates that are clearly remote add no
                # information; an explicit candidate always appears.
                separation = _side_separation(a,b,0), _side_separation(a,b,1)
                if max(separation)<=tolerance:
                    chosen.setdefault((a.id,b.id,normalized),None)

    result=[]
    for (aid,bid,mode), asserted in sorted(chosen.items()):
        a,b = by_id.get(aid),by_id.get(bid)
        row = {"a":aid,"b":bid,"mode":mode,"supplied_evidence":asserted}
        if a is None or b is None:
            result.append({**row,"state":"unknown","evidence":None,"reason":"missing_witness"})
            continue
        row["part_evidence"]=[a.evidence,b.evidence]
        if not _spec(mode,a,b):
            result.append({**row,"state":"unknown","evidence":None,"reason":"unsupported_role_combination"})
            continue
        state,detail = _classify(a,b,mode,tolerance,transition_tolerance)
        supported_at_most = min(a.evidence,b.evidence,asserted or "inferred",key=_EVIDENCE.get)
        if state=="unknown" and mode=="serves_level" and asserted=="observed":
            # A witnessed assignment can resolve an otherwise geometrically
            # ambiguous sill-to-floor association, but not a mismatch.
            state="compatible"
        evidence = supported_at_most if state=="compatible" else None
        cert = state=="compatible" and evidence=="observed"
        result.append({**row,"state":state,"evidence":evidence,"directly_asserted":asserted=="observed",
                       "observed_relation_supported":cert,**detail})

    choices={}
    for row in result:
        if row["mode"] in _UNIQUE_MODES and row["state"]=="compatible":
            choices.setdefault((row["a"],row["mode"]),[]).append(row)
    for row in result:
        viable = choices.get((row["a"],row["mode"]),[])
        row["identity_selection"] = ("ambiguous_candidates" if len(viable)>1 else
                                     "one_compatible_candidate_not_certified" if len(viable)==1 else
                                     "not_applicable" if row["mode"] not in _UNIQUE_MODES else
                                     "abstain")

    valid=[r for r in result if r["state"]=="compatible"]
    chains=[]
    for post in (p for p in ordered if p.role=="post"):
        base=[r for r in valid if r["a"]==post.id and r["mode"]=="founded_on"]
        beam=[r for r in valid if r["a"]==post.id and r["mode"]=="supports"]
        for beam_link in beam:
            deck=[r for r in valid if r["a"]==beam_link["b"] and r["mode"]=="supports"]
            for low in base:
                for high in deck:
                    chains.append({"kind":"ground_post_beam_deck",
                                   "parts":[low["b"],post.id,beam_link["b"],high["b"]],
                                   "evidence":min(low["evidence"],beam_link["evidence"],high["evidence"],key=_EVIDENCE.get),
                                   "scope":"geometric chain, not bearing certification"})
    unresolved={p.id for p in ordered if p.role in {"post","roof","door","window","parapet","guardrail",
                                                "stair_lower_endpoint","stair_upper_endpoint"}}
    unresolved -= {r["a"] for r in valid}
    return {"relations":result,"chains":chains,"parts_without_compatible_relation":sorted(unresolved),
            "scope":"model hypotheses only; not measurements, safety, structural capacity or building certification"}
