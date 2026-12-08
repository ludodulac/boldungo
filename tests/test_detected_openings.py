from brickhouse.vision.detected_openings import opening_observations
from brickhouse.vision.evidence_questions import infer_architecture


def test_overlapped_sill_triggers_question_not_certainty():
    candidates = [
        {"role":"window","box_xyxy":[20,20,50,80],"score":.66},
        {"role":"guardrail","box_xyxy":[10,74,95,85],"score":.7},
        {"role":"window","box_xyxy":[55,3,68,28],"score":.65},
    ]
    state, cues = opening_observations({"views":[{"view":1,"width":100,"height":100,"candidates":candidates}]})
    assert len(state["objects"]) == 2 and len(cues) == 1
    assert cues[0]["value"] == .5
    assert .55 < cues[0]["measure"]["guard_overlap_at_lower_edge"] < .56
    review = infer_architecture(state,cues)
    assert len(review["ambiguities"]) == 1
    assert review["ambiguities"][0]["id"].startswith("P1.opening")
