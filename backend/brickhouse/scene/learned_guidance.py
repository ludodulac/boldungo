"""Use learned overlaps to order architectural inquiries, not to certify geometry."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Iterable


@dataclass(frozen=True)
class ViewOverlap:
    method: str
    left: int
    right: int
    held_cells_pass: bool

    def __post_init__(self):
        if not self.method or not 1<=self.left<self.right or type(self.held_cells_pass) is not bool:
            raise ValueError("An overlap requires an ordered pair and an actual independent-cell decision")


@dataclass(frozen=True)
class PhotoInquiry:
    component: str
    views: tuple[int,...]
    architectural_question: str

    def __post_init__(self):
        if (not self.component or not self.architectural_question or len(self.views)<2
                or tuple(sorted(set(self.views))) != self.views or min(self.views)<1):
            raise ValueError("An inquiry needs an identified component and distinct ordered source views")


def prioritize_inquiries(inquiries: Iterable[PhotoInquiry], overlaps: Iterable[ViewOverlap]):
    """Return visual leads without assuming their matches are on the component.

    Several methods on the same pair are correlated observations, not votes
    for correctness. Unrelated points, planar degeneracy, private surroundings,
    unknown scale and a lack of whole-view holdout preclude geometry transfer.
    """
    pairs = {}
    for overlap in overlaps:
        by_method = pairs.setdefault((overlap.left,overlap.right),{})
        if overlap.method in by_method:
            raise ValueError("Duplicate method and pair")
        by_method[overlap.method] = overlap.held_cells_pass
    rows = []
    for inquiry in inquiries:
        candidates = []
        for left,right in combinations(inquiry.views,2):
            checks = pairs.get((left,right),{})
            if any(checks.values()):
                candidates.append({"views":[left,right],
                                   "supporting_methods":sorted(k for k,v in checks.items() if v),
                                   "not_supported_by":sorted(k for k,v in checks.items() if not v)})
        rows.append({"component":inquiry.component,"question":inquiry.architectural_question,
                     "candidate_pairs":candidates,"independent_metric_support":False,
                     "status":"search_these_pairs_for_component_matches" if candidates else "no_supported_pair",
                     "geometry_update_authorized":False})
    return rows
