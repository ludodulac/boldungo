"""Diagnose scale and image-ratio conflicts without estimating a metric scale.

This is evidence triage, not camera calibration or construction advice. A prior
represents a plausible range, not a measured length or a legal requirement.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from .proportion_evidence import Reference, diagnose_scale


def _positive(value):
    return type(value) in (float, int) and isfinite(value) and value > 0


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _bounds(bounds, *, signed=False):
    if (not isinstance(bounds, (tuple,list)) or len(bounds)!=2 or
            not all(type(v) in (float,int) and isfinite(v) for v in bounds) or
            (not signed and bounds[0]<=0) or bounds[0]>bounds[1]):
        raise ValueError(f"invalid uncertainty interval: {bounds!r}")
    return tuple(bounds)


def _forbid_owner(source):
    if not _text(source):
        raise ValueError("name the evidence source")
    if any(x in source.casefold() for x in ("owner-measure", "owner_", "cote propriétaire", "cote fournie",
                                            "mesure propriétaire", "owner measurement")):
        raise ValueError("owner measurements are evaluation only")


@dataclass(frozen=True)
class Anchor:
    id: str
    family: str
    model_length: float
    prior_metres: tuple[float, float]
    provenance: str
    object_id: str | None = None
    view: str | None = None
    plane: str | None = None
    axis: str | None = None
    joint: str | None = None
    relative_error: float = 0.
    quantity_source: str = "model_geometry"
    visibility: str = "clear"
    prior_kind: str = "plausible"
    role_certainty: str = "observed"
    metric_rectification_verified: bool = False


@dataclass(frozen=True)
class RatioCheck:
    id: str
    view: str
    photo_lengths: tuple[float, float]
    model_lengths: tuple[float, float]
    planes: tuple[str, str]
    axes: tuple[str, str]
    source: str
    fractional_error: float = .05
    projection: str = "unrectified"
    metric_rectification_verified: bool = False
    equal_depth_verified: bool = False
    model_length_space: str = "scene"


@dataclass(frozen=True)
class PoseCheck:
    id: str
    source: str
    change_across_poses: tuple[float, float]  # Candidate error minus reference.
    independent_pose_control: bool = False


def _check_anchor(a):
    _forbid_owner(a.provenance)
    lo, hi = _bounds(a.prior_metres)
    if not _text(a.id) or not _text(a.family):
        raise ValueError("anchor needs unique identity and a family")
    if a.quantity_source not in {"model_geometry","rectified_model_projection","unrectified_pixels"}:
        raise ValueError("quantity_source not supported")
    if a.visibility not in {"clear","partly_occluded","hidden"}:
        raise ValueError("visibility not supported")
    if a.prior_kind not in {"plausible","legal_limit","unknown"} or a.role_certainty not in {"observed","inferred","unknown"}:
        raise ValueError("unrecognized standard or role")
    ref = Reference(a.id,a.family,a.model_length,lo,hi,a.relative_error,a.provenance,a.joint)
    interval = ref.interval()
    issues = []
    if a.quantity_source == "unrectified_pixels":
        issues.append("pixel_length_cannot_vote_for_metric_scale")
    elif a.quantity_source == "rectified_model_projection":
        if not all(map(_text,(a.view,a.plane,a.axis))):
            issues.append("rectified_reference_missing_plane_view_or_axis")
        if a.metric_rectification_verified is not True:
            issues.append("metric_aspect_not_verified")
    if a.visibility != "clear":
        issues.append("anchor_not_fully_visible")
    if a.prior_kind != "plausible":
        issues.append("standard_is_not_a_typical_range")
    if a.role_certainty == "unknown":
        issues.append("unresolved_object_role")
    return ref, {"id":a.id,"object_id":a.object_id,"family":a.family,"view":a.view,"plane":a.plane,
                 "axis":a.axis,"joint":a.joint,"provenance":a.provenance,
                 "conditional_interval":interval if not issues else None,"excluded":issues,
                 "prior_metres":list(a.prior_metres)}


def inspect_ratio(r):
    """Compare a ratio only after establishing the relevant projection geometry."""
    _forbid_owner(r.source)
    if not _text(r.id) or not _text(r.view):
        raise ValueError("name each ratio and view")
    for pair in (r.photo_lengths,r.model_lengths):
        if not isinstance(pair,(tuple,list)) or len(pair)!=2 or not all(_positive(v) for v in pair):
            raise ValueError("two positive finite lengths are required for each ratio")
    for pair in (r.planes,r.axes):
        if not isinstance(pair,(tuple,list)) or len(pair)!=2 or not all(_text(v) for v in pair):
            raise ValueError("name both sample planes and orientations")
    e = r.fractional_error
    if type(e) not in (int,float) or not isfinite(e) or not 0<=e<1:
        raise ValueError("ratio error must be below one")
    if r.projection not in {"unrectified","single_plane_metric","frontoparallel","verified_camera_render"}:
        raise ValueError("unrecognized projection")
    if r.model_length_space not in {"scene","render_pixels"}:
        raise ValueError("unrecognized model length space")
    failure = None
    if r.projection == "verified_camera_render":
        if r.metric_rectification_verified is not True:
            failure = "camera_geometry_not_verified"
        elif r.model_length_space != "render_pixels":
            failure = "camera_comparison_requires_projected_model_lengths"
    elif r.model_length_space != "scene":
        failure = "plane_comparison_requires_scene_lengths"
    elif r.projection == "single_plane_metric":
        if r.planes[0]!=r.planes[1]:
            failure = "rectification_does_not_transfer_across_depth"
        elif r.metric_rectification_verified is not True:
            failure = "metric_aspect_not_verified"
    elif r.projection=="frontoparallel":
        if r.planes[0]!=r.planes[1] or r.equal_depth_verified is not True:
            failure = "same_depth_not_verified"
        elif r.axes[0]!=r.axes[1] and r.metric_rectification_verified is not True:
            failure = "different_axes_without_metric_aspect"
    else:
        failure = "unrectified_foreshortening_or_depth"
    a,b=r.photo_lengths; x,y=r.model_lengths
    observed=(a*(1-e)/(b*(1+e)),a*(1+e)/(b*(1-e)))
    ratio=x/y
    status = ("unresolved_projection" if failure else "compatible" if observed[0]<=ratio<=observed[1]
              else "reprojection_conflict" if r.projection=="verified_camera_render" else "relative_geometry_conflict")
    return {"id":r.id,"view":r.view,"source":r.source,"projection":r.projection,
            "photo_ratio_interval":observed,"candidate_ratio":ratio,
            "status":status,"cause":failure,"metric_scale_contribution":False}


def inspect_pose(p):
    _forbid_owner(p.source)
    if not _text(p.id):
        raise ValueError("name each pose check")
    lo,hi=_bounds(p.change_across_poses,signed=True)
    if lo < 0 < hi:
        finding="conclusion_changes_with_pose"
    elif hi < 0:
        finding="candidate_improves_across_tested_poses"
    elif lo > 0:
        finding="candidate_regresses_across_tested_poses"
    else:
        finding="no_strict_difference"
    return {"id":p.id,"source":p.source,"change_across_poses":(lo,hi),"finding":finding,
            "independent_pose_control":p.independent_pose_control is True,
            "geometry_proven":False}


def inspect_dimensions(anchors, *, ratios=(), poses=()):
    accepted, exclusions, details, rejected_sources, ids = [], [], [], set(), set()
    for a in anchors:
        ref, detail = _check_anchor(a)
        if a.id in ids:
            raise ValueError("anchor IDs must be unique")
        ids.add(a.id)
        details.append(detail)
        if detail["excluded"]:
            exclusions.append(detail)
            if a.view:
                rejected_sources.add(a.view)
        else:
            accepted.append(ref)
    scale = diagnose_scale(accepted)
    supporting=set()
    for row in details:
        if not row["excluded"] and row["view"]:
            supporting.add(row["view"])
    strict=scale["strict"]
    ratio=[inspect_ratio(r) for r in ratios]
    pose=[inspect_pose(p) for p in poses]
    hypotheses=[]
    if strict.get("internal_conflicts"):
        hypotheses.append({"cause":"incompatible_constraints_of_one_assembly",
            "next_check":"Recount visible treads; reassess rise, run and hidden landings jointly."})
    if scale["pair_conflicts"]:
        hypotheses.append({"cause":"prior_role_or_relative_geometry_conflict",
            "next_check":"Compare object roles and endpoints; hold the family apart rather than average."})
    if any(r["status"]=="relative_geometry_conflict" for r in ratio):
        hypotheses.append({"cause":"relative_mismatch_independent_of_global_scale",
            "next_check":"Revise relative dimensions or facade orientation, not global scale."})
    if any(r["status"]=="reprojection_conflict" for r in ratio):
        hypotheses.append({"cause":"projected_model_or_camera_mismatch",
            "next_check":"Verify the camera on reserved background and wall anchors before moving geometry."})
    if any(r["finding"]=="conclusion_changes_with_pose" for r in pose):
        hypotheses.append({"cause":"pose_or_visibility_sensitivity",
            "next_check":"Hold geometry fixed while fitting the camera; evaluate held facade anchors."})
    if exclusions or any(r["status"]=="unresolved_projection" for r in ratio):
        hypotheses.append({"cause":"insufficient_comparability",
            "next_check":"Find unoccluded endpoints or rectify a common plane without transferring depths."})
    return {"scale_status":strict["status"],"admissible_scale_interval_only":strict["bounds"],
            "metrics_verified":False,"scale_centre":None,"diagnostic_only":True,
            "nominal_geometry_unchanged":True,
            "anchors":details,"excluded_anchors":exclusions,
            "distinct_named_views":sorted(supporting),"views_with_excluded_evidence":sorted(rejected_sources),
            "inter_family_conflicts":scale["pair_conflicts"],
            "joint_conflicts":strict.get("internal_conflicts",[]),
            "candidate_families_to_reinspect":scale["families_to_reinspect"],
            "family_bounds":strict["family_bounds"],"sensitivity_only":scale["sensitivity_only"],
            "ratios":ratio,"poses":pose,"possible_causes":hypotheses}
