from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from brickhouse.functional_reasoning import FunctionalEvidence, FunctionalSceneReview, reason_about_objects
from brickhouse.photo_scene_v2_loop import run_inspection_loop
from brickhouse.vision.functional_photo_review import investigate_functions
from brickhouse.vision.openai_provider import PhotoInput


ROOT=Path(__file__).resolve().parents[1]


def dossier(stage="opening", key=None, *, ident="feature", source="synthetic", inferred=False,
            identical_clue_in_more_photos=False):
    visible={1,2,3} if identical_clue_in_more_photos else {1}
    cues=[{"id":f"{ident}:{i}","photo_index":i,"status":"inferred" if inferred else "observed",
           "visibility":"visible","statement":"Synthetic evidence scoped to this image.","clue_key":key}
          for i in sorted(visible)] if key else []
    return {"photo_count":5,"source":source,"objects":[{"object_id":ident,"family":stage,
            "views":[{"photo_index":i,"subject_hint":ident,
                      "visibility":"visible" if i in visible else "occluded" if i==4 else "non_visible",
                      "statement":"Synthetic view coverage."} for i in range(1,6)],"clues":cues}]}


@pytest.mark.parametrize("family,key,wanted", [
    ("opening","daylight_glazing","window"),
    ("opening","enclosed_storage_recess","cabinet"),
    ("opening","connected_duct","ventilation"),
    ("opening","walkthrough_threshold","door"),
    ("staircase","repeated_access_treads","staircase"),
    ("staircase","continuous_walkable_slope","ramp"),
    ("staircase","intermediate_horizontal_transfer","intermediate_landing"),
    ("raised_platform","projecting_from_upper_level","balcony"),
    ("raised_platform","access_only_transfer","landing"),
])
def test_same_shape_can_have_different_functions_when_evidence_changes(family,key,wanted):
    report=reason_about_objects(dossier(family,key))
    row=report["objects"][0]
    assert row["selected_role"]==wanted
    assert row["hypotheses"][0]["status"]=="provisional"
    assert row["hypotheses"][0]["required_relations"]
    assert row["hypotheses"][0]["metric_requirements"]
    assert len(row["hypotheses"])>=3
    assert report["photographic_status"]=="not_certified"


def test_identical_repeated_clues_are_not_more_points_and_inference_does_not_vote():
    one=reason_about_objects(dossier(key="connected_duct"))["objects"][0]
    repeated=reason_about_objects(dossier(key="connected_duct",identical_clue_in_more_photos=True))["objects"][0]
    inferred=reason_about_objects(dossier(key="connected_duct",inferred=True))["objects"][0]
    assert one["hypotheses"]==repeated["hypotheses"]
    assert repeated["observed_clues"][0]["photo_indexes"]==[1,2,3]
    assert inferred["selected_role"] is None
    assert len(inferred["non_voting_clues"])==1
    assert len(inferred["open_questions"][0]["hypotheses"])>=2


def test_platform_support_does_not_discriminate_uses():
    result=reason_about_objects(dossier("raised_platform","bearing_ground_or_substructure"))["objects"][0]
    assert result["selected_role"] is None
    assert result["decision_reason"]=="observations_do_not_break_tie"
    assert len({h["support_score"] for h in result["hypotheses"]})==1
    with_use=dossier("raised_platform","walkable_outdoor_area")
    clues=with_use["objects"][0]["clues"]
    clues.append({**clues[0],"id":"grade","clue_key":"built_on_grade"})
    assert reason_about_objects(with_use)["objects"][0]["selected_role"]=="terrace"


def test_evidence_without_role_or_with_tie_does_not_generate_geometry():
    result=reason_about_objects(dossier())["objects"][0]
    assert result["selected_role"] is None
    assert result["decision_reason"]=="no_discriminating_evidence"
    assert len(result["visibility"])==5
    assert len(result["open_questions"])<=5


def test_real_contradiction_deprioritizes_otherwise_supported_role():
    data=dossier(key="daylight_glazing")
    data["objects"][0]["clues"].append(
        {**data["objects"][0]["clues"][0],"id":"new", "clue_key":"walkthrough_threshold"})
    row=reason_about_objects(data)["objects"][0]
    assert row["selected_role"]=="door"
    window=next(h for h in row["hypotheses"] if h["role"]=="window")
    assert window["status"]=="contradicted" and window["supporting_clues"]==["daylight_glazing"]


def test_hidden_observation_and_incomplete_photo_coverage_are_invalid():
    data=dossier(key="connected_duct")
    data["objects"][0]["clues"][0]["photo_index"]=4
    with pytest.raises(ValueError,match="hidden/absent"):
        FunctionalEvidence.model_validate(data)
    data["objects"][0]["views"].pop()
    with pytest.raises(ValueError,match="per photograph"):
        FunctionalEvidence.model_validate(data)


def test_loop_only_corrects_inferred_stair_rise_when_role_matches():
    scene=json.loads((ROOT/"tests/fixtures/photo_scene_v2_synthetic.json").read_text())
    scene["stairs"][0]["total_rise_m"]=1.37
    before=deepcopy(scene)
    manifest={"derived_fields":{"stair":["total_rise_m"]}}
    ok=FunctionalSceneReview(dossier("staircase","repeated_access_treads",ident="stair"))
    run=run_inspection_loop(scene, manifest, functional_review=ok)
    assert run["report"]["iterations"][0]["accepted"]
    assert run["scene"]["stairs"][0]["total_rise_m"]==1
    assert run["report"]["functional_checks"]["stair"]
    assert scene==before
    for wrong in (
        dossier("staircase","continuous_walkable_slope",ident="stair"),
        dossier("staircase","repeated_access_treads",ident="stair",source="model_proposed"),
        dossier("staircase",ident="stair"),
    ):
        result=run_inspection_loop(scene,manifest,functional_review=FunctionalSceneReview(wrong))
        assert not result["report"]["iterations"][0]["accepted"]
        assert result["report"]["iterations"][0]["reason"]=="functional_role_not_supported"
        assert result["scene"]==before


def test_optional_photo_investigation_passes_five_photos_to_mock_and_does_not_promote_source():
    result=dossier(key="connected_duct",source="curated")
    captured={}
    def create(**kw):
        captured.update(kw)
        return SimpleNamespace(output_text=json.dumps(result))
    client=SimpleNamespace(responses=SimpleNamespace(create=create))
    photos=[PhotoInput(bytes([i]),"image/jpeg",f"hidden-name-{i}.jpg") for i in range(5)]
    evidence=investigate_functions(photos,client=client,model="mock")
    assert evidence.source=="model_proposed"
    payload=captured["input"][0]["content"]
    assert len([x for x in payload if x["type"]=="input_image"])==5
    assert [x["text"] for x in payload if x["type"]=="input_text"][1:]==[f"Photo {i}" for i in range(1,6)]
    assert "connected_duct" in payload[0]["text"] and "hidden-name" not in repr(captured)


def test_existing_provider_prompt_includes_shared_functional_contract():
    from brickhouse.vision.openai_provider import photo_analysis_system_prompt
    prompt=photo_analysis_system_prompt()
    assert "competing functional hypotheses" in prompt
    assert "connected_duct" in prompt and "intermediate_landing" in prompt
    assert "Do not give a surface a load path" in prompt
    assert "existing response fields" in prompt


def test_followup_discovers_clue_on_another_view_without_promoting_provider():
    from types import SimpleNamespace
    from brickhouse.vision.functional_photo_review import pursue_functions

    first = dossier("staircase", ident="access")
    first["objects"][0]["views"][2]["visibility"] = "visible"
    first["objects"][0]["clues"] = [{
        "id": "proposed", "photo_index": 1, "status": "inferred", "visibility": "visible",
        "statement": "A slope might be visible.", "clue_key": "continuous_walkable_slope",
    }]
    reply = {"object_id":"access","clues":[{
        "id":"duplicate-provider-id", "photo_index":3, "status":"observed", "visibility":"visible",
        "statement":"Three horizontal treads separated by vertical faces.",
        "clue_key":"repeated_access_treads","region":{"x0":.1,"y0":.2,"x1":.4,"y1":.7},
    }]}
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(output_text=json.dumps(first if len(calls)==1 else reply))

    photos = [PhotoInput(content=b"std-test", media_type="image/jpeg",filename="test.jpg")]*5
    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    evidence, log = pursue_functions(photos, client=client, model="mock")
    assert len(calls)==2
    assert evidence.source=="model_proposed"
    assert log["first_pass"]["objects"][0]["selected_role"] is None
    assert log["rounds"][0]["photo_order"]==[1,3]
    assert log["rounds"][0]["new_observations"]==1
    assert log["final"]["objects"][0]["selected_role"]=="staircase"
    assert log["final"]["objects"][0]["observed_clues"][0]["photo_indexes"]==[3]
    assert evidence.objects[0].clues[0].id=="proposed"
    assert not FunctionalSceneReview(evidence).permits_patch(
        SimpleNamespace(rule="stair_rise_from_endpoints_and_step_count",object_id="access"), {})
    calls.clear()
    reply["clues"][0]["photo_index"]=5
    evidence, log = pursue_functions(photos,client=client,model="mock",max_rounds=1)
    assert log["rounds"][0]["status"]=="rejected_response"
    assert log["final"]["objects"][0]["selected_role"] is None
    assert len(calls)==2


def test_followup_abstains_without_localized_new_clue():
    from types import SimpleNamespace
    from brickhouse.vision.functional_photo_review import pursue_functions
    first = dossier("opening",ident="opening")
    reply = {"object_id":"opening", "clues":[{
        "id":"no-box","photo_index":1,"status":"observed","visibility":"visible",
        "statement":"Unlocalized proposal","clue_key":"daylight_glazing",
    }]}
    responses = iter([first,reply])
    api = SimpleNamespace(create=lambda **_: SimpleNamespace(output_text=json.dumps(next(responses))))
    p = PhotoInput(content=b"test",media_type="image/jpeg",filename="test.jpg")
    e, log = pursue_functions([p]*5,client=SimpleNamespace(responses=api),model="mock",max_rounds=1)
    assert log["rounds"][0]["status"]=="no_new_usable_evidence"
    assert not e.objects[0].clues


def test_followup_tries_a_different_question_after_an_inconclusive_round():
    from brickhouse.vision.functional_photo_review import pursue_functions
    first = dossier("staircase", ident="access")
    response = iter([first, {"object_id":"access","clues":[]}, {"object_id":"access","clues":[]}])
    api = SimpleNamespace(create=lambda **_: SimpleNamespace(output_text=json.dumps(next(response))))
    photos = [PhotoInput(content=b"test",media_type="image/jpeg",filename="test.jpg")]*5
    _, log = pursue_functions(photos,client=SimpleNamespace(responses=api),model="mock",max_rounds=2)
    assert len({r["question_id"] for r in log["rounds"]})==2
    assert {r["status"] for r in log["rounds"]}=={"no_new_usable_evidence"}
