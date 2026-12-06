import pytest
from brickhouse.vision.architectural_decomposition import Evidence, Part, Relation, decompose


def test_detected_box_is_not_measurement_and_adjacent_does_not_assign_identity():
    p = (
        Part("bay", "P1", ("window", "door"), owner=None, box=(3.,4.,5.,8.)),
        Part("wall", "P1", ("wall",), owner="neighbour"),
    )
    out = decompose(p,[Relation("bay","wall","adjacent")])
    assert out["parts"]["bay"]["owner_hypothesis"] is None
    assert out["audit"][0]["status"] == "context_only"
    assert out["metric_validated"] is False
    assert out["parts"]["bay"]["interpretive_priors"]["door"]["dimension_units"] is None


def test_incompatible_owner_is_reported_even_with_observed_relation():
    p = (Part("deck","P4",("deck",),owner="house"), Part("post","P4",("post",),owner="neighbour"))
    e = Evidence("joint","P4","contact-like visually",aspect="relation")
    out = decompose(p,[Relation("deck","post","supported_by",(e,))])
    assert out["audit"][0]["status"] == "ownership_conflict"
    assert out["audit"][0]["physical_attachment_validated"] is False


def test_new_clue_reopens_dependent_route_and_old_variants_remain_available():
    door = Part("opening","P4",("window","door"), (Evidence("sill","P4","raised_sill"),))
    other = (Part("landing","P4",("landing",)), Part("steps","P4",("step",)),
             Part("neighbour","P4",("wall",)))
    relations = [Relation("opening","landing","threshold_to"),Relation("landing","steps","threshold_to"),
                 Relation("steps","neighbour","adjacent")]
    old = decompose((door,*other),relations)
    new = Part("opening","P4",("window","door"),(
        Evidence("new","P5","walkthrough_threshold",supports=("door",),contradicts=("window",)),
    ))
    out = decompose((new,*other),relations,previous=old)
    assert old["parts"]["opening"]["preferred_role"] == "window"
    assert out["parts"]["opening"]["preferred_role"] == "door"
    assert out["reevaluate"] == ["landing","opening","steps"]
    assert out["parts"]["opening"]["alternatives"] == ["door","unknown","window"]
    assert decompose((door,*other),relations,previous=old)["reevaluate"] == []


def test_same_photo_crop_does_not_duplicate_support_and_prior_does_not_vote():
    evidence = (
        Evidence("a","P1","crop one","inferred",supports=("window",)),
        Evidence("b","P1","crop two","inferred",supports=("window",)),
        Evidence("c","regional precedent","proportion guess","prior",supports=("window",)),
        Evidence("d","P2","walkthrough_threshold",supports=("door",)),
    )
    out = decompose((Part("opening","P1",("window","door"),evidence),),())
    assert out["parts"]["opening"]["preferred_role"] == "door"


def test_invalid_role_raises():
    with pytest.raises(ValueError):
        decompose((Part("x","P1",("fractured guess unsupported",)),),())


def test_catalogue_context_is_opt_in_and_does_not_rank_or_scale():
    parts = (Part("opening","P1",("window","door")),)
    base = decompose(parts,())
    optional = decompose(parts,(),catalogue_context="FR_residential_openings")
    windows = optional["parts"]["opening"]["interpretive_priors"]["window"]
    assert windows["optional_catalogue_ranges"]
    assert all(not prior["observation"] and not prior["used_for_geometry"]
               for prior in windows["optional_catalogue_ranges"])
    assert base["candidates"] == optional["candidates"]
    assert not optional["parts"]["opening"]["interpretive_priors"]["door"]["optional_catalogue_ranges"]


def test_unresolved_dark_rectangle_does_not_turn_into_door_by_sort_order():
    p=Part("region","P1",("window","door"),(
        Evidence("dark","P1","dark image rectangle","observed","shape"),
    ))
    result=decompose((p,),[])
    assert result["parts"]["region"]["preferred_role"]=="unknown"
    assert {"door","window"} <= set(result["parts"]["region"]["alternatives"])
