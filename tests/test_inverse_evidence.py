import pytest

from brickhouse.vision.inverse_evidence import Cue, PoseAlternative, assess_feature, pose_consensus


def test_a_coincidence_and_a_shadow_are_never_physical_evidence():
    result = assess_feature([
        Cue("wide", "projected_contact", True), Cue("closeup", "dark_patch", True),
        Cue("wide", "contact_traced"), Cue("closeup", "recess_stop"),
    ])
    assert result["contact"].status == result["passage"].status == "unknown"


def test_repeated_same_view_does_not_promote_contact():
    one = Cue("oblique", "contact_traced", True)
    finding = assess_feature([one, one])["contact"]
    assert finding.status == "provisional"
    assert finding.views == ("oblique",)
    result = assess_feature([one, Cue("side", "contact_traced", True)])
    assert result["contact"].status == "supported"
    assert result["contact"].alternative == "shared_contact"


def test_visible_gap_does_not_get_outvoted_by_more_photos():
    result = assess_feature([
        Cue("oblique", "contact_traced", True), Cue("front", "contact_traced", True),
        Cue("side", "separation_traced", True),
    ])
    assert result["contact"].status == "conflict"
    assert result["contact"].alternative is None


def test_jamb_is_relief_only_and_not_metric():
    result = assess_feature([Cue(i, "jamb_return", True) for i in ("front", "oblique")])
    assert result["passage"].alternative == "relief_without_confirmed_exit_or_stop"
    assert result["passage"].status == "supported"


def test_stop_and_exit_not_interchangeable():
    stop = Cue("front", "recess_stop", True)
    exit_view = Cue("back", "traversed_exit", True)
    assert assess_feature([stop])["passage"].alternative == "recessed_stop"
    assert assess_feature([exit_view])["passage"].alternative == "through"
    assert assess_feature([stop, exit_view])["passage"].status == "conflict"


def test_trace_across_face_can_refute_apparent_opening_or_conflict_with_reveal():
    face = Cue("front", "face_continuous", True)
    assert assess_feature([face, Cue("side", "dark_patch", True)])["passage"].alternative == "no_opening_in_face"
    assert assess_feature([face, Cue("side", "jamb_return", True)])["passage"].status == "conflict"


def test_stable_alignment_not_a_length_under_focal_ambiguity():
    result = pose_consensus([
        PoseAlternative("wide", "inset", (.01, .08)),
        PoseAlternative("long", "inset", (.04, .20)),
    ], relative_tolerance=.03)
    assert result["alignment"] == "inset"
    assert result["offset_sign"] == 1
    assert result["offset_envelope"] == (.01, .20)
    assert result["size_status"] == "ambiguous"
    assert not result["independent_scale"]


def test_overlap_zero_and_mixed_alignment_remain_unknown():
    result = pose_consensus([
        PoseAlternative("wide", "right", (-.003, .005)),
        PoseAlternative("long", "left", (-.004, .003)),
    ], relative_tolerance=.01)
    assert result["alignment"] is result["offset_sign"] is None
    assert result["size_status"] == "stable_relative"


def test_pose_boundary_validation():
    hypothesis = PoseAlternative("wide", "parallel", (0, .1))
    assert pose_consensus([hypothesis], relative_tolerance=.1)["size_status"] == "unknown"
    with pytest.raises(ValueError):
        pose_consensus([hypothesis, hypothesis], relative_tolerance=.1)
    with pytest.raises(ValueError):
        PoseAlternative("bad", "parallel", (1, 0))
