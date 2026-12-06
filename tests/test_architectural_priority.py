"""The diagnostic queue never hides a major error in aggregate improvement."""
import json

import pytest

from brickhouse.vision.architectural_priority import (
    compare_architecture, evidence_from_comparison, inspect_architecture,
)


def cue(metric, loss, *, component=None, view="P2", projection="aligned", partition="holdout", **overrides):
    component = component or ("deck" if metric.startswith(("deck", "terrace", "guardrail")) else "house")
    return {"metric":metric, "loss":loss, "component":component, "view_id":view,
            "projection":projection, "partition":partition, "evidence_id":f"mask-{view}",
            "alignment_id":f"alignment-{view}", "photo_source_id":f"original-{view}",
            **overrides}


def compare(old, new):
    return compare_architecture(inspect_architecture(old), inspect_architecture(new))


def fit():
    return cue("silhouette", .06, partition="fit", view="P1")


def test_global_relation_and_individual_are_distinct_and_json_serializable():
    report = inspect_architecture([
        cue("guardrail", .80), cue("stair_landing_contact", .15),
        cue("deck_depth", None, projection="unknown"), cue("massing", .30),
        cue("terrace_coverage", .22),
    ])
    report = json.loads(json.dumps(report, allow_nan=False))
    assert [r["priority_rank"] for r in report["findings"]] == sorted(
        r["priority_rank"] for r in report["findings"])
    assert report["global"][0]["metric"] == "massing"
    assert report["relations"][0]["metric"] == "stair_landing_contact"
    assert "deck_depth" in report["components"]["deck"]["unknown_criteria"]
    assert report["symptoms"][0]["counts_for_architectural_progress"] is False
    assert {r["metric"] for r in report["primary"]} >= {
        "deck_width", "deck_depth", "deck_footprint", "deck_height", "deck_position",
    }


def test_an_envelope_gain_alone_is_not_an_improved_terrace():
    gate = compare([fit(), cue("terrace_coverage", .30)],
                   [fit(), cue("terrace_coverage", .02)])
    assert gate["decision"] == "insufficient"
    assert gate["improvements"] == []
    assert gate["diagnostic_changes"][0]["metric"] == "terrace_coverage"


def test_major_regression_cannot_be_cancelled_by_a_large_detail_gain():
    gate = compare([fit(), cue("massing", .15), cue("guardrail", .90)],
                   [fit(), cue("massing", .22), cue("guardrail", .10)])
    assert gate["decision"] == "reject"
    assert [r["metric"] for r in gate["regressions"]] == ["massing"]
    assert [r["metric"] for r in gate["improvements"]] == ["guardrail"]


def test_unknown_deck_components_block_promoting_a_guardrail_correction():
    gate = compare([fit(), cue("guardrail", .70)],
                   [fit(), cue("guardrail", .09)])
    assert gate["decision"] == "insufficient"
    assert gate["reason"] == "higher_priority_findings_unresolved"
    assert {x["metric"] for x in gate["blockers"]} >= {"deck_width","deck_depth","support_contact"}


def test_major_known_holdout_gain_accepted_with_same_evidence_and_no_regression():
    gate = compare([fit(), cue("orientation", .22), cue("guardrail", .67)],
                   [fit(), cue("orientation", .12), cue("guardrail", .67)])
    assert gate["decision"] == "accept"
    assert gate["best_priority_rank"] == 0
    assert gate["verified_improvements"][0]["projection"] == "aligned"


def test_component_fix_cannot_skip_a_persistent_higher_priority_massing_error():
    gate = compare([fit(), cue("orientation", .22), cue("chimney_presence", 1)],
                   [fit(), cue("orientation", .22), cue("chimney_presence", 0)])
    assert gate["decision"] == "insufficient"
    assert gate["blockers"][0]["reason"] == "higher_priority_error_remains"


def test_proxy_only_and_unnamed_alignment_cannot_validate_an_improvement():
    for overrides in ({"projection": "proxy"}, {"photo_source_id":None}, {"evidence_id":None}):
        gate = compare([fit(), cue("orientation", .20, **overrides)],
                       [fit(), cue("orientation", .01, **overrides)])
        assert gate["decision"] == "insufficient"
        assert not gate["verified_improvements"]


def test_same_original_in_two_partitions_and_changed_registration_are_rejected():
    re_use = cue("orientation", .40, photo_source_id="original-P1")
    assert compare([fit(), re_use], [fit(), {**re_use, "loss":.18}])["reason"] == "photo_reused_across_partitions"
    before = cue("orientation", .40)
    assert compare([fit(), before], [fit(), {**before, "loss":.18, "alignment_id":"new"}])[
        "reason"] == "measurement_protocol_changed"


def test_disappearing_bad_measurements_are_not_a_success():
    before = [fit(), cue("orientation", .40), cue("chimney_position", .80)]
    new = [fit(), cue("orientation", .12), cue("chimney_position", None)]
    assert compare(before, new)["reason"] == "lost_direct_measurement"


def test_model_joint_can_detect_regression_but_not_validate_a_photo_improvement():
    r = cue("support_contact", .20, view="model-joint", projection="model", partition="fit",
            photo_source_id=None, alignment_id=None)
    new = {**r, "loss":.01}
    assert compare([fit(), r], [fit(), new])["decision"] == "insufficient"
    assert compare([fit(), cue("orientation", .40), new],
                   [fit(), cue("orientation", .04), r])["decision"] == "reject"


def test_legacy_adapter_separates_missing_opening_and_keeps_mixed_terrace_as_symptom():
    report = {"projection":"proxy", "partition":"fit", "view_id":"p3", "photo_sha256":"ev",
              "photo_source_id":"source", "alignment_id":"proxy-a", "configuration":{},
              "metrics": {"terrace":{"loss":.50}, "opening_positions":{"loss":.51,
                          "by_opening":{"w1":1.,"w2":.02}, "missing_ids":["w1"]}}}
    result = inspect_architecture(evidence_from_comparison(report))
    table = {(r["component"], r["metric"]):r["loss"] for r in result["findings"]}
    assert table["openings/w1","opening_presence"] == 1
    assert table["openings/w2","opening_presence"] == 0
    assert table["terrace","deck_depth"] is None
    assert result["symptoms"][0]["metric"] == "terrace"
    assert not result["symptoms"][0]["counts_for_architectural_progress"]


def test_invalid_scope_cannot_create_a_score():
    with pytest.raises(ValueError, match="without an established measurement"):
        inspect_architecture([cue("massing", .40, projection="unknown")])
    with pytest.raises(ValueError, match="not a photographic holdout"):
        inspect_architecture([cue("massing", .40, projection="model")])
    with pytest.raises(ValueError, match="finite"):
        inspect_architecture([cue("massing", float("nan"))])
    with pytest.raises(ValueError, match="unique"):
        inspect_architecture([fit(),fit()])



def test_disjoint_deck_mask_change_cannot_claim_depth_gain_if_geometry_did_not_change():
    model = cue("deck_depth", .37, model_quantity=1.6)
    visually_better = {**model, "loss":.12}
    gate = compare([fit(),model], [fit(),visually_better])
    assert gate["decision"] == "insufficient"
    assert not gate["improvements"]
    assert gate["diagnostic_changes"][0]["attribution"] == "target_geometry_unchanged"


def test_attributed_deck_depth_improvement_requires_its_own_modeled_quantity():
    joint = cue("support_contact", 0., component="deck", view="j", projection="model", partition="fit",
                photo_source_id=None, alignment_id=None)
    before = cue("deck_depth", .45, model_quantity=1.6)
    after = {**before, "loss":.12, "model_quantity":2.4}
    gate = compare([fit(),joint,before],[fit(),joint,after])
    assert gate["decision"] == "accept"
    assert gate["verified_improvements"][0]["metric"] == "deck_depth"



def test_fascia_is_a_visibility_symptom_and_clearance_is_a_relation():
    fascia = cue("deck_fascia", .65, component="deck")
    room = cue("passage_clearance", .03, projection="model", partition="fit", view="passage")
    improving = compare([fit(), fascia, room], [fit(), {**fascia,"loss":.12}, room])
    assert improving["decision"] == "insufficient"
    assert improving["diagnostic_changes"][0]["attribution"] == "visible_fascia_only"
    blocked = compare([fit(), fascia, room], [fit(), {**fascia,"loss":.12}, {**room,"loss":.11}])
    assert blocked["decision"] == "reject"
    assert blocked["regressions"][0]["section"] == "relations"
