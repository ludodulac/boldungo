"""Prioritise inconsistencies with material geometric alternatives.

Inputs are local, versioned scene hypotheses, not a caption-to-CAD model.
Answers record owner evidence; they never overwrite the autonomous baseline.
"""
from collections.abc import Mapping
from copy import deepcopy
from math import isfinite
import re

EFFECT = {"topology": 5.0, "access": 5.0, "support": 4.0, "shape": 2.0, "appearance": .10, "none": 0.0}
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")


def _identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"invalid stable identifier: {value!r}")
    return value


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("nonempty question text required")
    return value


PROMPTS = {
    "access": "Cette ouverture permet-elle de passer ?",
    "occupancy": "Cet espace est-il libre ou fermé par un mur ?",
    "support": "Où est placé le support ?",
    "shape": "Quel schéma correspond à la forme réelle ?",
    "continuity": "Cet élément est-il continu sur toute la zone montrée ?",
}


def _prompt(entry):
    custom = entry.get("prompt")
    if custom is not None:
        return _text(custom)
    kind = entry.get("question_kind")
    if kind is not None and (not isinstance(kind, str) or kind not in PROMPTS):
        raise ValueError(f"unknown question kind: {kind!r}")
    return PROMPTS.get(kind, "Quelle description correspond à l’élément indiqué ?")


def _immutable(value):
    """JSON structural identity; a bool is not a categorical integer."""
    if isinstance(value, Mapping):
        return "map", tuple(sorted((k, _immutable(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return "sequence", tuple(_immutable(v) for v in value)
    if type(value) is float and not isfinite(value):
        raise ValueError("non-finite question value")
    if type(value) in (str, bool, int, float) or value is None:
        return type(value).__name__, value
    raise ValueError(f"non-JSON question value: {type(value)}")


def _observed_patch(changes, objects):
    if not isinstance(changes, Mapping) or set(changes) - set(objects):
        raise ValueError("hypotheses must target existing architectural objects")
    flattened = {}
    for object_id, fields in changes.items():
        if not isinstance(fields, Mapping):
            raise ValueError("patch must associate field names with whole JSON values")
        for field, value in fields.items():
            _identifier(field)
            _immutable(value)
            flattened[object_id, field] = value
    return flattened


def _validated(ambiguities, state):
    objects = state["objects"]
    if not isinstance(objects, Mapping):
        raise ValueError("objects must be keyed by stable IDs")
    for object_id, obj in objects.items():
        _identifier(object_id)
        if not isinstance(obj, Mapping):
            raise ValueError("objects must be keyed by stable IDs")
        _immutable(obj)
    seen = set()
    for entry in ambiguities:
        q_id = _identifier(entry["id"])
        target = _identifier(entry["object_id"])
        if q_id in seen or target not in objects:
            raise ValueError("duplicate question, or missing target")
        seen.add(q_id)
        _text(entry["label"])
        _prompt(entry)
        box = entry.get("photo_region")
        if box is not None:
            _identifier(box["view"])
            x0, y0, x1, y1 = box["bbox"]
            if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
                raise ValueError("photo region must use bounded normalized coordinates")
        ids, opts, total = set(), [], 0.0
        for hypothesis in entry["hypotheses"]:
            hyp_id = _identifier(hypothesis["id"])
            if hyp_id in ids or hyp_id == "unknown":
                raise ValueError("duplicate or reserved choice ID")
            _text(hypothesis["label"])
            ids.add(hyp_id)
            effect = EFFECT[hypothesis["effect"]]
            prob = hypothesis["probability"]
            if type(prob) not in (int, float) or not isfinite(prob) or not 0 <= prob <= 1:
                raise ValueError("invalid hypothesis weight")
            total += prob
            patch = _observed_patch(hypothesis["changes"], objects)
            if set(k for k, _ in patch) and target not in {k for k, _ in patch}:
                raise ValueError("a hypothesis patch must also target its identified object")
            opts.append((hypothesis, prob, effect, patch))
        if not 2 <= len(opts) <= 5 or total <= 0:
            raise ValueError("two to five hypotheses with positive combined weight required")
        keys = sorted(set().union(*(o[3] for o in opts)))
        # Difference between outcomes, not number of written fields.
        def outcome(patch):
            result = []
            for key in keys:
                if key in patch:
                    result.append(_immutable(patch[key]))
                elif key[1] in objects[key[0]]:
                    result.append(_immutable(objects[key[0]][key[1]]))
                else:
                    result.append(("missing", None))
            return tuple(result)
        choices = [(h, p / total, v, edits, outcome(edits)) for h, p, v, edits in opts]
        yield entry, choices


def rank_questions(ambiguities, state, *, min_score=.30, max_questions=3):
    """Ask about consequential uncertainty only; scores are not calibrated probabilities."""
    if min_score < 0 or max_questions < 0:
        raise ValueError("invalid question budget")
    accepted, deferred = [], []
    for q, choices in _validated(ambiguities, state):
        q_id = q["id"]
        # Half of a weighted pairwise disagreement: one count for each unordered pair.
        score = sum(pa * pb * max(a, b)
                    for i, (_, pa, a, _, oa) in enumerate(choices)
                    for _, pb, b, _, ob in choices[i + 1:] if oa != ob)
        record = {"id": q_id, "object_id": q["object_id"], "label": q["label"],
                  "prompt": _prompt(q), "photo_region": q.get("photo_region"),
                  "score": round(score, 6), "hypotheses": [
                      {"id": h["id"], "label": h["label"], "prior_weight": p, "effect": h["effect"], "diagram": h.get("diagram")}
                      for h, p, _, _, _ in choices]}
        answered = q_id in state.get("answers", {})
        if answered or score < min_score or score == 0:
            record["reason"] = "answered_or_deferred" if answered else "low_impact_or_low_uncertainty"
            deferred.append(record)
        else:
            accepted.append(record)
    accepted.sort(key=lambda i: (-i["score"], i["id"]))
    deferred.extend({**q, "reason": "question_budget"} for q in accepted[max_questions:])
    return {"questions": accepted[:max_questions], "deferred": deferred}


def _affected(state, directly_changed):
    """Walk explicit prerequisites from changed objects to their dependants."""
    objects = state["objects"]
    deps = state.get("depends_on", {})
    if not isinstance(deps, Mapping):
        raise ValueError("invalid architectural dependency scope")
    for dependent, prerequisites in deps.items():
        if (dependent not in objects or not isinstance(prerequisites, list)
                or set(prerequisites) - set(objects) or dependent in prerequisites):
            raise ValueError("invalid architectural dependency scope")
    scope = set(directly_changed)
    while True:
        new = {o for o, prereqs in deps.items() if scope.intersection(prereqs)}
        if new <= scope:
            return sorted(scope)
        scope |= new


def apply_answers(ambiguities, state, selections):
    """Atomically integrate scoped owner observations and emit a rebuild plan.

    A JSON null or the reserved choice "unknown" is an explicit defer, not
    negative evidence. Competing owner changes to the same field must agree.
    To revise an existing answer, replay the edited answer sheet on the
    autonomous baseline so omitted fields do not survive a superseded answer.
    """
    if not isinstance(selections, Mapping):
        raise ValueError("answers must be keyed by question ID")
    catalogue = {q["id"]: options for q, options in _validated(ambiguities, state)}
    if set(selections) - set(catalogue):
        raise ValueError("unknown question ID")
    revised = deepcopy(state)
    answers = revised.setdefault("answers", {})
    provenance = revised.setdefault("owner_evidence", {})
    edits = {}
    for question_id, selected in sorted(selections.items()):
        selected = None if selected == "unknown" else selected
        if question_id in answers and answers[question_id] != selected:
            raise ValueError("replay changed answers on the frozen autonomous baseline")
        if question_id in answers:
            continue
        if selected is not None:
            options = {o[0]["id"]: o[3] for o in catalogue[question_id]}
            if not isinstance(selected, str) or selected not in options:
                raise ValueError(f"invalid option for {question_id}")
            for key, value in options[selected].items():
                existing = edits.get(key)
                if existing and _immutable(existing[0]) != _immutable(value):
                    raise ValueError(f"conflicting answers for {key[0]}.{key[1]}")
                prior = provenance.get(key[0], {}).get(key[1], ())
                if prior and _immutable(revised["objects"][key[0]][key[1]]) != _immutable(value):
                    raise ValueError(f"conflicting owner evidence for {key[0]}.{key[1]}")
                edits[key] = (value, sorted(set((existing[1] if existing else list(prior)) + [question_id])))
        answers[question_id] = selected
    changed = set()
    for (object_id, field), (value, sources) in edits.items():
        target = revised["objects"][object_id]
        if field not in target or _immutable(target[field]) != _immutable(value):
            target[field] = deepcopy(value)
            changed.add(object_id)
        provenance.setdefault(object_id, {})[field] = sources
    return {"state": revised, "directly_changed": sorted(changed), "affected": _affected(state, changed)}
