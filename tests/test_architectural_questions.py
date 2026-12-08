import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

from brickhouse.vision.architectural_questions import apply_answers, rank_questions

CLI = Path(__file__).resolve().parents[1] / "docs/experiments/functional-cycle/questionnaire/questionnaire.py"


def question(qid="opening", object_id="left", effect="access", options=None):
    if options is None:
        options = [("door", .55, "door"), ("window", .45, "window")]
    return {"id": qid, "object_id": object_id, "label": "Ouverture à gauche",
            "prompt": "Cette ouverture permet-elle de sortir ?",
            "photo_region": {"view": "v2", "bbox": [.1, .2, .5, .82]},
            "hypotheses": [
                {"id": k, "probability": p, "label": k.capitalize(),
                 "diagram": k, "effect": effect, "changes": {object_id: {"kind": v}}}
                for k, p, v in options]}


def state():
    return {"objects": {"left": {"kind": "window"}, "right": {"kind": "window"},
                        "hinge": {"kind": "angle"}, "part": {"kind": "surface"}},
            "depends_on": {"hinge": ["left"], "part": ["hinge"]}}


def test_rank_true_alternatives_and_budget():
    q1 = question()
    q2 = question("color", "right", effect="appearance")
    q3 = question("indistinct", "right", options=[("a", .5, "window"), ("b", .5, "window")])
    q4 = question("almost_sure", "right", options=[("a", .99, "window"), ("b", .01, "door")])
    q5 = question("n5", "right")
    r = rank_questions([q2, q3, q4, q5, q1], state(), max_questions=1)
    assert [q["id"] for q in r["questions"]] == ["n5"]
    assert {q["id"]: q["reason"] for q in r["deferred"]} == {
        "color": "low_impact_or_low_uncertainty",
        "indistinct": "low_impact_or_low_uncertainty",
        "almost_sure": "low_impact_or_low_uncertainty", "opening": "question_budget"}


def test_apply_preserves_separate_baseline_and_scopes_real_changes():
    original = state()
    out = apply_answers([question()], original, {"opening": "door"})
    assert out["state"]["objects"]["left"]["kind"] == "door"
    assert out["state"]["objects"]["right"]["kind"] == "window"
    assert out["state"]["owner_evidence"]["left"] == {"kind": ["opening"]}
    assert out["directly_changed"] == ["left"]
    assert out["affected"] == ["hinge", "left", "part"]
    assert original == state()
    replay = apply_answers([question()], out["state"], {"opening": "door"})
    assert replay["affected"] == []
    with pytest.raises(ValueError, match="frozen"):
        apply_answers([question()], out["state"], {"opening": "window"})


def test_matching_answer_and_defer_are_not_geometry_changes():
    a = apply_answers([question()], state(), {"opening": "window"})
    assert a["affected"] == [] and a["state"]["owner_evidence"]["left"] == {"kind": ["opening"]}
    b = apply_answers([question()], state(), {"opening": "unknown"})
    assert b["affected"] == [] and not b["state"]["owner_evidence"]
    assert b["state"]["answers"]["opening"] is None
    assert not rank_questions([question()], b["state"])["questions"]


def test_disagreement_is_atomic_and_selections_must_be_real():
    original = state()
    with pytest.raises(ValueError, match="conflicting"):
        apply_answers([question(), question("second")], original, {"opening": "door", "second": "window"})
    first = apply_answers([question()], original, {"opening": "door"})["state"]
    with pytest.raises(ValueError, match="conflicting"):
        apply_answers([question("second")], first, {"second": "window"})
    with pytest.raises(ValueError, match="invalid option"):
        apply_answers([question()], original, {"opening": "not-listed"})
    with pytest.raises(ValueError, match="unknown question"):
        apply_answers([question()], original, {"arbitrary": "door"})
    assert "answers" not in original


def test_validate_target_bbox_and_weight():
    q = question()
    q["photo_region"]["bbox"] = [-1, 0, 1, 1]
    with pytest.raises(ValueError, match="photo region"):
        rank_questions([q], state())
    q = question(object_id="missing")
    with pytest.raises(ValueError, match="target"):
        rank_questions([q], state())
    q = question(options=[("a", 0, "window"), ("b", 0, "door")])
    with pytest.raises(ValueError, match="positive"):
        rank_questions([q], state())


def test_cli_plan_html_and_apply(tmp_path):
    q = question()
    q["label"] = "<script>alert(1)</script>"
    for name, value in [("hypotheses", [q]), ("state", state()), ("answer", {"opening": "door"})]:
        (tmp_path / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    page = tmp_path / "question.html"
    common = ["--hypotheses", str(tmp_path / "hypotheses.json"), "--state", str(tmp_path / "state.json")]
    plan = tmp_path / "plan.json"
    subprocess.run([sys.executable, str(CLI), "plan", *common, "--output", str(plan), "--html", str(page)], check=True)
    s = page.read_text(encoding="utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in s
    assert "<svg" in s and "default-src 'none'" in s
    assert json.loads(plan.read_text())["questions"][0]["id"] == "opening"
    outcome = tmp_path / "rebuild.json"
    subprocess.run([sys.executable, str(CLI), "apply", *common, "--answers", str(tmp_path / "answer.json"),
                    "--output", str(outcome)], check=True)
    assert json.loads(outcome.read_text())["affected"] == ["hinge", "left", "part"]


def test_crop_exports_only_an_inlined_image(tmp_path):
    image = pytest.importorskip("PIL.Image")
    image.new("RGB", (100, 100), "green").save(tmp_path / "image.png")
    spec = importlib.util.spec_from_file_location("local_questionnaire", CLI)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    rendered = script.render(rank_questions([question()], state()), {"v2": tmp_path / "image.png"})
    assert 'src="data:image/jpeg;base64,' in rendered
    assert "image.png" not in rendered and str(tmp_path) not in rendered


def test_cli_cannot_overwrite_the_autonomous_baseline(tmp_path):
    paths = [tmp_path / f"{n}.json" for n in ("hypotheses", "original", "answers")]
    for path, obj in zip(paths, ([question()], state(), {"opening": "door"}), strict=True):
        path.write_text(json.dumps(obj))
    result = subprocess.run(
        [sys.executable, str(CLI), "apply", "--hypotheses", paths[0], "--state", paths[1],
         "--answers", paths[2], "--output", paths[1]], capture_output=True, text=True
    )
    assert result.returncode == 2 and "must not overwrite" in result.stderr
    assert json.loads(paths[1].read_text()) == state()


def test_question_text_can_be_generated_from_a_known_kind():
    q = question()
    q.pop("prompt")
    q["question_kind"] = "occupancy"
    assert rank_questions([q], state())["questions"][0]["prompt"] == "Cet espace est-il libre ou fermé par un mur ?"
    q["question_kind"] = "not-a-kind"
    with pytest.raises(ValueError, match="unknown question kind"):
        rank_questions([q], state())
