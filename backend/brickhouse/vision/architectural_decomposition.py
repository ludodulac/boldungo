"""Revisable architectural hypotheses over photo observations.

Neither detector votes nor common ancestry establish identity, ownership,
physical attachment, dimensions, or building-code compliance.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Final

from brickhouse.functional_knowledge import CLUES
from brickhouse.scene.architectural_priors import OpeningPriorQuery, france_residential_opening_priors_v01

# Shape, possible materials, likely use, orientation, relevant dimensions.
# All of these are priors/questions, never attributes measured from a photo.
CATALOG: Final = {
    "wall": ("plane or bounded masonry volume", ("render", "masonry", "cladding"), "enclose or divide", "vertical candidate", ("span", "height", "thickness")),
    "window": ("framed recess or glazing", ("glass", "painted frame"), "daylight or ventilation", "within host surface", ("clear width", "clear height", "sill offset")),
    "door": ("framed opening and potential threshold", ("wood", "metal", "glass"), "passage", "within host surface", ("clear width", "clear height", "threshold offset")),
    "roof": ("one or more bounded covering planes", ("slate", "zinc", "tile", "membrane"), "weather protection", "level/sloping candidate", ("span", "pitch", "rise")),
    "roof_edge": ("line at a covering boundary", ("metal", "slate", "wood trim"), "terminate covering", "follows roof boundary", ("length", "overhang", "section")),
    "parapet": ("continuous raised solid edge", ("masonry", "concrete", "cladding"), "edge enclosure or protection", "often upright along edge", ("height", "thickness", "extent")),
    "step": ("tread/riser or repeated edges", ("concrete", "masonry", "wood"), "change walking level", "tread roughly horizontal", ("rise", "going", "clear width")),
    "landing": ("bounded horizontal transfer surface", ("concrete", "masonry", "wood"), "transfer between routes or levels", "level candidate", ("extent along path", "clear width", "level")),
    "guardrail": ("open or solid boundary with top edge", ("wood", "metal", "glass"), "protect a raised route edge", "uprights or panel on edge", ("height", "post spacing", "span")),
    "deck": ("bounded walking plane; boards may be visible", ("wood", "composite", "paving"), "outdoor walking or use surface", "level or drainage pitch", ("width", "depth", "surface level")),
    "post": ("slender member with two possible end contacts", ("wood", "metal", "concrete"), "support, join, or delineate", "often upright", ("section", "length", "spacing")),
    "brace": ("diagonal member between two junctions", ("wood", "metal"), "possible stiffening", "diagonal candidate", ("section", "length", "angle")),
    "sidewalk": ("strip following route and curb/boundary", ("pavers", "concrete", "asphalt"), "pedestrian circulation", "follows local grade", ("width", "level change", "slope")),
    "terrain": ("possibly discontinuous surface", ("soil", "grass", "paving"), "site and approach", "local grade only", ("elevation", "slope", "level break")),
    "unknown": ("unknown", (), "unresolved", "unknown", ()),
}

# Compatibility is functional possibility rather than a bearing/signoff test.
RULES: Final = {
    "opens_in": ({"window", "door"}, {"wall", "roof"}),
    "threshold_to": ({"door", "step", "landing", "deck"}, {"landing", "deck", "sidewalk", "step", "terrain", "door"}),
    "edge_of": ({"roof_edge", "parapet", "guardrail"}, {"roof", "deck", "landing", "step", "wall"}),
    "supported_by": ({"deck", "landing", "roof", "step", "guardrail", "parapet", "post"}, {"post", "wall", "terrain", "landing", "deck"}),
    "braces": ({"brace"}, {"post", "deck", "wall"}),
    "follows_grade": ({"sidewalk"}, {"terrain"}),
    "same_element": (set(CATALOG), set(CATALOG)),
    "possible_identity": (set(CATALOG), set(CATALOG)),
    "separate_building": (set(CATALOG), set(CATALOG)),
    "adjacent": (set(CATALOG), set(CATALOG)),
}
ROLE_CUES: Final = {
    "daylight_glazing": "window",
    "raised_sill": "window",
    "through_opening_to_room": "door",
    "walkthrough_threshold": "door",
    "repeated_access_treads": "step",
    "intermediate_horizontal_transfer": "landing",
    "horizontal_route_surface": "landing",
    "walkable_outdoor_area": "deck",
}
ASPECTS: Final = frozenset({"shape", "material", "function", "orientation", "proportion", "dimension", "ownership", "relation", "role"})
STATUS: Final = frozenset({"observed", "inferred", "proposed", "prior", "unknown"})
LINK_ONLY = frozenset({"possible_identity", "adjacent", "separate_building"})


@dataclass(frozen=True)
class Evidence:
    id: str
    source: str
    statement: str
    confid: str = "observed"
    aspect: str | None = None
    supports: tuple[str, ...] = ()
    contradicts: tuple[str, ...] = ()


@dataclass(frozen=True)
class Part:
    id: str
    view: str
    hypotheses: tuple[str, ...]
    evidence: tuple[Evidence, ...] = ()
    owner: str | None = None
    box: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class Relation:
    source: str
    target: str
    kind: str
    evidence: tuple[Evidence, ...] = ()


def _check_evidence(items):
    for e in items:
        if not e.id or not e.source or not e.statement or e.confid not in STATUS or (e.aspect is not None and e.aspect not in ASPECTS):
            raise ValueError(f"Invalid evidence {e}")
        if (set(e.supports) | set(e.contradicts)) - CATALOG.keys():
            raise ValueError("Evidence role outside catalogue")


def _owners(a, b):
    # Unknown does not inherit ownership from a neighbour or same-looking patch.
    return a.owner is not None and b.owner is not None and a.owner != b.owner


def _role_vote(e, role):
    if e.confid not in {"observed", "inferred"}:
        return 0
    weight = 2 if e.confid == "observed" else 1
    cue = ROLE_CUES.get(e.statement) if e.statement in CLUES else None
    good = role in e.supports or cue == role
    bad = role in e.contradicts
    return weight * (good - bad)


def _relation_status(rel, a, b, first, second):
    if rel.kind in LINK_ONLY:
        return "context_only"
    if _owners(a, b):
        return "ownership_conflict"
    if "unknown" in (first, second):
        return "unresolved_role"
    expected_a, expected_b = RULES[rel.kind]
    compatible = first in expected_a and second in expected_b
    if rel.kind == "same_element":
        compatible = first == second and a.view != b.view
    if not compatible:
        return "role_conflict"
    if not any(e.confid == "observed" for e in rel.evidence):
        return "connection_unverified"
    return "candidate_reobserved"


def _dimensional_context(role, catalogue, evidence):
    if catalogue != "FR_residential_openings":
        return []
    glazed = any(e.statement=="transparent_door_leaf" and e.confid in {"observed","inferred"} for e in evidence)
    if role=="window" or (role=="door" and glazed):
        priors=france_residential_opening_priors_v01(OpeningPriorQuery(
            semantic_type="window" if role=="window" else "door_or_glazed_door"))
        return [{"dimension":p.dimension,"range_m":[p.min_m,p.max_m],"typical_m":p.typical_m,
                 "context":p.provenance.context,"resource":p.provenance.reference,
                 "observation":False,"used_for_geometry":False} for p in priors]
    return []


def decompose(parts, relations, *, previous=None, beam_width=24, max_variants=4, catalogue_context=None):
    """Expand, compare and audit bounded compatible role assignments.

    Evidence originating from the same observation source is capped (including
    duplicate model crops). Passing relations only ranks hypotheses; no
    attachment, dimensions or ownership are installed on the source graph.
    A later invocation with previous=report records questions that reopen
    after gains, contradictions, removals or changed dependencies.
    """
    if catalogue_context not in (None,"FR_residential_openings"):
        raise ValueError("Unrecognized opt-in catalogue context")
    parts, relations = tuple(parts), tuple(relations)
    if not 1 <= max_variants <= beam_width <= 256:
        raise ValueError("Use bounded positive variant counts")
    by_id = {}
    local = {}
    for p in parts:
        if p.id in by_id or not p.id or not p.view:
            raise ValueError("Expected distinct nonempty part and view labels")
        if not p.hypotheses or set(p.hypotheses) - CATALOG.keys():
            raise ValueError("Provide known nonempty role candidates")
        if p.box is not None and (len(p.box) != 4 or not all(isfinite(x) for x in p.box)
                                 or not (p.box[0] < p.box[2] and p.box[1] < p.box[3])):
            raise ValueError("Expected a finite nonempty box")
        _check_evidence(p.evidence)
        by_id[p.id] = p
        domains = tuple(sorted(set(p.hypotheses) | {"unknown"}))
        scores = {}
        for role in domains:
            votes = {}
            for e in p.evidence:
                vote = _role_vote(e,role)
                low,high = votes.get(e.source,(0,0))
                votes[e.source] = (min(low,vote),max(high,vote))
            scores[role] = (0 if role == "unknown" else .25) + sum(sum(v) for v in votes.values())
        non_unknown=[r for r in scores if r!="unknown"]
        if len(non_unknown)>1 and all(scores[r]<=.25 for r in non_unknown):
            # A dark rectangle (or a label repeatedly proposed without a
            # discriminating clue) does not turn alphabetically into a door.
            scores["unknown"]=.26
        local[p.id] = scores
    neighbors = {key: [] for key in by_id}
    signatures = set()
    for rel in relations:
        sig = (rel.source, rel.target, rel.kind)
        if rel.kind not in RULES or rel.source not in by_id or rel.target not in by_id or rel.source == rel.target or sig in signatures:
            raise ValueError(f"Unknown, duplicate or invalid graph relation {sig}")
        signatures.add(sig)
        _check_evidence(rel.evidence)
        neighbors[rel.source].append(rel)
        neighbors[rel.target].append(rel)
    order = sorted(by_id, key=lambda key: (-len(neighbors[key]),len(local[key]),key))
    beam = [(0., {})]
    for key in order:
        expanded = []
        for score, assigned in beam:
            for role, prior in local[key].items():
                branch = {**assigned, key: role}
                bonus = 0.
                for r in neighbors[key]:
                    if r.source not in branch or r.target not in branch:
                        continue
                    status = _relation_status(r,by_id[r.source],by_id[r.target],branch[r.source],branch[r.target])
                    # Compatibility alone cannot resolve a role: only an
                    # observed link can help it, and ownership remains separate.
                    observed = any(e.confid=="observed" for e in r.evidence)
                    bonus += {"candidate_reobserved":.75, "role_conflict":-1.25 if observed else -.25}.get(status,0.)
                expanded.append((score+prior+bonus, branch))
        beam = sorted(expanded,key=lambda row:(-row[0],tuple(sorted(row[1].items()))))[:beam_width]
    candidates = []
    for score, selection in beam[:max_variants]:
        audit = []
        for r in relations:
            a,b = by_id[r.source],by_id[r.target]
            state = _relation_status(r,a,b,selection[a.id],selection[b.id])
            audit.append({"source":a.id,"target":b.id,"kind":r.kind,"status":state,
                          "evidence_ids":sorted({e.id for e in r.evidence}),
                          "observation_sources":sorted({e.source for e in r.evidence}),
                          "physical_attachment_validated":False})
        candidates.append({"score":score,"parts":selection,"audit":audit,"geometric_replacement_authorized":False})
    chosen = candidates[0]["parts"]
    previous = previous or {}
    before = previous.get("parts",{})
    reopened = set()
    records = {}
    for key,p in by_id.items():
        record_prior = {}
        for role in sorted(local[key]):
            shape,mats,fn,orient,dims=CATALOG[role]
            record_prior[role]={"shape":shape,"possible_materials":list(mats),"function":fn,"orientation":orient,
                                "dimensions_to_check":list(dims),"dimension_units":None,
                                "status":"qualitative_prior_not_measurement",
                                "optional_catalogue_ranges":_dimensional_context(role,catalogue_context,p.evidence)}
        signature = sorted((e.id,e.source,e.statement,e.confid,e.aspect or "",list(e.supports),list(e.contradicts))
                           for e in p.evidence)
        records[key] = {"view":p.view,"owner_hypothesis":p.owner,"ownership_inferred_from_proximity":False,
                        "preferred_role":chosen[key],"alternatives":sorted(local[key]),
                        "interpretive_priors":record_prior,"stance":"provisional","metric_validated":False,
                        "evidence_signature":[list(x) for x in signature]}
        if previous and (key not in before or any(records[key][k]!=before[key].get(k)
                 for k in ("preferred_role","owner_hypothesis","evidence_signature","alternatives"))):
            reopened.add(key)
    audit = candidates[0]["audit"]
    if previous:
        def other(rows):
            return {(r["source"],r["target"],r["kind"]):r for r in rows}
        old,new = other(previous.get("audit",())),other(audit)
        for signature in old.keys() | new.keys():
            if old.get(signature)!=new.get(signature):
                reopened.update(signature[:2])
        # Transitively re-open linked architectural questions while leaving
        # adjacency / possible identities as alternatives, never constraints.
        visit = list(reopened)
        for key in visit:
            for rel in neighbors.get(key,()):
                if rel.kind in LINK_ONLY:
                    continue
                dependent = rel.target if rel.source==key else rel.source
                if dependent not in reopened:
                    reopened.add(dependent)
                    visit.append(dependent)
    return {"parts":records,"candidates":candidates,"audit":audit,"reevaluate":sorted(reopened),
            "unresolved":[x for x in audit if x["status"]!="candidate_reobserved"],
            "metric_validated":False,"structural_or_code_compliance":False,
            "graph_role":"Photo hypotheses only; not canonical geometry or the LEGO profile."}
