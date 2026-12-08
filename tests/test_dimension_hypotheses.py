from dataclasses import replace
import pytest

from brickhouse.vision.dimension_hypotheses import Anchor, PoseCheck, RatioCheck, inspect_dimensions, inspect_ratio


def anchor(id,family,span,**opts):
    return Anchor(id,family,1,span,"photo-guided scene",**opts)


def test_incompatible_joint_stair_width_and_rise():
    anchors=[anchor("front","door",(1.2,1.4)), anchor("terrace","guard",(1.1,1.5)),
             anchor("lower-rise","stair",(.9,1.1),joint="stair-layout"),
             anchor("upper-going","stair",(1.2,1.4),joint="stair-layout")]
    data=inspect_dimensions(anchors)
    assert data["joint_conflicts"][0]["gap"] == pytest.approx(.1)
    assert data["scale_status"]=="disagreement"
    assert data["scale_centre"] is None
    assert data["possible_causes"][0]["cause"]=="incompatible_constraints_of_one_assembly"
    assert data["admissible_scale_interval_only"] is None


def test_prior_and_pixel_provenance_are_not_metrics():
    anchors=[anchor("blind","door",(1.2,1.4),visibility="partly_occluded"),
             anchor("code","guard",(1.,1.4),prior_kind="legal_limit"),
             anchor("raw","window",(.8,1.3),quantity_source="unrectified_pixels"),
             anchor("relative","door",(1.2,1.4))]
    d=inspect_dimensions(anchors)
    assert [a["id"] for a in d["excluded_anchors"]]==["blind","code","raw"]
    assert d["scale_status"]=="insufficient_families"
    with pytest.raises(ValueError,match="evaluation only"):
        inspect_dimensions([replace(anchors[0],provenance="owner-measure")])
    with pytest.raises(ValueError,match="unique"):
        inspect_dimensions([anchors[0],anchors[0]])


def test_ratio_independent_of_scale_but_requires_projection_comparability():
    ratio=RatioCheck("door-window","P1",(100,90),(1.,1.5),("front","side"),("z","z"),"manual exterior edges",
                     projection="single_plane_metric",metric_rectification_verified=True)
    assert inspect_ratio(ratio)["cause"]=="rectification_does_not_transfer_across_depth"
    assert inspect_ratio(replace(ratio,planes=("front","front")))["status"]=="relative_geometry_conflict"
    assert inspect_ratio(replace(ratio,planes=("front","front"),model_lengths=(100,90)))["status"]=="compatible"
    assert not inspect_ratio(ratio)["metric_scale_contribution"]


def test_pose_sensitivity_is_not_a_geometry_upgrade():
    rows=inspect_dimensions([],poses=[PoseCheck("P3","camera perturbation",(-.01,.03)),
                                    PoseCheck("P5","camera perturbation",(.02,.03),True)])["poses"]
    assert rows[0]["finding"]=="conclusion_changes_with_pose"
    assert rows[1]["finding"]=="candidate_regresses_across_tested_poses"
    assert all(not x["geometry_proven"] for x in rows)


def test_camera_ratio_requires_projected_model_lengths_not_3d_span():
    ratio=RatioCheck("roof-opening","P2",(100,90),(1.,1.5),("front","side"),("z","z"),"manual exterior edges",
                     projection="verified_camera_render",metric_rectification_verified=True)
    assert inspect_ratio(ratio)["cause"]=="camera_comparison_requires_projected_model_lengths"
    assert inspect_ratio(replace(ratio,model_length_space="render_pixels"))["status"]=="reprojection_conflict"
    assert inspect_ratio(replace(ratio,metric_rectification_verified=False))["cause"]=="camera_geometry_not_verified"
