from brickhouse.vision.proportion_evidence import Reference, diagnose_scale
import pytest


def test_disagreement_is_explained_but_not_removed():
    result = diagnose_scale([
        Reference("door-at-entry", "door", 1.0, 1.32, 1.55),
        Reference("another-door", "door", 1.0, 1.33, 1.50),
        Reference("riser", "stair", 1.0, 1.03, 1.18),
        Reference("guard", "rail", 1.0, 1.11, 1.41),
    ])
    assert result["strict"]["status"] == "disagreement"
    assert result["strict"]["centre"] is None
    assert result["families_to_reinspect"] == ["door", "stair"]
    assert result["pair_conflicts"] == [
        {"low_family": "stair", "high_family": "door", "gap": pytest.approx(.14)}]
    assert result["sensitivity_only"]["minimum_additional_error"] == pytest.approx(.056)
    assert not result["sensitivity_only"]["use_for_geometry"]
    assert not result["metric_scale_verified"]


def test_no_metric_claim_with_one_repeated_family():
    result = diagnose_scale([Reference(str(i), "door", 1., 1.2, 1.5) for i in range(10)])
    assert result["strict"]["status"] == "insufficient_families"
    assert not result["sensitivity_only"]
    assert not result["metric_scale_verified"]


def test_incompatible_riser_and_giron_are_not_combined_into_wide_hull():
    refs = [Reference("riser", "stair", 1., 1.22, 1.30, joint_constraint="flight"),
            Reference("going", "stair", 1., 1.01, 1.14, joint_constraint="flight"),
            Reference("door", "door", 1., 1.13, 1.43),
            Reference("rail", "rail", 1., 1.12, 1.35)]
    found = diagnose_scale(refs)
    assert found["families_to_reinspect"] == ["stair"]
    assert found["strict"]["status"] == "disagreement"
    assert found["strict"]["internal_conflicts"][0]["joint_constraint"] == "flight"
    assert found["strict"]["internal_conflicts"][0]["gap"] == pytest.approx(.08)
    assert found["sensitivity_only"]["minimum_additional_error"] > 0
