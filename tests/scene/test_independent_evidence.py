import json

import pytest

from brickhouse.scene.independent_evidence import Prediction, compare_predictions


def row(method, value, sources, *, name="main", frame=None, **kwargs):
    return Prediction(method, "terrace", "depth", value, sources,
                      hypothesis=name, frame=frame, **kwargs)


def test_same_image_and_transitive_bridge_do_not_produce_three_independent_votes():
    rows = [row("appearance", "deep", ("P3-sha",)),
            row("construction", "deep", ("P4-sha", "FCBA.pdf")),
            row("multiview", "deep", ("P3-sha", "P4-sha"))]
    result = compare_predictions(rows)["findings"][0]
    assert result["status"] == "agreement_on_shared_evidence"
    assert result["dependence_groups"] == [[0, 1, 2]]
    assert result["independent_source_group_count"] == 1


def test_conflicting_predictions_remain_even_when_both_use_the_same_source():
    result = compare_predictions([row("visual", (.15,.19), ("same-photo",), frame="front-ratio"),
                                  row("construction", (.25,.29), ("same-photo",), frame="front-ratio")
                                  ])["findings"][0]
    assert result["status"] == "contradiction"
    assert result["comparisons"][0]["gap"] == pytest.approx(.06)
    assert result["comparisons"][0]["shared_sources"] == ["same-photo"]


def test_numerically_equal_different_frames_are_incomparable():
    result = compare_predictions([row("visual", (2,3), ("photo",), frame="pixels"),
                                  row("construction", (2,3), ("manual",), frame="metres")
                                  ])["findings"][0]
    assert result["status"] == "incomparable"
    assert result["comparisons"][0]["result"] == "incomparable_frames"


def test_distinct_hypotheses_in_same_method_not_independent_and_occluded_not_promoted():
    result = compare_predictions([row("visual", "solid", ("photo-a",), name="simple"),
                                  row("visual", "open", ("photo-b",), name="complex", occluded=True)])
    assert result["findings"][0]["independent_source_group_count"] == 1
    assert result["findings"][0]["contains_occluded_proposal"]
    assert result["findings"][0]["status"] == "contradiction"
    assert result["promoted_geometry"] is False
    assert not result["metric_validation_established_by_arbitration"]


def test_intersecting_intervals_or_small_gaps_converge_without_metric_validation():
    result = compare_predictions([row("appearance", (.20,.30), ("P3",), frame="unitless"),
                                  row("construction", (.31,.34), ("P4",), frame="unitless")])
    assert result["findings"][0]["status"] == "convergent_not_validated"
    assert json.dumps(result, allow_nan=False)
    assert not result["findings"][0]["promoted"]


def test_submitted_metric_validation_requires_own_provenance_and_is_not_strengthened():
    with pytest.raises(ValueError):
        row("survey", (1,1), ("photo",), basis="metric_validated", frame="metres")
    result = compare_predictions([row("survey", (1,1), ("photo",), basis="metric_validated",
                                      frame="metres", validation_id="signed-calibration")])
    assert result["findings"][0]["submitted_validation_ids"] == ["signed-calibration"]
    assert not result["metric_validation_established_by_arbitration"]


@pytest.mark.parametrize("value,frame", [([3,2],"metres"),([1,float("nan")],"ratio"),
                                          ([False,1],"ratio"),([1,2],None)])
def test_bad_intervals(value,frame):
    with pytest.raises(ValueError):
        row("bad", value, ("valid-source",), frame=frame)


def test_duplicate_ids_rejected_not_silently_overweighted():
    p = row("visual", "open", ("P1",))
    with pytest.raises(ValueError, match="Duplicate"):
        compare_predictions([p,p])
