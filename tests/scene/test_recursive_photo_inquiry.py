import json

import pytest

from brickhouse.scene.photo_investigation import Interval
from brickhouse.scene.recursive_photo_inquiry import ScaleEvidence, fuse_scale, investigate, lookup_references


def test_discovery_asks_attachments_then_ground_relations_without_assuming_grade():
    answers = {
        ("utility_pole", "support_type"): True,
        ("utility_pole", "foot_visible"): True,
        ("utility_pole", "top_visible"): False,
        ("terrain", "pole_ground_contact"): True,
    }
    asked = []

    def probe(family, key):
        asked.append((family, key))
        return answers.get((family, key))

    result = investigate({"utility_pole": {"vertical_candidate": True}}, probe=probe)
    assert ("terrain", "street_wall_tie") in asked
    assert ("utility_pole", "metric_depth_relation") in asked
    assert len(asked) == len(set(asked))
    assert "utility_pole.metric_depth_relation" in result["open_questions"]
    assert result["hypotheses"]["terrain"][0]["status"] == "open"
    assert result["scale_gates"]["utility_pole"] == {
        "eligible_for_scale": False,
        "missing": ["height_above_grade_or_certified_mark", "metric_depth_relation"],
        "geometric_only": False,
    }
    assert result["references"]["utility_pole"][0]["id"] == "enedis-supports"
    assert json.dumps(result, allow_nan=False)


def test_paint_boundary_does_not_decide_grade_or_create_a_metric_reference():
    result = investigate({"paint_band": {"color_edge": True, "shared_corner": True,
                                       "persistent_material_boundary": True}})
    assert [option["status"] for option in result["hypotheses"]["paint_band"]] == ["open", "open", "contradicted"]
    assert result["scale_gates"]["paint_band"]["geometric_only"]
    assert "terrain.street_wall_tie" in result["open_questions"]
    assert not result["scale_gates"]["terrain"]["eligible_for_scale"]


def test_no_catalogue_derivation_from_image_or_outside_identifiers():
    assert lookup_references("opening")
    assert lookup_references("https://example.net/private-photo.jpg") == ()
    with pytest.raises(ValueError):
        investigate({"opening": {"host_identity": 0.9}})


def test_bounded_inquiry_reports_deferred_questions_and_preserves_known_observations():
    result = investigate({"gutter": {"eave_line": True}}, max_rounds=1)
    assert len(result["events"]) == 1
    assert result["deferred"] == [
        {"key": "gutter.roof_upright_candidate", "reason": "round_limit"},
        {"key": "gutter.downpipe_junction", "reason": "round_limit"},
        {"key": "gutter.section_visible", "reason": "round_limit"},
    ]
    assert not result["scale_gates"]["gutter"]["eligible_for_scale"]
    result = investigate({"gutter": {"eave_line": True}}, max_questions=1)
    assert all(record["reason"] == "question_limit" for record in result["deferred"])


def test_broad_knowledge_does_not_authorize_an_exact_curb_or_stair_dimension():
    result = investigate({
        "curb": {"curb_profile": True, "both_ends_visible": True, "same_metric_plane": True},
        "stair": {"tread_identity": True, "continuous_run": True, "metric_depth_relation": True},
    })
    assert result["scale_gates"]["curb"]["missing"] == ["installed_dimension_compatible"]
    assert result["scale_gates"]["stair"]["missing"] == ["dimension_prior_applicable"]


def estimate(family, object_id, interval, *, source=None, chain=None, eligible=True, **kwargs):
    return ScaleEvidence(family, object_id, source or family, chain or object_id, Interval(*interval), eligible, **kwargs)


def test_independent_references_can_corroborate_without_false_narrowing():
    windows = estimate("opening", "w1", (6, 7, 9))
    repeated = estimate("opening", "w2", (6.2, 8, 8.5), source="different_catalogue")
    risers = estimate("stair", "s1", (7, 8.5, 10))
    unsupported = estimate("curb", "c1", (30, 50, 80), eligible=False)
    another_target = estimate("gutter", "g1", (.1, .2, .3), quantity="gutter_width")
    result = fuse_scale([windows, repeated, risers, unsupported, another_target])
    assert result["status"] == "corroborated_provisionally"
    assert result["eligible_group_count"] == 2
    assert result["agreement_core"] == [7, 9]
    assert result["estimate"] == {"low": 6, "center": 8, "high": 10}
    assert [item["reason"] for item in result["rejected"]] == ["unmet_evidence_gate", "different_target"]


def test_correlated_metric_transfer_and_transitive_assumptions_are_one_vote():
    primary = estimate("opening", "w1", (6, 7, 8), chain="same_rectification")
    curb = estimate("curb", "c1", (6, 7, 8), chain="same_rectification", shared_assumptions=("same plane",))
    pole = estimate("utility_pole", "p1", (6, 7, 8), shared_assumptions=("same plane",))
    result = fuse_scale([primary, curb, pole])
    assert result["status"] == "single_dependency_group"
    assert result["eligible_group_count"] == 1


def test_gapped_alternatives_do_not_create_spurious_agreement():
    narrow = estimate("opening", "w1", (6, 6.5, 7))
    wide = estimate("opening", "w1", (9, 9.5, 10))
    mid = estimate("stair", "s1", (7.5, 8, 8.5))
    assert fuse_scale([narrow, wide])["estimate"] is None
    result = fuse_scale([narrow, wide, mid])
    assert result["status"] == "conflicting_references"
    assert result["estimate"] is None
    broad = estimate("stair", "s1", (6, 8, 10))
    result = fuse_scale([narrow, wide, broad])
    assert result["status"] == "multiple_agreement_regions"
    assert result["agreement_regions"] == [[6, 7], [9, 10]]


def test_enedis_nominal_length_generates_scenarios_without_guessing_an_exposed_length():
    from brickhouse.scene.recursive_photo_inquiry import pole_exposure_hypotheses

    candidates = pole_exposure_hypotheses(10)
    assert len(candidates) == 5
    assert {item["typical_above_ground_m"] for item in candidates} == {8.5, 8.3, 8.2, 8.0}
    assert all(item["conditional_above_ground_m"] is None for item in candidates)
    known_candidate = pole_exposure_hypotheses(10, identified_profile="heavy_concrete_alignment", extra_embedment_m=.25)
    assert known_candidate[0]["conditional_above_ground_m"] == 7.95
    assert known_candidate[0]["status"] == "documentary_hypothesis"


def test_terrace_rail_does_not_clear_deck_width_depth_height_or_scale():
    result = investigate({"terrace": {"platform_candidate": True,
                                       "rail_only_candidate": True,
                                       "surface_outline": False}})
    assert any(e["key"] == "terrace.fascia_only" for e in result["events"])
    paths = {r["id"]: r for r in result["dimensional_paths"]}
    assert set(paths) == {"deck_plan_depth", "deck_plan_width", "deck_datum_height",
                         "deck_independent_depth"}
    assert all(r["status"] == "contradicted" and r["estimate"] is None
               for r in paths.values())
    result = investigate({"terrace": {"platform_candidate": True,
                                       "surface_outline": True,
                                       "depth_edges": True, "depth_transfer": True}})
    paths = {r["id"]: r for r in result["dimensional_paths"]}
    assert paths["deck_plan_depth"]["status"] == "prerequisites_met_relative"
    assert paths["deck_plan_width"]["status"] == "unresolved"
    assert paths["deck_independent_depth"]["unknown"] == ["terrace.confirmed_ruler"]


def test_rejected_chimney_and_masonry_catalogue_probes_trigger_shape_alternatives():
    def search(family, key):
        return {("chimney", "shape_signature"): True,
                ("chimney", "exact_model"): False,
                ("masonry", "module_repetition"): True,
                ("masonry", "exact_module"): False}.get((family, key))

    result = investigate({"chimney": {"roof_protrusion": True},
                          "masonry": {"solid_volume_candidate": True}}, probe=search)
    events = {e["key"]: e for e in result["events"]}
    assert events["chimney.silhouette_only"]["trigger"] == "chimney.exact_model"
    assert "masonry.plaster_or_stone_alternative" in events
    assert {r["status"] for r in result["dimensional_paths"] if r["family"] in {"chimney", "masonry"}} == {"contradicted"}
    assert lookup_references("masonry")[0].id == "fabemi-concrete-blocks"


def test_documented_transfer_requires_correct_reference_and_scale_prerequisites():
    from brickhouse.scene.recursive_photo_inquiry import transfer_documented_dimension

    family = {"corner_return": True, "module_repetition": True, "exact_module": True,
              "visible_pitch_compatible": True, "metric_transfer": True}
    args = {"source_id": "fabemi-concrete-blocks", "object_id": "wall-module-1",
            "metric_chain": "rectified-wall", "shared_assumptions": ("camera-calibration-a",)}
    length, ratio = Interval(.19, .20, .21), Interval(35, 40, 45)
    metric = lambda observations, kwargs: transfer_documented_dimension(
        investigate({"masonry": observations}), "masonry_module_transfer", length, ratio, **kwargs)
    vote = metric(family, args)
    assert vote.requirements_met and vote.estimate.center == 8
    assert vote.estimate.low == pytest.approx(6.65)
    assert vote.estimate.high == pytest.approx(9.45)
    missing = metric({**family, "exact_module": None}, args)
    assert not missing.requirements_met
    assert fuse_scale([missing])["status"] == "no_eligible"
    with pytest.raises(ValueError, match="source"):
        metric(family, {**args, "source_id": "wibaie-openings"})


def test_opening_host_and_terrain_ordering_stay_unknown_when_only_candidates_are_seen():
    result = investigate({"opening": {"missing_render_candidate": True},
                          "terrain": {"ground_contact_candidate": True},
                          "stair": {"route_candidate": True}})
    assert "opening.frame_depth" in result["open_questions"]
    assert "opening.occlusion_alternative" in result["open_questions"]
    assert "terrain.relative_order_only" in result["open_questions"]
    assert "stair.turn_landing" in result["open_questions"]
    assert not result["scale_gates"]["opening"]["eligible_for_scale"]
