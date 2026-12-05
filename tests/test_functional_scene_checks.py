import copy
import json
from pathlib import Path

import pytest

from brickhouse.functional_scene_checks import check_object


@pytest.fixture
def scene():
    return json.loads((Path(__file__).parent / "fixtures/photo_scene_v2_synthetic.json").read_text())


def statuses(scene, ident, role):
    return {c.code: c.status for c in check_object(scene, ident, role)}


def test_stair_touches_terrace_at_correct_elevation_without_mutation(scene):
    before = copy.deepcopy(scene)
    assert statuses(scene, "stair", "staircase") == {
        "STAIR_STEPS": "met",
        "STAIR_RUN": "met",
        "STAIR_LANDING": "met",
        "STAIR_DESTINATION": "met",
        "STAIR_START_CONTACT": "unknown",
        "STAIR_SIDE_PROTECTION": "unknown",
    }
    assert scene == before


def test_stair_gap_and_unknown_coordinates_are_distinct(scene):
    flight = scene["stairs"][0]["flights"][0]
    flight["start_y_m"] -= 1
    assert statuses(scene, "stair", "staircase")["STAIR_DESTINATION"] == "violated"
    flight.pop("start_y_m")
    assert statuses(scene, "stair", "staircase")["STAIR_DESTINATION"] == "unknown"


def test_turn_without_landing_is_impossible(scene):
    stair = scene["stairs"][0]
    stair["flights"][0]["steps"] = 2
    stair["flights"].append({"steps": 3, "direction": "+x", "start_x_m": 1, "start_y_m": -2.6})
    assert statuses(scene, "stair", "staircase")["STAIR_LANDING"] == "violated"


def test_wall_contact_is_not_evidence_of_structural_support(scene):
    checks = statuses(scene, "deck", "terrace")
    assert checks["TERRACE_WALL_CONTACT"] == "met"
    assert checks["TERRACE_BEARING"] == "unknown"
    scene["platforms"][0]["footprint"]["y_max_m"] = -0.5
    scene["platforms"][0]["supports"] = []
    checks = statuses(scene, "deck", "platform")
    assert checks["TERRACE_WALL_CONTACT"] == "violated"
    assert checks["TERRACE_BEARING"] == "violated"


@pytest.mark.parametrize("role", ["window", "cabinet", "ventilation"])
def test_modeled_rectangle_not_proof_of_function(scene, role):
    assert statuses(scene, "door", role) == {
        "FACADE_FEATURE_LOCATION": "met",
        f"{role.upper()}_FUNCTION": "unknown",
    }


def test_door_requires_declared_physical_approach_at_right_height(scene):
    assert statuses(scene, "door", "door")["DOOR_THRESHOLD"] == "unknown"
    deck = scene["platforms"][0]
    deck["access_refs"].append("door")
    assert statuses(scene, "door", "door")["DOOR_THRESHOLD"] == "met"
    deck["top_z_m"] -= 0.25
    assert statuses(scene, "door", "door")["DOOR_THRESHOLD"] == "violated"


def test_missing_duplicate_and_wrong_kind_are_not_passes(scene):
    assert statuses(scene, "missing", "door") == {"OBJECT_UNRESOLVED": "unknown"}
    assert statuses(scene, "deck", "door") == {"MODEL_ROLE_COMPATIBILITY": "violated"}
    scene["platforms"].append(copy.deepcopy(scene["platforms"][0]))
    assert statuses(scene, "deck", "platform") == {"OBJECT_UNRESOLVED": "unknown"}


def test_terrace_access_needs_actual_stair_geometry_not_just_reference(scene):
    assert statuses(scene, "deck", "terrace")["TERRACE_ACCESS"] == "met"
    scene["stairs"][0]["flights"][0]["start_y_m"] -= 1
    assert statuses(scene, "deck", "terrace")["TERRACE_ACCESS"] == "violated"
    scene["stairs"][0]["flights"][0].pop("start_y_m")
    assert statuses(scene, "deck", "terrace")["TERRACE_ACCESS"] == "unknown"


def test_stair_start_needs_local_evidence_and_exclusion_of_alternative(scene):
    stair = scene["stairs"][0]
    contact = {
        "footprint": {"x_min_m": 0, "x_max_m": 2, "y_min_m": -4, "y_max_m": -2},
        "z_m": 0, "provenance": "INFERRED",
    }
    stair["start_contact"] = contact
    assert statuses(scene, "stair", "stair")["STAIR_START_CONTACT"] == "unknown"
    contact["provenance"] = "GIVEN"
    assert statuses(scene, "stair", "stair")["STAIR_START_CONTACT"] == "met"
    contact["z_m"] = -0.5
    assert statuses(scene, "stair", "stair")["STAIR_START_CONTACT"] == "unknown"
    contact["alternatives_ruled_out"] = True
    assert statuses(scene, "stair", "stair")["STAIR_START_CONTACT"] == "violated"
    scene["platforms"].append({"platform_id": "lower", "top_z_m": 0,
                               "footprint": dict(contact["footprint"])})
    assert statuses(scene, "stair", "stair")["STAIR_START_CONTACT"] == "unknown"


def test_side_protection_reports_explicit_open_side_and_unresolved_side(scene):
    flight = scene["stairs"][0]["flights"][0]
    flight.update(side_minus="SOLID", side_plus="OPEN")
    assert statuses(scene, "stair", "stair")["STAIR_SIDE_PROTECTION"] == "violated"
    flight.pop("side_plus")
    assert statuses(scene, "stair", "stair")["STAIR_SIDE_PROTECTION"] == "unknown"
    flight["side_plus"] = "RAILING"
    assert statuses(scene, "stair", "stair")["STAIR_SIDE_PROTECTION"] == "met"


def test_balcony_and_landing_reuse_slab_checks_without_assuming_function(scene):
    balcony = statuses(scene, "deck", "balcony")
    landing = statuses(scene, "deck", "landing")
    assert balcony["TERRACE_SLAB"] == landing["TERRACE_SLAB"] == "met"
    assert balcony["BALCONY_ATTACHMENT_MECHANISM"] == "unknown"
    assert landing["LANDING_ROUTE_CONTINUITY"] == "unknown"
    assert statuses(scene, "stair", "ramp") == {"ROLE_UNSUPPORTED": "unknown"}


def test_reuse_geometry_findings_yields_same_checks(scene):
    from brickhouse.photo_scene_v2_inspection import inspect_photo_scene

    assert check_object(scene, "stair", "staircase") == check_object(
        scene, "stair", "staircase", geometry_findings=inspect_photo_scene(scene).findings
    )
