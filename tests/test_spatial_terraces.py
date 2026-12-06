import json

import pytest

from brickhouse.spatial_terraces import (
    Deck, Rail, Support, UndersideProbe, WallContact, analyze_deck_joint, analyze_terrace,
)


def test_chamfered_deck_has_oblique_edge_and_preserves_cutout():
    deck = Deck("timber", ((0, 0), (4, 0), (4, 2), (3, 3), (0, 3)), 2, .2, "wood")
    report = analyze_terrace(deck, supports=(Support("at cut", (3.9, 2.9), 1.8), Support("inboard", (2, 1), 1.8)))
    assert report["plan_area"] == 11.5
    assert [r["index"] for r in report["edges"] if r["oblique_in_scene_frame"]] == [2]
    assert [s["state"] for s in report["supports"]] == ["outside", "contact_candidate"]
    assert report["load_path_verified"] is False
    json.dumps(report)


def test_concave_terrace_is_not_filled_by_bounding_box():
    deck = Deck("L", ((0, 0), (3, 0), (3, 1), (1, 1), (1, 3), (0, 3)), 2, .2)
    result = analyze_terrace(deck, supports=(Support("unsupported by deck", (2, 2), 1.8),))
    assert result["plan_area"] == 5
    assert result["supports"][0]["footprint"] == "outside"
    assert result["vertical_support_state"] == "unknown"


def test_rail_intervals_dont_hide_hole_or_mark_occlusion_as_broken():
    deck = Deck("deck", ((0, 0), (4, 0), (4, 3), (0, 3)), 2, .2, access_edges=(1,))
    options = dict(
        rails=(Rail("left", (0, 0), (1, 0), 2), Rail("right", (4, 0), (2, 0), 2),
               Rail("wrong floor", (1, 0), (2, 0), 2.3)),
        walls=(WallContact("adjacent", (4, 3), (0, 3), -1, 3, acts_as_barrier=True),),
    )
    report = analyze_terrace(deck, **options)
    assert report["edges"][0]["state"] == "unknown"
    assert report["edges"][0]["rail_gaps"] == [(1, 2)]
    assert report["edges"][1]["state"] == "access"
    assert report["edges"][2]["state"] == "covered"
    assert report["edges"][2]["rail_gaps"] == [(0, 4)]
    assert analyze_terrace(deck, **options, rail_inventory_complete=True)["edges"][0]["state"] == "gap"


def test_rail_end_intervals_join_on_oblique_edge():
    deck = Deck("oblique", ((0, 0), (4, 0), (3, 3), (0, 3)), 2, .2)
    good = (Rail("a", (4, 0), (3.5, 1.5), 2), Rail("b", (3.5, 1.5), (3, 3), 2))
    assert analyze_terrace(deck, rails=good)["edges"][1]["state"] == "covered"
    assert not analyze_terrace(deck, rails=good)["edges"][1]["rail_gaps"]


def test_support_check_distinguishes_gap_penetration_and_inventory():
    deck = Deck("slab", ((0, 0), (3, 0), (3, 3), (0, 3)), 2, .2)
    result = analyze_terrace(
        deck, supports=(Support("short", (1, 1), 1.5), Support("through", (2, 1), 1.9)),
        support_inventory_complete=True,
    )
    assert [s["state"] for s in result["supports"]] == ["gap", "penetrating"]
    assert result["vertical_support_state"] == "no_modeled_support_contact"


def test_underside_samples_are_elevation_specific_and_not_access_certificates():
    deck = Deck("slab", ((0, 0), (3, 0), (3, 3), (0, 3)), 2, .2)
    result = analyze_terrace(deck, underside_probes=(
        UndersideProbe("below", (1, 1), 0, obstructions_complete=True),
        UndersideProbe("partly seen", (2, 2), .4),
        UndersideProbe("unknown terrain", (1, 2), None),
        UndersideProbe("fill", (1, 1), 0, 1.9),
        UndersideProbe("beside", (4, 1), 0),
    ))
    assert [p["state"] for p in result["underside"]] == [
        "clearance_estimate", "upper_bound_only", "unknown", "blocked_at_probe", "outside",
    ]
    assert result["underside"][0]["vertical_gap"] == pytest.approx(1.8)
    assert not result["walkability_verified"]


def test_junction_distinguishes_mixed_material_and_level_break():
    concrete = Deck("concrete", ((0, 0), (2, 0), (2, 2), (0, 2)), 2.3, .2, "concrete")
    wood = Deck("wood", ((2, 0), (4, 0), (3, 2), (2, 2)), 2, .2, "wood")
    for polygon in (wood.polygon, wood.polygon[::-1]):
        report = analyze_deck_joint(concrete, Deck(wood.id, polygon, wood.z, wood.thickness, wood.material))
        assert report["material_change"] is True
        assert report["signed_level_change"] == pytest.approx(-.3)
        assert report["state"] == "level_change_needs_transition"
        assert not report["walkability_verified"]
    assert analyze_deck_joint(concrete, concrete)["state"] == "overlapping_plan_not_a_joint"


@pytest.mark.parametrize("polygon", [
    ((0, 0), (2, 2), (0, 2), (2, 0)),
    ((0, 0), (3, 0), (1, 0), (2, 2)),
])
def test_invalid_footprints_rejected(polygon):
    with pytest.raises(ValueError):
        analyze_terrace(Deck("invalid", polygon, 2, .2))



def test_wall_contact_is_not_automatically_classed_as_protection():
    deck = Deck("deck", ((0, 0), (4, 0), (4, 3), (0, 3)), 2, .2)
    result = analyze_terrace(deck, walls=(WallContact("contact", (0, 0), (4, 0), 0, 3),))
    assert result["edges"][0]["wall_contacts"][0]["id"] == "contact"
    assert result["edges"][0]["state"] == "unknown"
