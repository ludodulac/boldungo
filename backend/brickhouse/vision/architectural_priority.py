"""Prioritize photogrammetric discrepancies without substituting appearance for structure.

An inspection is an ordered queue, not a weighted sum. An apparent terrace
envelope is a symptom: it cannot establish slab dimensions. Losses compare a
single named cue in its declared scope (image, calibrated observation, or model
geometry); none of these constitutes a structural or regulatory certification.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math
from collections import defaultdict


@dataclass(frozen=True)
class Criterion:
    section: str
    concern: str
    threshold: float


# Thresholds are triage defaults for dimensionless losses, not engineering or
# regulatory tolerances. Point residuals may be divided by a fixed image/span;
# angular residuals are divided by 180 degrees. A different measurement requires
# a prespecified threshold in the unchanged evidence protocol.
CRITERIA = {
    # Verify the host before its appendages.
    "massing": Criterion("global", "volume", .17),
    "silhouette": Criterion("global", "volume", .18),
    "orientation": Criterion("global", "orientation", .10),
    "building_position": Criterion("global", "position", .08),
    "proportions": Criterion("global", "proportions", .10),
    "walls": Criterion("global", "volume", .18),
    "roof": Criterion("global", "volume", .25),
    "roof_wall_continuity": Criterion("relations", "connection", .12),
    "support_contact": Criterion("relations", "connection", .035),
    "stair_landing_contact": Criterion("relations", "connection", .035),
    "ground_contact": Criterion("relations", "connection", .035),
    "component_contact": Criterion("relations", "connection", .035),
    "passage_clearance": Criterion("relations", "connection", .08),
    "chimney_roof_contact": Criterion("relations", "connection", .035),
    "opening_host": Criterion("relations", "connection", .04),
    # Every deck measurement refers to the deck, never to its railing.
    "deck_width": Criterion("primary", "proportions", .12),
    "deck_depth": Criterion("primary", "proportions", .12),
    "deck_height": Criterion("primary", "position", .10),
    "deck_footprint": Criterion("primary", "volume", .16),
    "deck_position": Criterion("primary", "position", .10),
    "support_position": Criterion("primary", "position", .10),
    "stair_direction": Criterion("primary", "orientation", .10),
    "stair_run": Criterion("primary", "proportions", .12),
    "stair_extent": Criterion("primary", "proportions", .12),
    "stair_position": Criterion("primary", "position", .10),
    "masonry_volume": Criterion("primary", "volume", .16),
    "masonry_position": Criterion("primary", "position", .10),
    "opening_presence": Criterion("primary", "volume", .15),
    "opening_positions": Criterion("primary", "position", .07),
    "chimney_presence": Criterion("primary", "volume", .15),
    "chimney_position": Criterion("primary", "position", .10),
    "terrain_levels": Criterion("primary", "position", .10),
    "guardrail": Criterion("secondary", "representation", .15),
    "guardrail_height": Criterion("secondary", "representation", .12),
    "parapet": Criterion("secondary", "representation", .15),
    "surface_detail": Criterion("secondary", "representation", .20),
    "terrace": Criterion("symptoms", "mixed_envelope", .18),
    "terrace_coverage": Criterion("symptoms", "mixed_envelope", .05),
    "deck_fascia": Criterion("symptoms", "visible_fascia_only", .20),
}
ORDER = {"global": 0, "relations": 1, "primary": 2, "secondary": 3, "symptoms": 4}
DECK_GEOMETRY_METRICS = {"deck_width", "deck_depth", "deck_height", "deck_footprint", "deck_position"}
DECK_CHECKS = (
    "support_contact", "support_position", "deck_width", "deck_depth", "deck_footprint",
    "deck_height", "deck_position", "guardrail",
)
_DECK_TRIGGERS = set(DECK_CHECKS) - {"support_contact", "support_position"} | {
    "terrace", "terrace_coverage", "deck_fascia", "guardrail_height",
}
_UNKNOWN = "unknown"


def _id(name, value, *, required=False):
    if (value is None and not required) or (isinstance(value, str) and value.strip()):
        return value
    raise ValueError(f"{name} must be a non-empty string")


def _number(name, value, *, positive=False):
    if (type(value) not in (int, float) or not math.isfinite(value)
            or value < 0 or (positive and value == 0)):
        raise ValueError(f"{name} must be finite and {'positive' if positive else 'non-negative'}")
    return float(value)


def _model_quantity(raw):
    if raw is None:
        return None
    values = raw if isinstance(raw, (tuple, list)) else (raw,)
    if (not 1 <= len(values) <= 6 or any(type(v) not in (int, float) or not math.isfinite(v)
                                        for v in values)):
        raise ValueError("model_quantity must describe a finite modeled dimension or short vector")
    return [float(v) for v in values]


def _row(raw):
    name = _id("metric", raw["metric"], required=True)
    component = _id("component", raw["component"], required=True)
    view = _id("view_id", raw["view_id"], required=True)
    criterion = CRITERIA.get(name)
    if criterion is None:
        raise ValueError(f"Unknown architectural criterion: {name}")
    projection, partition = raw["projection"], raw["partition"]
    if projection not in {"aligned", "proxy", "unknown", "model"}:
        raise ValueError(f"Unknown projection: {projection}")
    if partition not in {"fit", "holdout"}:
        raise ValueError(f"Unknown partition: {partition}")
    if projection == "model" and partition != "fit":
        raise ValueError("A model-only check is not a photographic holdout")
    loss = raw.get("loss")
    if loss is not None:
        if projection == "unknown":
            raise ValueError("No loss can be assigned without an established measurement")
        loss = _number("loss", loss)
    threshold = _number("threshold", raw.get("threshold", criterion.threshold), positive=True)
    quantity = _model_quantity(raw.get("model_quantity"))
    keys = ("evidence_id", "photo_source_id", "alignment_id", "method", "units")
    ids = {key: _id(key, raw.get(key)) for key in keys}
    legacy_symptom = criterion.section == "symptoms"
    grade = "diagnostic" if legacy_symptom or projection == "proxy" else (
        "model" if projection == "model" else
        "photo" if projection == "aligned" and all(ids[k] for k in keys[:3]) else "unknown")
    if loss is None or grade == "unknown":
        status = "unknown"
    elif loss <= threshold:
        status = "within_triage_threshold"
    else:
        status = "error" if grade in {"photo", "model"} else "suspected_error"
    return {**deepcopy(raw), **ids, "metric": name, "component": component, "view_id": view,
            "loss": loss, "threshold": threshold, "model_quantity": quantity, "section": criterion.section,
            "concern": criterion.concern, "priority_rank": ORDER[criterion.section],
            "grade": grade, "status": status,
            "counts_for_architectural_progress": not legacy_symptom,
            "reason": raw.get("reason") or ("not_measured" if loss is None else
                                           "measurement_provenance_missing" if grade == "unknown" else None)}


def _key(row):
    return row["component"], row["metric"], row["view_id"]


def _order(row):
    status = {"error": 0, "suspected_error": 1, "unknown": 2, "within_triage_threshold": 3}
    # Compare unlike residuals only against their own declared triage cuts.
    excess = row["loss"] / row["threshold"] if row["loss"] is not None else 0
    return (row["priority_rank"], status[row["status"]], -excess, *_key(row))


def _deck_missing_criteria(rows):
    seen = defaultdict(set)
    for row in rows:
        seen[row["component"]].add(row["metric"])
    for component, known in sorted(seen.items()):
        if known & _DECK_TRIGGERS:
            for metric in DECK_CHECKS:
                if metric not in known:
                    yield _row({"component": component, "metric": metric,
                                "view_id": "deck-checklist", "projection": "unknown",
                                "partition": "fit", "loss": None,
                                "reason": "requires_separate_component_evidence"})


def inspect_architecture(evidence):
    """Emit explicit global, relation, primary geometry and appearance findings.

    Every row names one criterion, one component and one view, including the
    unmeasured cases. A mixed terrace mask automatically opens the separable
    deck/support/guardrail checks missing from the input. Attach the modeled
    scalar or coordinate vector as `model_quantity` to a direct deck check;
    the depth itself must move to credit a depth loss change. Additional IDs and
    frozen measurement metadata let the comparison distinguish diagnostics
    from genuinely independent validation.
    """
    rows = [_row(raw) for raw in evidence]
    if len({_key(r) for r in rows}) != len(rows):
        raise ValueError("Each component/criterion/view must be unique")
    rows.extend(_deck_missing_criteria(rows))
    rows.sort(key=_order)
    sections = {section: [r for r in rows if r["section"] == section] for section in ORDER}
    components = {}
    for component in sorted({r["component"] for r in rows}):
        rr = [r for r in rows if r["component"] == component]
        components[component] = {
            "checked_criteria": sorted({r["metric"] for r in rr if r["loss"] is not None}),
            "unknown_criteria": sorted({r["metric"] for r in rr if r["loss"] is None}),
            "photo_sources": sorted({r["photo_source_id"] for r in rr if r["photo_source_id"]}),
            "aligned_sources": sorted({r["photo_source_id"] for r in rr if r["grade"] == "photo"}),
        }
    return {"protocol": "architectural-priority.v1", "findings": rows,
            "global": sections["global"], "relations": sections["relations"],
            "primary": sections["primary"], "secondary": sections["secondary"],
            "symptoms": sections["symptoms"], "components": components,
            "attention": [
                {"component": r["component"], "metric": r["metric"], "view_id": r["view_id"],
                 "section": r["section"], "status": r["status"]}
                for r in rows if r["status"] != "within_triage_threshold"
            ]}


def evidence_from_comparison(report, *, components=None):
    """Read the prior photo comparison format without reinterpreting a mask.

    Opening positions become distinct observations (one bad/missing opening
    cannot be hidden by averaging many good ones). The envelope IoU and area
    remain mixed symptoms, even if the input report calls them *terrace*.
    """
    components = components or {}
    defaults = {"terrace": "terrace", "terrace_coverage": "terrace",
                "roof_wall_continuity": "roof/walls", "stair_direction": "stairs",
                "opening_positions": "openings"}
    out = []
    config = report.get("configuration", {})
    for name, result in report["metrics"].items():
        if name not in CRITERIA:
            continue
        component = components.get(name, defaults.get(name, "building"))
        common = {"component": component, "projection": report["projection"],
                  "partition": report["partition"], "view_id": report["view_id"],
                  "photo_source_id": report.get("photo_source_id"), "alignment_id": report.get("alignment_id"),
                  "evidence_id": report.get("photo_sha256"), "measurement_scope": config,
                  "method": "photo_render_comparison.v1"}
        if name == "opening_positions" and result.get("by_opening"):
            missing = set(result["missing_ids"])
            for opening, loss in sorted(result["by_opening"].items()):
                opening_common = {**common, "component": f"{component}/{opening}"}
                out.append({**opening_common, "metric": "opening_presence", "loss": float(opening in missing)})
                out.append({**opening_common, "metric": "opening_positions", "loss": loss})
            continue
        out.append({**common, "metric": name, "loss": result.get("loss"),
                    "reason": result.get("reason"), "original_result": result})
    return out


_PROTOCOL_FIELDS = (
    "partition", "projection", "alignment_id", "evidence_id", "photo_source_id",
    "method", "units", "threshold", "measurement_scope",
)


def _source_overlap(rows):
    splits = defaultdict(set)
    for row in rows:
        if row["projection"] == "model":
            continue
        for field in ("photo_source_id", "evidence_id"):
            if row[field]:
                splits[(field, row[field])].add(row["partition"])
    return any(len(partitions) > 1 for partitions in splits.values())


def _needs_high_priority(rows, rank):
    """One unavailable view need not block an independently observed criterion."""
    by_criterion = defaultdict(list)
    for row in rows:
        if row["priority_rank"] < rank:
            by_criterion[(row["component"], row["metric"])].append(row)
    blockers = []
    if rank and not any(r["section"] == "global" and r["loss"] is not None
                        and r["grade"] in {"photo", "model"} for r in rows):
        blockers.append({"component": "building", "metric": None,
                         "reason": "no_established_global_inspection"})
    for (component, criterion), group in sorted(by_criterion.items()):
        errors = sorted({r["view_id"] for r in group if r["status"] in {"error", "suspected_error"}})
        established = any(
            r["loss"] is not None and r["grade"] in {"photo", "model"} for r in group)
        if errors:
            blockers.append({"component": component, "metric": criterion,
                             "reason": "higher_priority_error_remains", "views": errors})
        elif not established:
            blockers.append({"component": component, "metric": criterion,
                             "reason": "higher_priority_evidence_missing"})
    return blockers


def compare_architecture(baseline, variant, *, tolerance=.005):
    """Check comparable fixed evidence, then prefer independent higher-level gains.

    Regressing a direct architectural measurement blocks acceptance regardless of
    gains elsewhere. A reduction in a proxy/aggregate is reported but never
    demonstrates a better scene. To accept an improvement, at least one aligned
    holdout from a truly untouched photo must improve and higher-priority
    unchecked or erroneous criteria must not be bypassed.

    When an aligned holdout supports a major correction the returned 'accept'
    is scoped to the comparison; remaining errors at the same or lower levels
    are retained. Nothing is promoted by this function.
    """
    tolerance = _number("tolerance", tolerance)
    if (baseline.get("protocol") != "architectural-priority.v1"
            or variant.get("protocol") != "architectural-priority.v1"):
        return {"decision": "insufficient", "reason": "unknown_inspection_protocol"}
    if not baseline.get("findings") or not variant.get("findings"):
        return {"decision": "insufficient", "reason": "no_measurements"}
    old = {_key(r): r for r in baseline["findings"]}
    new = {_key(r): r for r in variant["findings"]}
    if (len(old) != len(baseline["findings"]) or len(new) != len(variant["findings"])
            or set(old) != set(new)):
        return {"decision": "insufficient", "reason": "criterion_or_view_scope_changed"}
    if _source_overlap(old.values()) or _source_overlap(new.values()):
        return {"decision": "insufficient", "reason": "photo_reused_across_partitions"}
    fit_sources = {r["photo_source_id"] for r in old.values()
                   if r["projection"] != "model" and r["partition"] == "fit" and r["photo_source_id"]}
    changes = {key: [] for key in (
        "regressions", "improvements", "lost_metrics", "newly_measurable", "diagnostic_changes",
        "verified_improvements", "blockers",
    )}
    for key in sorted(old):
        a,b = old[key], new[key]
        if any(a.get(f) != b.get(f) for f in _PROTOCOL_FIELDS):
            return {"decision": "insufficient", "reason": "measurement_protocol_changed",
                    "component": key[0], "metric": key[1], "view_id": key[2]}
        row = {k:a[k] for k in ("component","metric","view_id","partition","projection",
                                "section","priority_rank","grade")}
        av, bv = a["loss"], b["loss"]
        if av is None or bv is None:
            if av is not None and a["counts_for_architectural_progress"]:
                changes["lost_metrics"].append(row)
            elif bv is not None:
                changes["newly_measurable"].append(row)
            continue
        delta = bv - av
        if abs(delta) <= tolerance:
            continue
        row["delta_loss"] = delta
        attribution = None
        if not a["counts_for_architectural_progress"]:
            attribution = a["concern"]
        elif a["metric"] in DECK_GEOMETRY_METRICS:
            avq, bvq = a["model_quantity"], b["model_quantity"]
            if avq is None or bvq is None:
                attribution = "target_geometry_not_reported"
            elif len(avq) != len(bvq):
                return {"decision": "insufficient", "reason": "modeled_geometry_basis_changed",
                        "component": key[0], "metric": key[1], "view_id": key[2]}
            elif all(math.isclose(x,y,abs_tol=1e-8,rel_tol=1e-8) for x,y in zip(avq,bvq,strict=True)):
                attribution = "target_geometry_unchanged"
        if attribution:
            changes["diagnostic_changes"].append({**row, "attribution": attribution})
        elif delta > 0:
            changes["regressions"].append(row)
        else:
            changes["improvements"].append(row)
            if (a["partition"] == "holdout" and a["grade"] == "photo"
                    and fit_sources and a["photo_source_id"] not in fit_sources):
                changes["verified_improvements"].append(row)
    for key in changes:
        changes[key].sort(key=lambda row:(row["priority_rank"], row["component"], row["metric"], row["view_id"]))
    if changes["regressions"]:
        return {"decision": "reject", "reason": "direct_regression", **changes}
    if changes["lost_metrics"]:
        return {"decision": "insufficient", "reason": "lost_direct_measurement", **changes}
    if not changes["verified_improvements"]:
        return {"decision": "insufficient", "reason": "no_independent_holdout_improvement", **changes}
    best_rank = changes["verified_improvements"][0]["priority_rank"]
    changes["blockers"] = _needs_high_priority(new.values(), best_rank)
    if changes["blockers"]:
        return {"decision": "insufficient", "reason": "higher_priority_findings_unresolved", **changes}
    return {"decision": "accept", "reason": "independent_non_regressing_progress",
            "best_priority_rank": best_rank, **changes}
