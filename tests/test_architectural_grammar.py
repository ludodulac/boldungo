import pytest

from brickhouse.vision.architectural_grammar import (
    AXES, CATALOGUE, Observation, Part, ScaleCue, compare_reviews, compatible_scale, inspect_assembly,
)


def part(key, role, lo, hi, evidence="inferred"):
    return Part(key, role, lo, hi, evidence)


def bay():
    return {
        "left": part("left", "wall", (0, -.2, 0), (3, 0, 2)),
        "right": part("right", "wall", (0, 1, 0), (3, 1.2, 2)),
        "base": part("base", "ground", (0, -1, -.2), (3, 2, 0)),
        "cover": part("cover", "deck", (0, -.2, 2), (3, 1.2, 2.2)),
    }


def test_catalogue_kinds_alternatives_and_priors():
    assert {v.family for v in CATALOGUE.values()} == {
        "stairs", "terrace", "support", "edge_protection", "opening", "roof", "covered_space", "terrain",
    }
    for v in CATALOGUE.values():
        assert set(v.alternatives) <= set(CATALOGUE)
        slots = {s.name for s in v.slots}
        assert len(slots) == len(v.slots)
        assert all({r.first, r.second} <= slots for r in v.rules)
        assert all(0 <= p.minimum <= p.maximum and "not measured" in p.rationale for p in v.priors)


def test_cover_and_opposed_walls_derive_empty_bay_not_exit():
    r = inspect_assembly("covered_bay", bay())
    assert r["state"] == "compatible_model_checks_only"
    v = r["void"]
    assert v["state"] == "clear_sample_in_model"
    assert (v["depth"], v["clear_width"], v["clear_height"]) == (3, 1, 2)
    assert v["mouth"]["plane"] == 0
    assert not v["exit_verified"] and v["photo_evidence"] == "not_tested"


def test_reversing_entry_changes_niche_hypothesis():
    b = bay()
    b["back"] = part("back", "wall", (1.1, 0, 0), (1.3, 1, 2))
    assert inspect_assembly("recess", b)["void"]["depth"] == 1.1
    reverse = inspect_assembly("recess", b, inward=-1)["void"]
    assert reverse["mouth"]["plane"] == 3
    assert reverse["depth"] == 1.7
    assert reverse["state"] == "backed_bay_in_model"


def test_partial_or_misaligned_back_is_not_authoritative():
    b = bay()
    b["back"] = part("back", "wall", (1., 0, 0), (1.4, .4, 2))
    assert inspect_assembly("recess", b)["void"]["state"] == "unknown"


def test_fill_at_mouth_rejected_even_when_outer_shape_matches():
    b = bay()
    b["back"] = part("back", "wall", (0., 0, 0), (.1, 1, 2))
    assert inspect_assembly("recess", b)["void"]["reason"] == "back_fills_mouth"


def test_clearance_does_not_ignore_intervening_solids():
    b = bay()
    b["obstacles"] = [part("plug", "wall", (1.8, 0, 0), (2., 1, 2)),
                      part("bystander", "post", (-2., .8, 0), (-1., 1., 2.))]
    r = inspect_assembly("covered_bay", b)
    assert r["state"] == "mismatch"
    assert r["void"]["occluding_parts"] == ["plug"]


def test_empty_slots_do_not_imply_niche_or_wall():
    b = bay()
    del b["right"]
    r = inspect_assembly("recess", b)
    assert r["state"] == "unknown"
    assert set(r["missing"]) == {"right", "back"}
    assert r["void"]["state"] == "unknown"


def test_detached_cover_cannot_create_valid_masonry_configuration():
    b = bay()
    b["cover"] = part("cover", "deck", (0, -.2, 2.1), (3, 1.2, 2.3))
    assert inspect_assembly("covered_bay", b)["void"]["reason"] == "detached_side_cover"


def test_tiny_void_abstains_without_throwing():
    b = bay()
    b["back"] = part("back", "wall", (.03, 0, 0), (.6, 1, 2))
    assert inspect_assembly("recess", b)["void"]["reason"] == "insufficient_clear_depth"


def test_multi_post_stack_all_contacts_count_and_posts_need_not_be_centered():
    posts = [part("p0", "post", (.1, 0, 0), (.2, .15, 2)),
             part("p1", "post", (2.8, 0, 0), (3., .15, 2))]
    model = {
        "post": posts, "deck": part("d", "deck", (0, -1, 2.3), (3, 1, 2.5)),
        "beam": part("b", "beam", (0, 0, 2), (3, .15, 2.3)),
        "ground": part("g", "ground", (-1, -1, -.2), (4, 1, 0)),
    }
    r = inspect_assembly("deck_timber", model)
    assert sum(x["state"] == "compatible" for x in r["relations"]) == 5
    posts[-1] = part("p1", "post", (3.4, 0, 0), (3.6, .15, 2))
    assert inspect_assembly("deck_timber", model)["state"] == "mismatch"


def test_level_alignment_without_contact_rejected():
    b = {
        "opening": part("door", "door", (0, 0, 0), (.2, 1, 2)),
        "wall": part("wall", "wall", (0, -2, 0), (.2, 3, 2.5)),
        "level": part("step", "landing", (-3, -1, -.3), (-1, 2, 0)),
    }
    assert inspect_assembly("wall_door", b)["state"] == "mismatch"
    assert inspect_assembly("wall_door", {**b, "level": part("step", "landing", (-3, -1, -.3), (0, 2, 0))})["state"] == "compatible_model_checks_only"


def test_invalid_role_duplicate_and_dimensions_fail_explicitly():
    b = bay()
    with pytest.raises(ValueError):
        inspect_assembly("covered_bay", {**b, "cover": b["left"]})
    with pytest.raises(ValueError):
        inspect_assembly("covered_bay", {**b, "right": b["left"]})
    with pytest.raises(ValueError):
        inspect_assembly("covered_bay", b, tolerance=float("nan"))


def test_silhouette_improvement_cannot_hide_void_loss():
    result = compare_reviews({"visual": Observation(.7, "fixed"), "voids": Observation(1., "rays")},
                             {"visual": Observation(.95, "fixed"), "voids": Observation(.0, "rays")})
    assert result["status"] == "rejected" and result["critical_vetoes"] == ["voids"]
    assert result["axes"]["visual"]["delta"] == pytest.approx(.25)
    assert result["total_score"] is None


def test_camera_protocol_change_drops_comparability_not_error():
    before = {"visual": Observation(.6, "fixed"), "multiview": Observation(.7, "v1")}
    after = {"visual": Observation(.8, "fixed"), "multiview": Observation(.9, "v2")}
    r = compare_reviews(before, after)
    assert r["critical_vetoes"] == ["multiview"]
    assert r["axes"]["multiview"] == {"state": "unmatched_protocol", "delta": None}
    assert compare_reviews({"visual": before["visual"]}, {"visual": after["visual"]})["status"] == "provisional_improvement"


def test_noncritical_tradeoff_does_not_gain_full_status():
    before = dict.fromkeys(AXES, Observation(.6, "fixed"))
    after = {**before, "visual": Observation(.8, "fixed"), "proportions": Observation(.5, "fixed")}
    assert compare_reviews(before, after)["status"] == "tradeoff"
    after["proportions"] = Observation(.6, "fixed")
    assert compare_reviews(before, after)["status"] == "non_regression_gain"


def test_soft_dimensions_keep_groups_and_never_assign_scale():
    riser, tread = CATALOGUE["stair_straight"].priors[:2]
    door = CATALOGUE["wall_door"].priors[1]
    stair = [ScaleCue("riser", "flight-1", .18, riser), ScaleCue("tread", "flight-1", .27, tread)]
    assert compatible_scale(stair)["state"] == "one_group_only"
    result = compatible_scale([*stair, ScaleCue("height", "threshold-1", 2., door)])
    assert result["state"] == "soft_agreement" and not result["assign_metric_scale"]
    assert result["agreement"][0] < 1 < result["agreement"][1]
    assert compatible_scale([*stair, ScaleCue("height", "threshold-1", 8., door)])["state"] == "soft_conflict"


def test_role_binding_preserves_alternatives_and_does_not_invent_optional_back():
    from brickhouse.vision.architectural_grammar import propose_assemblies
    supplied = tuple(bay().values())
    result = propose_assemblies(supplied, ("covered_bay", "recess"))
    assert not result["truncated"] and result["selected"] is None
    h = result["hypotheses"]
    assert any(r["variant"] == "covered_bay" and r["review"]["void"]["state"] == "clear_sample_in_model" for r in h)
    assert all(r["review"]["state"] != "compatible_model_checks_only" for r in h if r["variant"] == "recess")


def test_proposals_bound_work_even_if_role_pools_create_many_self_pairings():
    from brickhouse.vision.architectural_grammar import propose_assemblies
    parts = tuple(part(f"w{i:2d}", "wall", (0,i,0), (3,i+.2,2)) for i in range(24))
    result = propose_assemblies(parts, ("covered_bay", "recess"), budget=8)
    assert result["truncated"] and result["assignments_examined"] == 8
    assert result["attempts_by_variant"] == {"covered_bay": 4, "recess": 4}


def test_brace_contacts_check_endpoints_not_box_overlap():
    from brickhouse.vision.architectural_grammar import check_brace
    post = part("p", "post", (-.1,-.1,0), (.1,.1,2))
    beam = part("b", "beam", (-2,-.12,2), (2,.12,2.2))
    for x in (-.6,.6):
        result = check_brace(((0,0,1.3),(x,0,2)), post, beam)
        assert result["state"] == "compatible_model_checks_only" and not result["strength_verified"]
    assert check_brace(((0,0,1.3),(.6,.5,2)), post, beam)["state"] == "mismatch"
    assert check_brace(((0,0,1.3),(0,0,2)), post, beam)["reason"] == "not_a_diagonal"
