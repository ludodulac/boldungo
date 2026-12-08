"""Property-agnostic question generation and replay through the local entry point."""
from copy import deepcopy
import json
import subprocess
import sys

import pytest

from brickhouse.vision.architectural_questions import apply_answers
from brickhouse.vision.evidence_questions import infer_architecture


def state(family="opening", **properties):
    return {"objects": {"wing-17": {"family": family, **properties},
                        "west-wall": {"family": "wall"},
                        "fixture-6": {"family": "hardware"}},
            "depends_on": {"fixture-6": ["wing-17"]}}


def obs(feature, value, view="facade-2", **info):
    return {"object_id": "wing-17", "feature": feature, "value": value,
            "view": view, "bbox": [.1, .2, .4, .7], **info}


def find(report, prop):
    return next(x for x in report["questions"] + report["deferred"] if x["property"] == prop)


def test_no_questions_preprogrammed_by_building_type_or_id():
    s = state("terrace", edge="square")
    r = infer_architecture(s, [])
    assert not r["questions"] and not r["ambiguities"]
    assert {q["status"] for q in r["works"][0]["properties"].values()} == {"unobserved"}
    r = infer_architecture(s, [obs("extra_corner", .55)])
    assert [q["property"] for q in r["questions"]] == ["edge"]


def test_replay_integrates_only_owner_scope_and_keeps_visual_weights_uncalibrated():
    s = state(role="window", host_wall="west-wall")
    before = deepcopy(s)
    r = infer_architecture(s, [obs("base_at_walk_level", .65, measure={"threshold_distance_px": 4.2})],
        [{"object_id": "wing-17", "code": "opening_role_mismatch", "view": "detail"}])
    q = find(r, "role")
    assert q["photo_region"] == {"view": "facade-2", "bbox": [.1, .2, .4, .7]}
    assert q["weight_kind"] == "uncalibrated_architectural_score"
    assert q["evidence"][0]["measure"]["threshold_distance_px"] == 4.2
    assert q["conflicts"][0]["code"] == "opening_role_mismatch"
    assert abs(sum(x["prior_weight"] for x in q["hypotheses"]) - 1) < 1e-8
    edited = apply_answers(r["ambiguities"], s, {q["id"]: "french_door"})
    assert s == before
    assert edited["directly_changed"] == ["wing-17"]
    assert edited["affected"] == ["fixture-6", "wing-17"]
    assert edited["state"]["objects"]["wing-17"]["role"] == "french_door"
    assert r["works"][0]["scene_relations"] == {"host_wall":"west-wall"}


def test_occlusion_and_missing_are_not_solid():
    s = state("volume")
    r = infer_architecture(s, [])
    assert r["works"][0]["properties"]["occupancy"]["current"] == "unknown"
    rows = [obs("foreground_occludes", 1, view) for view in ("photo-1", "photo-4")]
    r = infer_architecture(s, rows, [{"object_id":"wing-17","code":"unsupported_mass","verdict":"unresolved"}])
    occupancy = r["works"][0]["properties"]["occupancy"]
    assert occupancy["best_candidate"] == "occluded" and occupancy["underlying_volume_unknown"]
    assert not occupancy["may_build_solid"]
    q = find(r, "occupancy")
    assert max(q["hypotheses"],key=lambda x:x["prior_weight"])["id"] == "occluded"
    replay = apply_answers(r["ambiguities"], s, {q["id"]:"unknown"})
    assert replay["directly_changed"] == [] and replay["affected"] == []


def test_independent_sources_and_only_agreeing_sources_support_promotion():
    s = state("terrace", support="near_corner")
    base = obs("post_at_corner", 1, "facade", source_group="rgb-1")
    repeated = obs("post_at_corner", 1, "depth", source_group="rgb-1")
    first = infer_architecture(s,[base])
    second = infer_architecture(s,[base,repeated])
    assert find(first,"support")["hypotheses"] == find(second,"support")["hypotheses"]
    assert second["works"][0]["properties"]["support"]["best_candidate"] is None
    extra = obs("post_at_corner", 1, view="side", source_group="rgb-2")
    dispute = obs("post_at_corner", 0, view="rear", source_group="rgb-3", quality=.5)
    r = infer_architecture(s, [base,repeated,extra,dispute])
    rec = r["works"][0]["properties"]["support"]
    assert rec["supporting_source_groups"] == ["rgb-1", "rgb-2"]
    assert rec["best_candidate"] == "near_corner"
    assert not r["questions"]


def test_owner_confirmation_is_not_overridden():
    s = state("stair", reaches_ground=True)
    s["owner_evidence"] = {"wing-17":{"reaches_ground":["previous.question"]}}
    rows = [obs("masonry_to_grade", 0, v) for v in ("view1","view2")]
    r = infer_architecture(s, rows, [{"object_id":"wing-17","code":"blocked_void"}])
    assert not r["ambiguities"]
    assert r["works"][0]["properties"]["reaches_ground"]["status"] == "confirmed_by_owner"


def test_invalid_provenance_and_nonfinite_and_zero_quality():
    s = state()
    r = infer_architecture(s,[obs("raised_sill",1,quality=0)])
    assert not r["questions"]
    for row in (obs("raised_sill",.8, source_group="../invalid"),
                obs("raised_sill",float("nan")), obs("raised_sill",.8, quality=True),
                {**obs("raised_sill",.8),"bbox":[.1,.2,1.1,.8]}):
        with pytest.raises(ValueError):
            infer_architecture(s,[row])
    with pytest.raises(ValueError):
        infer_architecture(s, [], [{"object_id":"wing-17","code":"x","verdict":"unverified"}])


def test_cli_scoped_conflict_then_answer(tmp_path):
    payload = {"state":state("stair", layout="L", reaches_ground=False), "observations":[],
               "conflicts":[{"object_id":"wing-17","code":"joint_gap","property":"layout","verdict":"contradicts"}]}
    manifest = tmp_path / "input.json"; manifest.write_text(json.dumps(payload))
    answer = tmp_path / "answer.json"; answer.write_text('{"wing-17.layout":"U"}')
    report = json.loads(subprocess.check_output([sys.executable,"-m","brickhouse.vision.evidence_questions",
                                                   str(manifest),"--answers",str(answer)],text=True))
    assert len(report["questions"]) == 1
    assert report["replay"]["state"]["objects"]["wing-17"]["layout"] == "U"
    assert report["replay"]["state"]["objects"]["wing-17"]["reaches_ground"] is False


def test_equivalent_height_cues_have_one_vote():
    s = state(role="window")
    height = obs("base_at_walk_level", .64)
    no_sill = obs("raised_sill", .36)
    single = find(infer_architecture(s, [height]), "role")
    aliases = find(infer_architecture(s, [height, no_sill]), "role")
    assert [h["prior_weight"] for h in aliases["hypotheses"]] == pytest.approx(
        [h["prior_weight"] for h in single["hypotheses"]])


def test_lack_of_free_space_is_not_positive_evidence_for_volume():
    s = state("volume")
    rows = [obs("free_space", 0, v) for v in ("view1", "view2")]
    volume = infer_architecture(s, rows)["works"][0]["properties"]["occupancy"]
    assert not volume["may_build_solid"]


def test_same_frame_door_threshold_conflict_and_window_not_forced_to_floor():
    s = state(role="french_door", floor_or_deck="west-wall", anchor_frame="scene-a",
              anchors={"threshold": [.42, .88, .6]}, contact_tolerance=.03)
    s["objects"]["west-wall"].update({"anchor_frame":"scene-b", "anchors":{"surface":[0,0,.4]}})
    assert not infer_architecture(s, [])["contact_checks"]
    s["objects"]["west-wall"]["anchor_frame"] = "scene-a"
    r = infer_architecture(s, [])
    assert len(r["contact_checks"]) == 1
    assert find(r,"role")["conflicts"][0]["measure"]["gap_model_units"] == pytest.approx(.2)
    s["objects"]["wing-17"]["role"] = "window"
    assert not infer_architecture(s, [])["contact_checks"]


def test_stair_checks_distinct_landing_entry_exit_not_a_false_gap():
    s = state("stair", layout="L", anchor_frame="mesh-10", contact_tolerance=.015,
              anchors={"lower_flight_finish":[0,0,1.5], "landing_entry":[0,0,1.5],
                       "upper_flight_start":[0,.7,1.5], "landing_exit":[0,.7,1.5]})
    r = infer_architecture(s, [])
    assert len(r["contact_checks"]) == 2 and not r["questions"]
    assert {q["verdict"] for q in r["contact_checks"]} == {"supports"}
    s["objects"]["wing-17"]["anchors"]["landing_exit"][1] = .8
    q = find(infer_architecture(s, []),"layout")
    assert q["conflicts"][0]["measure"]["to_anchor"] == "landing_exit"
