"""Reversible coarse building volumes and evidence-conditioned assembly alternatives.

No material rule supplies a measured dimension or asserts structural adequacy.
The six stages are a review order, not a licence to fill occluded geometry.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType

from .models import ExteriorMaterial

REVIEW_ORDER = (
    "envelope_and_proportions", "organisation_and_use", "materials_and_assemblies",
    "interfaces_and_bearing", "geometry_and_photos", "secondary_detail",
)


@dataclass(frozen=True)
class Assembly:
    name: str
    alternatives: tuple[str, ...]
    seek: tuple[str, ...]
    unknown: tuple[str, ...]


_ASSEMBLIES = {
    ("cover", ExteriorMaterial.METAL): Assembly(
        "thin_cover_over_separate_structure",
        ("folded_sheet_or_standing_seam", "another_metal_cover"),
        ("repeat_pattern_along_slope", "folded_eave", "roof_plane_wall_contact"),
        ("alloy", "gauge", "pitch", "framing", "fasteners"),
    ),
    ("raised_deck", ExteriorMaterial.TIMBER): Assembly(
        "deck_over_distinct_bearing_system",
        ("wall_side_bearing_with_outer_posts", "independent_frame"),
        ("beam_under_board_edge", "post_head_contact", "brace_endpoints", "wall_interface"),
        ("board_thickness", "member_sections", "fasteners", "footing"),
    ),
    ("landing_over_void", ExteriorMaterial.MASONRY): Assembly(
        "walking_slab_preserves_void",
        ("jambs_and_header", "slab_with_separate_wall_or_columns"),
        ("both_jambs", "soffit", "unblocked_route", "stair_and_deck_contacts"),
        ("slab_thickness", "reinforcement", "support_capacity", "hidden_connections"),
    ),
}
_ASSEMBLIES[("landing_over_void", ExteriorMaterial.CONCRETE)] = _ASSEMBLIES[
    ("landing_over_void", ExteriorMaterial.MASONRY)
]
ASSEMBLIES = MappingProxyType(_ASSEMBLIES)


def assembly_choices(role: str, material: ExteriorMaterial, *, cue_ids: tuple[str, ...]):
    """Require evidence, not a regional label or an RGB colour, before specialising."""
    if not any(c.strip() for c in cue_ids):
        return None
    return ASSEMBLIES.get((role, material))


@dataclass(frozen=True)
class Footprint:
    x0: float
    x1: float
    y0: float
    y1: float

    def __post_init__(self):
        if not (all(map(isfinite, (self.x0, self.x1, self.y0, self.y1)))
                and self.x0 < self.x1 and self.y0 < self.y1):
            raise ValueError("Expected a finite non-empty footprint.")

    @property
    def area(self):
        return (self.x1-self.x0)*(self.y1-self.y0)

    def plan_overlap_m2(self, other: Footprint) -> float:
        return (max(0., min(self.x1, other.x1)-max(self.x0, other.x0)) *
                max(0., min(self.y1, other.y1)-max(self.y0, other.y0)))

    def shared_edge_m(self, other: Footprint) -> float:
        """Side contact only. An overlap is not a transition surface."""
        if self.plan_overlap_m2(other) > 1e-8:
            return 0.
        eps = 1e-8
        if min(abs(self.x1-other.x0), abs(self.x0-other.x1)) < eps:
            return max(0., min(self.y1, other.y1)-max(self.y0, other.y0))
        if min(abs(self.y1-other.y0), abs(self.y0-other.y1)) < eps:
            return max(0., min(self.x1, other.x1)-max(self.x0, other.x0))
        return 0.


def transfer_inspection(high: Footprint, low: tuple[Footprint, ...], step_m: float):
    """Distinguish adjacency in plan from possible access; never infer a verified step."""
    if not low or not isfinite(step_m):
        raise ValueError("Expected lower parts and a finite signed step.")
    # Use a maximum rather than adding shared edges: fragments may share spans.
    shared = max(high.shared_edge_m(part) for part in low)
    overlap = max(high.plan_overlap_m2(part) for part in low)
    if overlap > 1e-8:
        status = "plan_conflict"
    elif shared < 1e-8 or step_m <= 0:
        status = "missing_positive_step_interface"
    else:
        status = "candidate_interface_only"
    return {"max_part_plan_overlap_m2": round(overlap, 6), "longest_shared_edge_m": round(shared, 6),
            "model_step_m": round(step_m, 6), "status": status, "walkability_verified": False}
