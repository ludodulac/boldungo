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
    families = {}
    seen = set()
    for ref in refs:
        if not ref.name or not ref.family or ref.name in seen:
            raise ValueError("references need unique names and a family")
        seen.add(ref.name)
        families.setdefault(ref.family, []).append(ref.interval())
    hulls = {family: (min(x[0] for x in bounds), max(x[1] for x in bounds))
             for family, bounds in sorted(families.items())}
    result = {"bounds": None, "centre": None, "family_bounds": hulls,
              "references": [r.name for r in refs],
              "interpretation": "plausibility, not a calibrated probability"}
    if len(hulls) < 2:
        return dict(result, status="insufficient_families")
    low = max(lo for lo, _ in hulls.values())
    high = min(hi for _, hi in hulls.values())
    if low > high:
        return dict(result, status="disagreement")
    centre = median((a+b)/2 for a, b in hulls.values())
    return dict(result, status="overlap", bounds=(low, high),
                centre=max(low, min(high, centre)))
