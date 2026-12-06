from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from brickhouse.vision.structural_landmarks import StructuralObservation, discover_structural_landmarks, semantic_correspondences
from brickhouse.vision.openai_provider import PhotoInput
from scripts.benchmark_real_landmarks import BENCH, experiment


def observation(index, suffix=""):
    return StructuralObservation(id=str(index)+suffix,photo_index=index,family="parapet",
                                 function="edge_protection",part="junction",host="stair-x",
                                 plane="run-outer",relations={"joins":"landing-a","above":"flight-a"},
                                 point={"x":.2,"y":.6})


def test_identity_requires_semantics_shared_anchors_and_unambiguous_reciprocity():
    a,b=observation(1),observation(2)
    assert semantic_correspondences([a,b])[0]["independent_verification_required"]
    assert not semantic_correspondences([a,b,observation(2,"duplicate")])
    assert not semantic_correspondences([a,b.model_copy(update={"plane":"other"})])
    assert not semantic_correspondences([a,b.model_copy(update={"function":"bearing"})])
    assert not semantic_correspondences([a,b.model_copy(update={"relations":{"joins":"landing-b","above":"flight-a"}})])
    assert not semantic_correspondences([a,b.model_copy(update={"relations":{"on":"flight-a","above":"flight-a"}})])


def test_discovery_provider_does_not_promote_semantic_hypothesis():
    first,second=observation(1),observation(2)
    def create(**args):
        images=[x for x in args["input"][0]["content"] if x["type"]=="input_image"]
        assert len(images)==5 and "parapets" in args["instructions"]
        return SimpleNamespace(output_text=json.dumps({"observations":[x.model_dump() for x in (first,second)]}))
    photo=PhotoInput(b"fixture","image/jpeg","fake.jpg")
    out=discover_structural_landmarks([photo]*5,client=SimpleNamespace(responses=SimpleNamespace(create=create)),model="mock")
    assert out["source"]=="model_proposed"
    assert out["camera_status"]=="not_calibrated"
    assert out["candidates"][0]["candidate"]["status"]=="likely_same"


def test_real_house_regression_keeps_right_window_and_source_geometry():
    pytest.importorskip("cv2")
    before=json.loads((BENCH/"materialized-scene-v0.2.json").read_text())
    scene,report,_=experiment()
    assert not report["trial_global_accepted"]
    assert report["changed_openings"]==["front-opening-1","front-opening-3"]
    assert report["heldout_rms_facade_width_fraction"]<.65*report["baseline_rms_facade_width_fraction"]
    stable=deepcopy(scene)
    for after,original in zip(stable["openings"],before["openings"],strict=True):
        if after["id"] in report["changed_openings"]:
            assert after["offset_horizontal"] > original["offset_horizontal"]
            after["offset_horizontal"]=original["offset_horizontal"]
            after["evidence"]=original["evidence"]
    assert stable==before
    assert "disconnected" in report["retained_scene_issues"][0][-1]
