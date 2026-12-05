"""Controlled observations of the five repository photographs; no model nor metric oracle."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from brickhouse.functional_reasoning import FunctionalEvidence, reason_about_objects

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "frontend/benchmarks/real-house-5"
FIXTURE = Path(__file__).parent / "fixtures/real-house-5-functional-evidence.json"


def test_functional_review_uses_the_canonical_originals_and_image_regions():
    manifest = json.loads((BENCHMARK / "manifest.json").read_text())
    photos = {row["photo_index"]: row for row in manifest["photos"]}
    evidence = FunctionalEvidence.model_validate_json(FIXTURE.read_text())
    assert evidence.source == "curated"
    assert set(photos) == set(range(1, evidence.photo_count + 1))
    for photo in photos.values():
        file = BENCHMARK / photo["path"]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == photo["sha256"]
    assert len(evidence.objects) == 5
    for obj in evidence.objects:
        assert {v.photo_index for v in obj.views} == set(photos)
        for clue in obj.clues:
            assert clue.region is not None or clue.status == "unknown"


def test_real_photos_leave_weakly_supported_functions_open():
    report = reason_about_objects(json.loads(FIXTURE.read_text()))
    by_id = {row["object_id"]: row for row in report["objects"]}
    assert report["photographic_status"] == "not_certified"
    assert report["structural_certification"] is False
    assert {q["subject_observation_ids"][0] for q in report["suggested_questions"]} == set(by_id)
    for object_id in ("front-opening-6", "right-opening-3"):
        row = by_id[object_id]
        assert row["selected_role"] is None
        assert {h["role"] for h in row["hypotheses"]} >= {"door", "window", "ventilation", "cabinet"}
        assert not row["observed_clues"]
        assert all(h["support_score"] == 0 for h in row["hypotheses"])
        assert any(q["resolution_kind"] == "additional_view" for q in row["open_questions"])
    stairs = by_id["stair-exterior-1"]
    assert stairs["selected_role"] == "staircase"
    assert {hyp["status"] for hyp in stairs["hypotheses"] if hyp["role"] == "staircase"} == {"provisional"}
    assert {q["resolution_kind"] for q in stairs["open_questions"]} >= {"additional_view", "user_measurement"}
    assert any(o["clue_key"] == "linked_levels" for o in stairs["non_voting_clues"])
    for platform_id in ("platform-massive-1", "platform-timber-1"):
        platform = by_id[platform_id]
        assert any(c["clue_key"] == "bearing_ground_or_substructure" for c in platform["observed_clues"])
        assert platform["selected_role"] is None
        assert platform["decision_reason"] == "observations_do_not_break_tie"
        assert all(h["status"] != "contradicted" for h in platform["hypotheses"])
        assert any(q["resolution_kind"] == "user_semantic_confirmation" for q in platform["open_questions"])

def test_canonical_audit_uses_existing_stair_system_links_not_name_guesses():
    from brickhouse.functional_reference_audit import audit_reference_functions
    from brickhouse.scene import ArchitecturalScene
    materialized=ROOT/"frontend/benchmarks/real-house-5/materialized-scene-v0.2.json"
    scene=ArchitecturalScene.model_validate_json(materialized.read_text())
    before=scene.model_dump(mode="json")
    evidence=json.loads((ROOT/"tests/fixtures/real-house-5-functional-evidence.json").read_text())
    report=audit_reference_functions(scene,evidence)
    assert scene.model_dump(mode="json")==before
    obj=report["canonical_checks"]["stair-exterior-1"][0]
    assert len(obj["scene_run_ids"])==2 and obj["model_junctions"][0]["changes_horizontal_direction"]
    assert "landing footprint at turn" in obj["unknown"]
    broken=scene.model_copy(update={"stair_system_links":[]})
    assert audit_reference_functions(broken,evidence)["canonical_checks"]["stair-exterior-1"][0]["code"]=="CANONICAL_LINK_MISSING"
