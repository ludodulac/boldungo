import pytest
from brickhouse.scene.massing_hypotheses import Footprint, assembly_choices, transfer_inspection
from brickhouse.scene.models import ExteriorMaterial


def test_material_and_function_require_cues_and_do_not_supply_measurements():
    assert assembly_choices("cover", ExteriorMaterial.METAL, cue_ids=()) is None
    assert assembly_choices("cover", ExteriorMaterial.TIMBER, cue_ids=("a",)) is None
    cover = assembly_choices("cover", ExteriorMaterial.METAL, cue_ids=("roof-eave",))
    assert "pitch" in cover.unknown and len(cover.alternatives) >= 2
    deck = assembly_choices("raised_deck", ExteriorMaterial.TIMBER, cue_ids=("p3-brace",))
    assert "footing" in deck.unknown


def test_plan_overlap_is_not_a_step_and_contact_is_not_certification():
    a, b = Footprint(-2, 0, 3, 5), Footprint(-3, 0, 1, 4)
    assert transfer_inspection(a, (b,), .2)["status"] == "plan_conflict"
    assert a.plan_overlap_m2(b) == 2
    c = Footprint(-3, 0, 1, 3)
    r = transfer_inspection(a, (c,), .2)
    assert r == dict(max_part_plan_overlap_m2=0., longest_shared_edge_m=2., model_step_m=.2,
                     status="candidate_interface_only", walkability_verified=False)
    assert transfer_inspection(a, (c,), -.2)["status"] == "missing_positive_step_interface"


def test_reject_empty_or_nonfinite_footprint_and_corner_contact():
    assert Footprint(0, 1, 0, 1).shared_edge_m(Footprint(1, 2, 1, 2)) == 0
    with pytest.raises(ValueError):
        Footprint(0, 1, 0, float("inf"))
