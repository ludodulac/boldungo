"""Generate architectural investigations from measured cues and mesh conflicts.

No prepared questions, target IDs, owner annotations or image dimensions are
required. Inputs describe *observations*; this module neither recognises objects in
pixels itself nor calibrates its evidence weights as probabilities.
"""
from collections import Counter, defaultdict
from collections.abc import Mapping
from math import dist, exp, isfinite

from .architectural_questions import _identifier, rank_questions

# property: family, question/impact, prompt, option: French label and signed cue weights.
# Signs are generic architectural relationships, not trained likelihoods.
_RULES = {
    "role": ("opening", "access", "access", "Quelle ouverture vois-tu à cet endroit ?", {
        "door": ("Une porte", {"base_at_walk_level": 2, "raised_sill": -2, "full_height_glazing": -1}),
        "french_door": ("Une porte-fenêtre", {"base_at_walk_level": 2, "raised_sill": -2, "full_height_glazing": 1}),
        "window": ("Une fenêtre", {"base_at_walk_level": -2, "raised_sill": 2}),
    }),
    "layout": ("stair", "shape", "topology", "Quel parcours suit cet escalier ?", {
        "straight": ("Tout droit", {"change_of_direction": -2}),
        "L": ("Un quart de tour", {"change_of_direction": 2, "opposite_flights": -2}),
        "U": ("Un demi-tour", {"change_of_direction": 2, "opposite_flights": 2}),
    }),
    "reaches_ground": ("stair", "occupancy", "support", "Qu’y a-t-il sous la volée d’escalier ?", {
        "to_grade": ("Un mur qui descend jusqu’au sol", {"masonry_to_grade": 2, "free_space": -2}),
        "raised": ("Un espace libre ou sur supports ponctuels", {"masonry_to_grade": -2, "free_space": 2}),
    }),
    "parapet": ("stair", "continuity", "topology", "Le parapet suit-il tout le passage indiqué ?", {
        "continuous": ("Parapet continu", {"parapet_continuous": 2}),
        "partial": ("Parapet interrompu", {"parapet_continuous": -2}),
    }),
    "edge": ("terrace", "shape", "shape", "Quel est le contour du bord indiqué ?", {
        "square": ("Bord à angle droit", {"oblique_edge": -2, "extra_corner": -2}),
        "oblique": ("Un seul bord oblique", {"oblique_edge": 2, "extra_corner": -2}),
        "chamfer": ("Un coin coupé entre deux bords", {"extra_corner": 2}),
    }),
    "support": ("terrace", "support", "support", "Où est placé le poteau de cette terrasse ?", {
        "near_corner": ("Près du coin extérieur", {"post_at_corner": 2}),
        "estimated": ("En retrait du coin", {"post_at_corner": -2}),
    }),
    "underside": ("terrace", "occupancy", "topology", "Qu’y a-t-il sous cette terrasse ?", {
        "clear": ("De l’espace libre entre les supports", {"underdeck_clear": 2}),
        "enclosed": ("Un volume fermé", {"underdeck_clear": -2}),
    }),
    "guardrail": ("terrace", "continuity", "topology", "Le garde-corps est-il continu sur ce bord ?", {
        "continuous": ("Garde-corps continu", {"guard_continuous": 2}),
        "partial": ("Garde-corps interrompu", {"guard_continuous": -2}),
    }),
    "occupancy": ("volume", "occupancy", "topology", "Qu’est-ce qui occupe l’emplacement indiqué ?", {
        "solid": ("Une partie pleine de ce bâtiment", {"observed_face": 2, "free_space": -2,
                   "foreground_occludes": -1, "neighbor_boundary": -2}),
        "void": ("Un espace libre", {"observed_face": -1, "free_space": 3}),
        "occluded": ("Un obstacle masque cette zone", {"foreground_occludes": 2}),
        "neighbor": ("Une construction voisine", {"neighbor_boundary": 3}),
    }),
}

# Multiple names can describe the same measured architectural relationship
# (e.g. low threshold and lack of an elevated sill). Give that relation one
# vote per hypothesis, rather than one vote for each extraction method.
_CORRELATED_CUES = {"base_at_walk_level": "opening_height_relation",
                    "raised_sill": "opening_height_relation"}

_CONFLICT_PROPERTIES = {
    "opening_missing_at_sample": ("role",), "opening_role_mismatch": ("role",),
    "opening_role_unresolved": ("role",), "threshold_mismatch": ("role",),
    "parapet_gap": ("parapet", "guardrail"), "rail_gap": ("parapet", "guardrail"),
    "blocked_void": ("underside", "occupancy", "reaches_ground"),
    "invented_wall_candidate": ("underside", "occupancy", "reaches_ground"),
    "unsupported_mass": ("underside", "occupancy", "reaches_ground"),
    "landing_mismatch": ("layout",), "footprint_mismatch": ("edge",),
    "support_mismatch": ("support", "reaches_ground"),
}
_FAMILIES = {
    "opening": {"function": "deliver access, daylight or ventilation",
                "parts": ["frame", "leaf", "threshold_or_sill"],
                "relations": ["host_wall", "floor_or_deck"]},
    "stair": {"function": "connect walkable levels",
              "parts": ["flights", "treads", "landing", "parapet", "bearing"],
              "relations": ["start_level", "finish_level", "accessible_route", "ground"]},
    "terrace": {"function": "provide a raised walkable exterior surface",
                "parts": ["deck", "outline", "guardrail", "beam", "post", "brace"],
                "relations": ["access_opening", "host_wall", "support", "ground"]},
    "volume": {"function": "separate solid, free and unobserved volumes",
               "parts": ["visible_faces", "occlusion_boundary"],
               "relations": ["target_building", "neighbor", "foreground"]},
}


def _real(value, name, lo=None, hi=None):
    if (type(value) not in (int, float) or not isfinite(value)
            or (lo is not None and value < lo) or (hi is not None and value > hi)):
        raise ValueError(f"{name} must be finite and in range")
    return float(value)


def _photo(row):
    view = row.get("view")
    if view is not None:
        _identifier(view)
    box = row.get("bbox")
    if box is None:
        return None
    if view is None or not isinstance(box, (list, tuple)) or len(box) != 4:
        raise ValueError("a photo region needs a view and four normalized bounds")
    x0, y0, x1, y1 = (_real(v, "bbox", 0, 1) for v in box)
    if x0 >= x1 or y0 >= y1:
        raise ValueError("empty photo region")
    return {"view": view, "bbox": [x0, y0, x1, y1]}


def _bounded_id(object_id, prop):
    """Stable question identifier valid even for long source identifiers."""
    from hashlib import sha256
    stem = f"{object_id}.{prop}"
    return stem if len(stem) <= 80 else f"{stem[:62]}.{sha256(stem.encode()).hexdigest()[:16]}"


def _validate_measure(value):
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("measurement keys must be strings")
        return {key: _validate_measure(value[key]) for key in sorted(value)}
    if isinstance(value, (tuple, list)):
        return [_validate_measure(row) for row in value]
    if type(value) is float:
        _real(value, "measurement")
    elif type(value) not in (str, bool, int) and value is not None:
        raise ValueError("measurement must be JSON data")
    return value


def _feature_index(observations, objects):
    by_object = defaultdict(lambda: defaultdict(dict))
    features = {key for rule in _RULES.values() for option in rule[4].values() for key in option[1]}
    for row in observations:
        target = row["object_id"]
        feature = row["feature"]
        if target not in objects or feature not in features:
            raise ValueError("unknown object or architectural feature")
        _identifier(row["view"])
        # Optional identity for image derivatives, burst frames, and predictions
        # of different models on the same RGB image.
        group = _identifier(row.get("source_group", row["view"]))
        value = _real(row["value"], "feature value", 0, 1)
        quality = _real(row.get("quality", 1), "feature quality", 0, 1)
        photo = _photo(row)
        measure = _validate_measure(row.get("measure"))
        if quality == 0:
            continue
        key = (quality, abs(value - .5))
        old = by_object[target][feature].get(group)
        if old is None or key > old[0]:
            by_object[target][feature][group] = (key, value, photo, row["view"], measure)
        elif key == old[0] and value != old[1]:
            # Equally strong but mutually contradictory readouts in one view:
            # cannot serve as opposing independent votes.
            by_object[target][feature][group] = (key, .5, None, min(old[3], row["view"]), None)
        elif key == old[0] and value == old[1] and value != .5:
            order = lambda p, v, m: (p is None, v, tuple(p["bbox"]) if p else (), str(m))
            if order(photo, row["view"], measure) < order(old[2], old[3], old[4]):
                by_object[target][feature][group] = (key, value, photo, row["view"], measure)
    return by_object


def _conflict_index(conflicts, objects):
    result = defaultdict(lambda: defaultdict(list))
    for row in conflicts:
        target, code = row["object_id"], _identifier(row["code"])
        if target not in objects:
            raise ValueError("unknown conflict target")
        photo = _photo(row)
        family = objects[target].get("family")
        verdict = row.get("verdict", "contradicts")
        if verdict not in {"supports", "unresolved", "contradicts"}:
            raise ValueError("unknown reconstruction conflict verdict")
        props = _CONFLICT_PROPERTIES.get(code, ())
        # Accept a generic inspector code with explicit property, but only
        # if the caller identifies a real property of this family.
        if "property" in row:
            prop = row["property"]
            if prop not in _RULES or _RULES[prop][0] != family:
                raise ValueError("invalid reconstruction conflict property")
            props = (prop,)
        for prop in props:
            if _RULES[prop][0] == family and verdict != "supports":
                record = {"code": code, "photo_region": photo, "verdict": verdict}
                if "measure" in row:
                    record["measure"] = _validate_measure(row["measure"])
                if record not in result[target][prop]:
                    result[target][prop].append(record)
    return result



# Every check is a named contact pair, not a universal setback or code limit.
# Avoid comparing unrelated coordinates or equating a stair turn with a gap.
_CONTACTS = {
    "opening": (("threshold", "floor_or_deck", "surface", "role", "threshold_mismatch", "height"),),
    "stair": (("flight_start", "start_level", "surface", "layout", "landing_mismatch", "height"),
              ("flight_finish", "finish_level", "surface", "layout", "landing_mismatch", "height"),
              ("lower_flight_finish", None, "landing_entry", "layout", "landing_mismatch", "point"),
              ("upper_flight_start", None, "landing_exit", "layout", "landing_mismatch", "point"),
              ("parapet_to_landing", None, "landing_parapet", "parapet", "parapet_gap", "point")),
    "terrace": (("post_head", None, "beam_bearing", "support", "support_mismatch", "point"),
                ("post_foot", "ground", "post_bearing", "support", "support_mismatch", "point")),
}


def _anchors(obj):
    raw = obj.get("anchors", {})
    if not isinstance(raw, Mapping):
        raise ValueError("anchors must be keyed by stable names")
    frame = obj.get("anchor_frame")
    if raw:
        _identifier(frame)
    points = {}
    for key, xyz in raw.items():
        _identifier(key)
        if not isinstance(xyz, (list, tuple)) or len(xyz) != 3:
            raise ValueError("scene anchors need three finite coordinates")
        points[key] = tuple(_real(value, "anchor coordinate") for value in xyz)
    return frame, points


def inspect_contacts(state):
    """Report measurable model-space gaps in supplied, explicitly linked anchors.

    Unknown anchors/coordinate frames mean the contact is untested. Height
    comparisons only test the vertical relation; point comparisons require
    designated same-location contacts, not component centres. A match does
    not establish real structural soundness or photographic fidelity.
    """
    objects = state["objects"]
    coords = {object_id: _anchors(obj) for object_id, obj in objects.items()}
    checks = []
    for object_id, obj in sorted(objects.items()):
        family = obj.get("family")
        if family == "opening" and obj.get("role") not in {"door", "french_door"}:
            continue
        frame, points = coords[object_id]
        if not points or family not in _CONTACTS:
            continue
        # The limit must be declared in model units by the producer. No implicit
        # metric tolerance or scale; missing tolerances leave contacts untested.
        if obj.get("contact_tolerance") is None:
            continue
        limit = _real(obj["contact_tolerance"], "contact tolerance", 0)
        for start, rel, end, prop, code, axis in _CONTACTS[family]:
            right = obj.get(rel) if rel else object_id
            if not isinstance(right, str):
                continue
            other_frame, other_points = coords.get(right, (None, {}))
            if start not in points or end not in other_points or frame != other_frame:
                continue
            left_pt, right_pt = points[start], other_points[end]
            gap = abs(left_pt[2] - right_pt[2]) if axis == "height" else dist(left_pt, right_pt)
            _real(gap, "contact gap", 0)
            checks.append({"object_id": object_id, "property": prop, "code": code,
                "verdict": "contradicts" if gap > limit else "supports",
                "measure": {"from_anchor": start, "to_anchor": end, "to_object": right,
                            "frame": frame, "test": axis, "gap_model_units": gap,
                            "tolerance_model_units": limit}})
    return checks


def _choice_value(prop, option):
    if prop == "reaches_ground":
        return option == "to_grade"
    return option


def infer_architecture(state, observations, conflicts=(), *, max_questions=3, min_score=.30):
    """Return inspectable reasoning and a replay-compatible question catalogue.

    Inputs per observation: object_id, view, feature, value 0..1, optional
    normalized bbox, quality and source_group (independence identity). Feature
    value denotes support for the named cue, *not* probability of the object.
    Omit unknown cues. Per conflict: object_id, code and optionally property,
    verdict, view/bbox. Optional model anchors also trigger contact conflicts.
    Only supported family/property pairs can generate questions.
    """
    _real(min_score, "minimum question score", 0)
    if type(max_questions) is not int or max_questions < 0:
        raise ValueError("question budget must be a nonnegative integer")
    objects = state["objects"]
    if not isinstance(objects, Mapping):
        raise ValueError("objects must be keyed by stable IDs")
    for object_id, obj in objects.items():
        _identifier(object_id)
        if not isinstance(obj, Mapping):
            raise ValueError("object must be a mapping")
    evidence = _feature_index(observations, objects)
    contact_checks = inspect_contacts(state)
    issues = _conflict_index([*conflicts, *contact_checks], objects)
    ambiguities, works = [], []
    for object_id, obj in sorted(objects.items()):
        family = obj.get("family")
        if family not in _FAMILIES:
            continue
        work = {"object_id": object_id, "family": family, **_FAMILIES[family],
                "properties": {}, "scene_relations": {}}
        for relation in work["relations"]:
            reference = obj.get(relation)
            if isinstance(reference, str) and reference in objects and reference != object_id:
                work["scene_relations"][relation] = reference  # supplied scene relations, not observed truth
        for prop, (f, kind, effect, prompt, options) in _RULES.items():
            if f != family:
                continue
            keys = sorted({key for _, weights in options.values() for key in weights})
            relevant = {key: evidence[object_id][key] for key in keys if evidence[object_id].get(key)}
            triggered = bool(relevant or issues[object_id].get(prop))
            samples = [{"feature": key, "source_group": group, "view": row[3], "value": row[1],
                        "quality": row[0][0], "photo_region": row[2],
                        **({"measure": row[4]} if row[4] is not None else {})}
                       for key, rows in relevant.items() for group, row in sorted(rows.items())]
            photo_candidates = [(-s["quality"] * abs(s["value"] - .5), s["view"],
                                 s["feature"], s["photo_region"])
                                 for s in samples if s["photo_region"]]
            region = (sorted(photo_candidates, key=lambda a: a[:3])[0][3] if photo_candidates else
                      next((i["photo_region"] for i in issues[object_id][prop] if i["photo_region"]), None))
            aggregate = {}
            for key, rows in relevant.items():
                observations_for_cue = list(rows.values())
                weight_sum = sum(x[0][0] for x in observations_for_cue)
                signed = sum((x[1] * 2 - 1) * x[0][0] for x in observations_for_cue) / weight_sum
                # Quality matters even for one view; repetition cannot become certainty.
                reliability = min(1., weight_sum / 2)
                aggregate[key] = signed * reliability
            cue_counts = Counter(_CORRELATED_CUES.get(key, key) for key in aggregate)
            signals = {option: {key: aggregate[key] * coeff / cue_counts[_CORRELATED_CUES.get(key, key)]
                                for key, coeff in weights.items()
                                if key in aggregate}
                       for option, (_, weights) in options.items()}
            logits = {option: sum(terms.values()) for option, terms in signals.items()}
            peak = max(logits.values())
            weights = {option: exp(logit - peak) for option, logit in logits.items()}
            total = sum(weights.values())
            h = [{"id": option, "label": label, "probability": weights[option] / total, "effect": effect,
                  "changes": {object_id: {prop: _choice_value(prop, option)}}}
                 for option, (label, _) in options.items()]
            ordered = sorted(h, key=lambda item: (-item["probability"], item["id"]))
            lead, second = ordered[:2]
            current = obj.get(prop, "unknown" if prop == "occupancy" else None)
            lead_value = _choice_value(prop, lead["id"])
            groups = {s["source_group"] for s in samples if
                      abs(s["value"] - .5) >= .15 and s["quality"] >= .4
                      and (s["value"] - .5) * (options[lead["id"]][1].get(s["feature"], 0)
                          - options[second["id"]][1].get(s["feature"], 0)) > 0}
            candidate = bool(len(groups) >= 2 and lead["probability"] >= .75)
            locked = bool(state.get("owner_evidence", {}).get(object_id, {}).get(prop))
            measurement = {"weight_kind": "uncalibrated_architectural_score", "evidence": samples,
                           "conflicts": issues[object_id][prop], "option_contributions": signals}
            work["properties"][prop] = {**measurement, "current": current,
                "status": ("confirmed_by_owner" if locked else "candidate_supported" if candidate
                           else "ambiguous" if triggered else "unobserved"),
                "best_candidate": lead_value if candidate else None,
                "scene_disagreement": bool(candidate and current != lead_value),
                "supporting_source_groups": sorted(groups)}
            if prop == "occupancy":
                positive_face_sources = {s["source_group"] for s in samples
                                         if s["feature"] == "observed_face"
                                         and s["value"] >= .75 and s["quality"] >= .5}
                safe_solid = (locked and current == "solid") or (
                    not locked and candidate and lead_value == "solid" and len(positive_face_sources) >= 2)
                work["properties"][prop]["may_build_solid"] = bool(safe_solid)
                work["properties"][prop]["underlying_volume_unknown"] = bool(
                    current in {"unknown", "occluded"} or (candidate and lead_value == "occluded"))
            if locked or not triggered:
                continue
            # A strong hypothesis already implemented, without a mesh conflict,
            # needs no question. Unknown or occluded areas remain unbuilt by default.
            if candidate and current == lead_value and not issues[object_id][prop]:
                continue
            ambiguities.append({"id": _bounded_id(object_id, prop), "object_id": object_id,
                "family": family, "property": prop, "label": str(obj.get("label") or object_id),
                "question_kind": kind, "prompt": prompt, "photo_region": region,
                "hypotheses": h, **measurement})
        works.append(work)
    ranked = rank_questions(ambiguities, state, max_questions=max_questions, min_score=min_score)
    index = {x["id"]: x for x in ambiguities}
    for record in ranked["questions"] + ranked["deferred"]:
        source = index[record["id"]]
        for field in ("family", "property", "evidence", "conflicts", "weight_kind", "option_contributions"):
            record[field] = source[field]
    return {"schema": "architectural-evidence-questions.v1", "ambiguities": ambiguities,
            **ranked, "works": works, "contact_checks": contact_checks}

def main(argv=None):
    """Run on a local JSON manifest; never makes network or file writes."""
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--max-questions", type=int, default=3)
    parser.add_argument("--min-score", type=float, default=.30)
    parser.add_argument("--answers", type=Path, help="Optional JSON object, keyed by generated question ID")
    args = parser.parse_args(argv)
    bundle = json.loads(args.manifest.read_text(encoding="utf-8"))
    report = infer_architecture(bundle["state"], bundle["observations"], bundle.get("conflicts", []),
                                max_questions=args.max_questions, min_score=args.min_score)
    if args.answers:
        from .architectural_questions import apply_answers
        answers = json.loads(args.answers.read_text(encoding="utf-8"))
        report["replay"] = apply_answers(report["ambiguities"], bundle["state"], answers)
    print(json.dumps(report, ensure_ascii=False, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
