"""Prioritize dimensionless architectural discrepancies against frozen evidence.

Supply measurements in the same frame and reference scale as the witness.
The audit neither corrects perspective nor recovers 3D geometry itself.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Iterable, Mapping


_FAMILY_SALIENCE = {
    "silhouette": 1.0, "orientation": .95, "continuity": .94, "depth": .92,
    "proportion": .88, "position": .85, "terrain": .78, "count": .72,
    "material": .42, "urban_reference": .38,
}
_RELIABILITY = {"observed": 1., "proxy": .55}
_STATUS = {*_RELIABILITY, "occluded", "unknown"}


@dataclass(frozen=True)
class ProportionCue:
    """Fixed interval, possibly censored, in units of a named reference.

    Use proxy for camera-dependent estimates, inferred completions or size
    standards. Use occluded/unknown when the observation cannot constrain it.
    """
    id: str
    component: str
    family: str
    low: float | None = None
    high: float | None = None
    salience: float | None = None
    status: str = "observed"
    visibility: float = 1.
    tolerance: float = .025
    frame: str = "same_normalized_frame"


def _validated(cue: ProportionCue) -> float:
    if not cue.id or not cue.component or not cue.family or not cue.frame or cue.status not in _STATUS:
        raise ValueError("A cue needs an ID, component, family, frame and known evidence status")
    salience = _FAMILY_SALIENCE.get(cue.family, .70) if cue.salience is None else cue.salience
    if not (isfinite(salience) and 0 <= salience <= 1 and
            isfinite(cue.visibility) and 0 <= cue.visibility <= 1 and
            isfinite(cue.tolerance) and cue.tolerance >= 0):
        raise ValueError("Salience and visibility must be in [0,1], tolerance finite and nonnegative")
    if any(v is not None and not isfinite(v) for v in (cue.low, cue.high)):
        raise ValueError("Cue bounds must be finite when provided")
    if cue.low is not None and cue.high is not None and cue.low > cue.high:
        raise ValueError("Inverted cue interval")
    if cue.status in _RELIABILITY and cue.low is None and cue.high is None:
        raise ValueError("An observed or proxy cue needs at least one bound")
    return salience


def inspect_proportions(cues: Iterable[ProportionCue], ratios: Mapping[str, float | None]) -> dict:
    """Rank defects and unresolved observations; absent predictions are not zero."""
    readings = {}
    for cue in cues:
        salience = _validated(cue)
        if cue.id in readings:
            raise ValueError(f"Duplicate cue ID: {cue.id}")
        value = ratios.get(cue.id)
        if value is not None and not isfinite(value):
            raise ValueError(f"Nonfinite prediction for {cue.id}")
        state, reason, loss, priority, direction = "unresolved", None, None, None, None
        if cue.status not in _RELIABILITY:
            reason = "occluded_observation" if cue.status == "occluded" else "no_observation"
        elif not cue.visibility:
            reason = "not_visible_in_photo"
        elif value is None:
            state, reason = "missing_prediction", "visible_photo_cue_not_testable_in_render"
            priority = salience*cue.visibility*_RELIABILITY[cue.status]
        else:
            below = cue.low-value if cue.low is not None else 0.
            above = value-cue.high if cue.high is not None else 0.
            loss = max(0., max(0., below, above)-cue.tolerance)
            if loss > 0:
                state = "mismatch"
                direction = "below_interval" if below > above else "above_interval"
                priority = min(1., loss/max(cue.tolerance, .025))*salience*cue.visibility*_RELIABILITY[cue.status]
            else:
                state = "compatible" if cue.status == "observed" else "compatible_proxy_only"
        readings[cue.id] = dict(cue=asdict(cue), salience=salience, state=state,
                                predicted=value, loss=loss, priority=priority,
                                direction=direction, reason=reason)
    ranked = sorted((key for key, row in readings.items() if row["priority"] is not None),
                    key=lambda key: (-readings[key]["priority"], -readings[key]["salience"], key))
    return {"readings": readings, "ranked_defects": ranked,
            "unresolved": [key for key, row in readings.items() if row["state"] in {"unresolved", "missing_prediction"}],
            "scope": "photo-relative hypotheses; compatibility is not metric or architectural certification"}


def compare_inspections(before: Mapping, after: Mapping, *, tolerance: float = .02,
                        major_salience: float = .75) -> dict:
    """Compare frozen witnesses without balancing a major flaw against improvements."""
    if not (isfinite(tolerance) and tolerance >= 0 and
            isfinite(major_salience) and 0 <= major_salience <= 1):
        raise ValueError("Invalid comparison threshold")
    a,b = before["readings"],after["readings"]
    if set(a) != set(b) or any(a[k]["cue"] != b[k]["cue"] for k in a):
        raise ValueError("Inspections must reuse the same frozen witnesses")
    rows = {}
    improvements, regressions, vetoes, proxy_holds = [], [], [], []
    for key in sorted(a):
        u,v = a[key],b[key]
        cue = u["cue"]
        if u["state"] == "unresolved":
            continue
        row = rows.setdefault(cue["component"], {"improved": [], "regressed": [], "stable": []})
        delta = (u["loss"]-v["loss"] if u["loss"] is not None and v["loss"] is not None else None)
        best = delta is not None and delta > tolerance
        worse = ((delta is not None and delta < -tolerance) or
                 (u["loss"] is not None and v["state"] == "missing_prediction"))
        if best:
            improvements.append(key)
            row["improved"].append(key)
        elif worse:
            regressions.append(key)
            row["regressed"].append(key)
            if u["salience"] >= major_salience:
                (vetoes if cue["status"] == "observed" else proxy_holds).append(key)
        else:
            row["stable"].append(key)
    observed_improvement = any(a[k]["cue"]["status"] == "observed" for k in improvements)
    state = ("rejected_observed_regression" if vetoes else
             "undetermined_proxy_regression" if proxy_holds else
             "improved_on_witnesses" if observed_improvement else
             "proxy_improvement_only" if improvements else "no_demonstrated_change")
    return {"state": state, "per_component": rows, "improved": improvements,
            "regressed": regressions, "observed_vetoes": vetoes,
            "proxy_holds": proxy_holds, "unresolved_after": after["unresolved"],
            "validates_entire_building": False}
