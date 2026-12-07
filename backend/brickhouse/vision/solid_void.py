"""Finite-volume portal checks. A dark patch never counts as a depth witness."""
from dataclasses import dataclass
from math import isfinite
from typing import Literal

from .architectural_join import CellBox


@dataclass(frozen=True)
class Mouth:
    axis: Literal[0, 1]
    plane: float
    inward: Literal[-1, 1]
    lateral: tuple[float, float]
    elevation: tuple[float, float]

    def __post_init__(self):
        if (self.axis not in (0, 1) or self.inward not in (-1, 1)
            or len(self.lateral) != 2 or len(self.elevation) != 2
            or not all(isfinite(x) for x in (self.plane, *self.lateral, *self.elevation))
            or self.lateral[0] >= self.lateral[1] or self.elevation[0] >= self.elevation[1]):
            raise ValueError("Invalid upright portal frame")

    def prism(self, depth: float) -> CellBox:
        """Interior volume, not a statement of whether it is open at its far end."""
        if not isfinite(depth) or depth <= 0:
            raise ValueError("Depth must be strictly positive")
        low, high = map(list, (self.lateral[:1] * 2 + self.elevation[:1],
                               self.lateral[1:] * 2 + self.elevation[1:]))
        low[self.axis], high[self.axis] = sorted((self.plane, self.plane + depth * self.inward))
        return CellBox(tuple(low), tuple(high))

    def facing(self, camera_xy: tuple[float, float]) -> float:
        """Frontal cosine, zero means grazing, negative means back-facing."""
        center = [sum(self.lateral)/2] * 2
        center[self.axis] = self.plane
        d = tuple(c-v for c, v in zip(camera_xy, center, strict=True))
        length = (d[0]**2+d[1]**2)**.5
        return -d[self.axis]*self.inward/length if length else 0.


@dataclass(frozen=True)
class DepthWitness:
    view: str
    minimum_clear: float | None = None
    observed_stop: tuple[float, float] | None = None
    independent_exit: bool = False
    # True only after assigning the feature to this portal, not simply dark
    # or coincident. Pots, shadows and unresolved features cannot vote.
    tied_to_structure: bool = False


def intersect(a: CellBox, b: CellBox) -> bool:
    return all(min(ah, bh) > max(al, bl)
               for al, ah, bl, bh in zip(a.lo, a.hi, b.lo, b.hi, strict=True))


def inspect_void(mouth: Mouth, depth: float, masonry: list[CellBox],
                 witnesses: list[DepthWitness]) -> dict:
    protected = mouth.prism(depth)
    conflicts = [i for i, block in enumerate(masonry) if intersect(block, protected)]
    valid = [w for w in witnesses if w.tied_to_structure]
    if any(w.minimum_clear is not None and
           (not isfinite(w.minimum_clear) or w.minimum_clear < 0) for w in valid):
        raise ValueError("Invalid free-depth witness")
    stops = [w for w in valid if w.observed_stop is not None]
    if any(not all(isfinite(v) for v in w.observed_stop) or
           not 0 <= w.observed_stop[0] <= w.observed_stop[1] for w in stops):
        raise ValueError("Invalid backing-plane interval")
    minimum = max((w.minimum_clear for w in valid if w.minimum_clear is not None), default=None)
    window = (max(w.observed_stop[0] for w in stops), min(w.observed_stop[1] for w in stops)) if stops else None
    independent = len({w.view for w in stops}) >= 2
    exits = len({w.view for w in valid if w.independent_exit}) >= 2
    contradiction = bool(window and (window[0] > window[1]
                         or (minimum is not None and minimum > window[1])))
    contradiction |= bool(stops and exits)
    status = ("conflicting_evidence" if contradiction else "bounded" if independent else
              "exit_observed_route_unverified" if exits else "unknown")
    if window and independent and not contradiction and minimum is not None:
        window = (max(window[0], minimum), window[1])
    return {"masonry_intrusions": conflicts, "photo_depth": status, "proven_lower_bound": minimum,
            "depth_interval": window if status == "bounded" else None,
            "model_too_shallow": ((minimum is not None and depth < minimum) or
                                  (status == "bounded" and depth < window[0])),
            "model_too_deep": status == "bounded" and depth > window[1]}


def corner_order_residual(observed: float, estimated: float, *, uncertainty: float) -> str:
    """Compare signed image-width offsets of the *same* jamb and outside corner.

    This tests the bounded faces' ordering at the same height, not a 3D
    angle or a match to a brighter/darker region. Near-coincident anchors
    abstain, as do missing observations at the call site.
    """
    if not all(isfinite(x) for x in (observed, estimated, uncertainty)) or uncertainty <= 0:
        raise ValueError("Invalid image order observations")
    if min(abs(observed), abs(estimated)) <= uncertainty:
        return "unresolved"
    return "consistent" if (observed > 0) == (estimated > 0) else "contradicted"
