"""Finite object-ID and depth witnesses for architecture; not a safety verdict.

Photo, owner and design expectations are inputs, not predictions. A ray miss
never turns an occluded or unknown part into measured free space.
"""
from collections import Counter
from math import dist, isfinite

STATES = ("solid", "void", "occluded", "unknown")
_KINDS = ("void", "solid", "mass", "opening", "parapet", "joint")


def _name(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value


def _real(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{label} must be finite")
    return float(value)


def _point(values):
    if not isinstance(values, (tuple, list)) or len(values) != 3:
        raise ValueError("ray endpoint must have three coordinates")
    return tuple(_real(value, "coordinate") for value in values)


def _names(values, label):
    if not isinstance(values, (tuple, list)):
        raise ValueError(f"{label} must be a list")
    names = tuple(_name(value, label) for value in values)
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate {label}")
    return names


def _hits(trace, start, end, span):
    hits = []
    objects = set()
    for hit in trace(start, end):
        d = _real(hit.get("distance"), "hit distance")
        obj = _name(hit.get("object"), "object")
        role = _name(hit.get("role"), "role")
        if not -1e-8 <= d <= span + 1e-8:
            raise ValueError("ray hit outside tested segment")
        if obj in objects:
            raise ValueError("trace must return nearest hit once per scene object")
        crossing = hit.get("crossing", "unknown")
        if crossing not in {"enter", "exit", "tangent", "unknown"}:
            raise ValueError("invalid crossing")
        objects.add(obj)
        hits.append({"object": obj, "role": role, "distance": min(span, max(0.0, d)),
                     "crossing": crossing})
    return sorted(hits, key=lambda x: (x["distance"], x["object"]))


def _one(kind, hit, objects, roles, state):
    if state == "occluded":
        return "sample_occluded", "unresolved"

    obscured = hit is not None and objects and hit["object"] not in objects
    if state == "unknown":
        if kind == "mass" and hit is not None and not obscured:
            return "unsupported_mass", "unresolved"
        return "sample_unknown", "unresolved"

    if state == "void":
        if obscured and kind == "mass":
            return "foreground_masks_target", "unresolved"
        if hit is None:
            return "void_clear_at_sample", "supports"
        return ("invented_wall_candidate" if kind == "mass" else "blocked_void"), "contradicts"

    # Don't inspect the role of an opening hidden behind a different object.
    if obscured:
        return "foreground_masks_target", "unresolved"
    if kind == "opening":
        if hit is None:
            return "opening_missing_at_sample", "contradicts"
        if hit["role"] in {"unresolved_aperture", "unknown", "unclassified"}:
            return "opening_role_unresolved", "unresolved"
        if hit["role"] not in roles:
            return "opening_role_mismatch", "contradicts"
        return "opening_role_matches_sample", "supports"
    if kind == "parapet":
        if hit is None or hit["role"] not in roles:
            return "parapet_gap", "contradicts"
        return "parapet_present_at_sample", "supports"
    return ("solid_present_at_sample", "supports") if hit else ("solid_missing", "contradicts")


def _joint(trace, start, end, hits, span, tolerance, objects, state):
    """Compare two boundary crossings along a line between interior points.

    Start and end must be strictly inside the intended endpoints. One
    contact probe cannot prove a face-wide joint or a load path.
    """
    if state != "solid":
        return ("sample_occluded" if state == "occluded" else "joint_not_established"), "unresolved", None
    reverse = _hits(trace, end, start, span)
    left = next((h for h in hits if h["object"] == objects[0]), None)
    right = next((h for h in reverse if h["object"] == objects[1]), None)
    if left is None or right is None:
        return "joint_endpoint_missing", "contradicts", None
    if any(h["crossing"] in {"enter", "tangent"} for h in (left, right)):
        return "joint_anchor_unverified", "unresolved", None
    gap = span - left["distance"] - right["distance"]
    if gap > tolerance:
        return "joint_gap", "contradicts", gap
    if gap < -tolerance:
        return "joint_overlap", "contradicts", gap
    return "joint_contact_at_sample", "supports", gap


def inspect_scene(spec, trace):
    """Compare finite test rays to mesh traces. No code-compliance verdict.

    Check fields: id, kind, rays, optional objects/roles/tolerance. Each ray
    has start and end, state, source, and optional source_kind (geometry,
    photo or owner). Opening needs expected roles, joint needs the two
    ordered endpoints. Trace returns nearest crossing per named mesh.
    Repeated rays in a single photo are not distinct photo sources.
    """
    results = []
    ids = set()
    for check in spec.get("checks", []):
        check_id = _name(check.get("id"), "check id")
        kind = check.get("kind")
        if check_id in ids or kind not in _KINDS:
            raise ValueError("duplicate check id or unknown check kind")
        ids.add(check_id)
        objects = _names(check.get("objects", ()), "object")
        roles = _names(check.get("roles", ("parapet",) if kind == "parapet" else ()), "role")
        if (kind == "joint" and len(objects) != 2) or (kind == "opening" and not roles):
            raise ValueError("joint needs two objects; opening needs expected roles")
        tolerance = _real(check.get("tolerance", .015), "tolerance")
        if tolerance < 0:
            raise ValueError("negative tolerance")
        samples = []
        for ray in check.get("rays", []):
            state = ray.get("state")
            if state not in STATES:
                raise ValueError("unknown occupancy state")
            source = _name(ray.get("source"), "source")
            source_kind = ray.get("source_kind", "geometry")
            if source_kind not in {"photo", "owner", "geometry"}:
                raise ValueError("unknown source kind")
            start, end = _point(ray.get("start")), _point(ray.get("end"))
            span = dist(start, end)
            if not 1e-8 < span < float("inf"):
                raise ValueError("invalid ray length")
            hits = _hits(trace, start, end, span)
            nearest = hits[0] if hits else None
            if kind == "joint":
                code, verdict, gap = _joint(trace, start, end, hits, span, tolerance, objects, state)
            else:
                code, verdict = _one(kind, nearest, objects, roles, state)
                gap = None
            result = {"source": source, "source_kind": source_kind, "state": state,
                      "nearest": nearest, "code": code, "verdict": verdict}
            if gap is not None:
                result["gap_along_probe"] = gap
            if "sample" in ray:
                result["sample"] = _name(ray["sample"], "sample")
            samples.append(result)
        counts = Counter(s["verdict"] for s in samples)
        scopes = sorted({s["source"] for s in samples if s["source_kind"] == "photo"
                         and s["verdict"] != "unresolved"})
        overall = ("contradiction_at_sample" if counts["contradicts"] else
                   "incomplete" if counts["unresolved"] else
                   "supported_at_samples" if counts["supports"] else "not_assessed")
        results.append({"id": check_id, "kind": kind, "status": overall,
                        "counts": {key: counts[key] for key in ("supports", "contradicts", "unresolved")},
                        "distinct_photo_sources": scopes, "samples": samples})
    counts = Counter(s["code"] for r in results for s in r["samples"])
    return {"schema": "functional-inspection.v1", "metric": False,
            "checks": results, "issue_counts": dict(sorted(counts.items()))}
