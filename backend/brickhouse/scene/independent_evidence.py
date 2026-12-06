"""Reconcile independently produced hypotheses without manufacturing certainty.

No solver shares geometry through this module. Stable evidence IDs must identify
the original photo, calibration, or document, rather than a crop or a local name
for a copy. Agreement is not a calibration, nor is a citation a measurement.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from itertools import combinations
from math import isfinite
from numbers import Real
from typing import Iterable


_BASIS = {"observed", "provisional", "metric_validated"}


def _label(value, field):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{field} must be a nonempty label without surrounding whitespace")
    return value


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} must be a finite number")
    try:
        converted = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} must be a finite number") from exc
    if not isfinite(converted):
        raise ValueError(f"{field} must be a finite number")
    return converted


@dataclass(frozen=True)
class Prediction:
    """One method's claim, not a vote on the physical dimensions of an object.

    A numeric value is an interval in the explicitly named common frame, not
    necessarily in metres. For a point estimate supply identical endpoints.
    Multiple hypotheses by the same method require distinct hypothesis IDs.
    A supplied `metric_validated` item must cite a separate validation ID; that
    record is carried as *submitted*, never certified by this comparison.
    """

    method: str
    component: str
    attribute: str
    value: str | tuple[float, float]
    sources: tuple[str, ...]
    basis: str = "provisional"
    occluded: bool = False
    frame: str | None = None
    hypothesis: str = "main"
    note: str | None = None
    validation_id: str | None = None

    def __post_init__(self):
        for key in ("method", "component", "attribute", "hypothesis"):
            _label(getattr(self, key), key)
        if self.frame is not None:
            _label(self.frame, "frame")
        if self.note is not None:
            _label(self.note, "note")
        if type(self.occluded) is not bool:
            raise ValueError("occluded must be boolean")
        if self.basis not in _BASIS:
            raise ValueError("basis must be observed, provisional or metric_validated")
        if not isinstance(self.sources, (tuple, list)) or not self.sources:
            raise ValueError("Provide the original source IDs")
        sources = tuple(sorted({_label(s, "source") for s in self.sources}))
        object.__setattr__(self, "sources", sources)
        if self.basis == "metric_validated":
            _label(self.validation_id, "validation_id")
        elif self.validation_id is not None:
            raise ValueError("Only a submitted metric record may have a validation ID")
        if isinstance(self.value, str):
            _label(self.value, "value")
            if self.basis == "metric_validated":
                raise ValueError("Categorical evidence is not a metric validation record")
        else:
            if not isinstance(self.value, (tuple, list)) or len(self.value) != 2 or not self.frame:
                raise ValueError("Numeric intervals require two endpoints and an explicit frame")
            lo, hi = (_number(x, "interval endpoints") for x in self.value)
            if lo > hi:
                raise ValueError("Reversed numeric interval")
            object.__setattr__(self, "value", (lo, hi))


def _related(a, b):
    # Different algorithms using the same photograph or calibration are not
    # independent observations. Published scale validation can be shared too.
    return (a.method == b.method or bool(set(a.sources) & set(b.sources)) or
            (a.validation_id is not None and a.validation_id == b.validation_id))


def _dependence_groups(rows):
    remaining = set(range(len(rows)))
    groups = []
    while remaining:
        i = min(remaining)
        remaining.remove(i)
        group = [i]
        for j in group:
            connects = sorted(k for k in remaining if _related(rows[j], rows[k]))
            for k in connects:
                remaining.remove(k)
            group.extend(connects)
        groups.append(sorted(group))
    return groups


def _pair(a, b, tol):
    a_category, b_category = isinstance(a.value, str), isinstance(b.value, str)
    if a.frame != b.frame:
        return "incomparable_frames", None
    if a_category != b_category:
        return "incomparable_representation", None
    if a_category:
        return ("agreement" if a.value == b.value else "contradiction"), None
    amin, amax = a.value
    bmin, bmax = b.value
    gap = max(0.0, amin - bmax, bmin - amax)
    if not isfinite(gap):
        return "contradiction", None
    return ("agreement" if gap <= tol else "contradiction"), gap


def compare_predictions(predictions: Iterable[Prediction], *, ratio_tolerance=.03):
    """Report source overlap and geometric disagreement; do not choose a scene.

    `ratio_tolerance` is an absolute gap in the specified frame. Numeric rows
    with different frames are kept but never compared, even if values coincide.
    Categorical assertions compare exactly; partial visibility never supplies a
    missing whole-object measurement. Conflict is retained even if methods
    used the same evidence, because it identifies model/interpretation sensitivity.
    """
    tol = _number(ratio_tolerance, "ratio_tolerance")
    if tol < 0:
        raise ValueError("ratio_tolerance must be nonnegative")
    groups = defaultdict(list)
    keys = set()
    for item in predictions:
        if not isinstance(item, Prediction):
            raise ValueError("Each item must be a Prediction")
        key = (item.component, item.attribute, item.method, item.hypothesis)
        if key in keys:
            raise ValueError("Duplicate method and hypothesis for the same component/attribute")
        keys.add(key)
        groups[key[:2]].append(item)
    findings = []
    for (component, attribute), rows in sorted(groups.items()):
        rows = sorted(rows, key=lambda a: (a.method, a.hypothesis))
        comparisons = []
        for i,j in combinations(range(len(rows)), 2):
            a,b = rows[i],rows[j]
            result,gap = _pair(a,b,tol)
            pair = {
                "indices": [i,j], "result":result,
                "same_method":a.method == b.method,
                "shared_sources":sorted(set(a.sources) & set(b.sources)),
            }
            if gap is not None:
                pair["gap"] = gap
            comparisons.append(pair)
        components = _dependence_groups(rows)
        kinds = {pair["result"] for pair in comparisons}
        if "contradiction" in kinds:
            status = "contradiction"
        elif not comparisons:
            status = "single_hypothesis"
        elif kinds != {"agreement"}:
            status = "incomparable"
        elif len(components) == 1:
            status = "agreement_on_shared_evidence"
        else:
            status = "convergent_not_validated"
        findings.append({
            "component": component, "attribute": attribute,
            "status": status, "hypotheses": [asdict(r) for r in rows],
            "comparisons":comparisons,
            "dependence_groups":components,
            "independent_source_group_count":len(components),
            "contains_occluded_proposal":any(r.occluded and r.basis=="provisional" for r in rows),
            "submitted_validation_ids":sorted({r.validation_id for r in rows if r.validation_id}),
            "promoted":False,
        })
    return {
        "protocol":"independent_evidence.v1",
        "ratio_tolerance":tol,
        "findings":findings,
        "metric_validation_established_by_arbitration":False,
        "promoted_geometry":False,
    }
