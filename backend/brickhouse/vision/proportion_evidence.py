"""Conservative model-to-metre intervals from distinct architectural families."""
from dataclasses import dataclass
from math import isfinite
from statistics import median


@dataclass(frozen=True)
class Reference:
    name: str
    family: str
    model_length: float
    minimum_metres: float
    maximum_metres: float
    relative_error: float = 0.0
    source: str = "plausibility prior"
    joint_constraint: str | None = None

    def interval(self):
        nom, lo, hi, err = (self.model_length, self.minimum_metres,
                            self.maximum_metres, self.relative_error)
        if not (all(map(isfinite, (nom, lo, hi, err)))
                and nom > 0 and 0 < lo <= hi and 0 <= err < 1):
            raise ValueError(f"invalid scale reference: {self.name}")
        return lo / (nom * (1 + err)), hi / (nom * (1 - err))


def scale_consensus(references):
    """Report one vote per family and keep disagreements visible.

    The within-family hull keeps similar priors (e.g. two windows) from
    producing fictitious precision. The returned bounds are not confidence
    intervals. Geometry, undistortion and independence remain caller concerns.
    """
    refs = tuple(references)
    _validate_references(refs)
    hulls, internal = _family_bounds(refs)
    result = {"bounds": None, "centre": None, "family_bounds": hulls,
              "references": [r.name for r in refs],
              "interpretation": "plausibility, not a calibrated probability"}
    if internal:
        return dict(result, status="disagreement", internal_conflicts=internal)
    if len(hulls) < 2:
        return dict(result, status="insufficient_families")
    low = max(lo for lo, _ in hulls.values())
    high = min(hi for _, hi in hulls.values())
    if low > high:
        return dict(result, status="disagreement")
    centre = median((a+b)/2 for a, b in hulls.values())
    return dict(result, status="overlap", bounds=(low, high),
                centre=max(low, min(high, centre)))



def _validate_references(refs):
    seen = set()
    for r in refs:
        if not r.name or not r.family or r.name in seen:
            raise ValueError("references need unique names and a family")
        name = r.joint_constraint
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise ValueError("joint constraint must be a nonempty string")
        seen.add(r.name)


def _family_bounds(refs, sensitivity=0.):
    """Repeated parallels vote once; different constraints of one assembly must coexist."""
    families, joint, failures = {}, {}, []
    for r in refs:
        a, b = r.interval()
        pair = (a/(1+sensitivity), b/(1-sensitivity))
        if r.joint_constraint is None:
            families.setdefault(r.family, []).append(pair)
        else:
            joint.setdefault((r.family, r.joint_constraint), []).append(pair)
    for (family, cluster), intervals in sorted(joint.items()):
        lo, hi = max(a for a, _ in intervals), min(b for _, b in intervals)
        if lo > hi:
            failures.append({"family":family, "joint_constraint":cluster, "gap":lo-hi})
            continue
        families.setdefault(family, []).append((lo, hi))
    hulls = {family: (min(x[0] for x in bounds), max(x[1] for x in bounds))
             for family, bounds in sorted(families.items())}
    return hulls, failures

def diagnose_scale(references, *, max_extra_relative_error=.25):
    """Explain conflicting standards without silently relaxing them.

    Pair gaps are in metres per local scene unit. The leave-one-out scenarios
    identify where reinspection would matter; they are not grounds for
    discarding a conflicting family. The extra error is merely sensitivity,
    never a fitted camera error or permission to apply a scale.
    """
    from itertools import combinations

    if not isfinite(max_extra_relative_error) or not 0 <= max_extra_relative_error < 1:
        raise ValueError("invalid maximum sensitivity")
    refs = tuple(references)
    strict = scale_consensus(refs)
    hulls = strict["family_bounds"]
    conflicts = []
    for (a, (lo_a, hi_a)), (b, (lo_b, hi_b)) in combinations(hulls.items(), 2):
        if hi_a < lo_b:
            conflicts.append({"low_family": a, "high_family": b, "gap": lo_b-hi_a})
        if hi_b < lo_a:
            conflicts.append({"low_family": b, "high_family": a, "gap": lo_a-hi_b})
    leave_out = {
        f: scale_consensus(r for r in refs if r.family != f) for f in sorted({r.family for r in refs})
    }
    # Keep original error provenance: enlarge each original interval
    # multiplicatively, not by pretending camera error was measured.
    def overlap(e):
        bounds, conflict = _family_bounds(refs, e)
        if conflict or len(bounds)<2:
            return None
        low = max(a for a, _ in bounds.values())
        high = min(b for _, b in bounds.values())
        return (low, high) if low <= high else None

    sensitivity = None
    if strict["status"] == "disagreement" and overlap(max_extra_relative_error):
        lo, hi = 0., max_extra_relative_error
        for _ in range(40):
            m = (lo+hi)/2
            if overlap(m):
                hi = m
            else:
                lo = m
        sensitivity = {"minimum_additional_error": hi, "overlap": overlap(hi),
                       "use_for_geometry": False}
    return {"strict": strict, "pair_conflicts": conflicts, "leave_one_family_out": leave_out,
            "sensitivity_only": sensitivity,
            "families_to_reinspect": [f for f, r in leave_out.items()
                                      if strict["status"] == "disagreement" and r["status"] == "overlap"],
            "metric_scale_verified": False}
