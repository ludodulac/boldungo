import pytest

from brickhouse.constructive_assembly import Interface, Member, ReservedVoid, StairAssembly, inspect_assembly


def sample(carrier_role="masonry_web"):
    return [
        Member("ground","ground",(0,0,-1),(6,3,0),"soil"),
        Member("flight","stair_flight",(1,0,2),(4,1,2.4),"concrete"),
        Member("carrier",carrier_role,(1,.15,0),(3,.55,2),"concrete"),
    ]


def inspect_parts(parts, *, interfaces, voids=()):
    return inspect_assembly(parts, interfaces=interfaces, voids=voids, grounds=("ground",),
                            assemblies=(StairAssembly("stair",("flight",)),))


@pytest.mark.parametrize("role,family",[("masonry_web","masonry_to_ground"),
                                       ("pier","on_discrete_or_other_bearing")])
def test_masonry_and_piers_remain_distinct_when_support_has_ground_chain(role,family):
    r=inspect_parts(sample(role), interfaces=(Interface("flight","carrier","bear"),
                                              Interface("carrier","ground","bear")))
    assert r["assemblies"][0]["decks"][0]["carriers"] == [
        {"family":family,"path":["flight","carrier","ground"]}]


def test_apparent_parapet_contact_does_not_make_it_a_carrier():
    r=inspect_parts(sample("parapet"), interfaces=(Interface("flight","carrier","bear"),
                                                    Interface("carrier","ground","bear")))
    assert r["interfaces"][0]["state"]=="geometric_contact"
    assert not r["interfaces"][0]["potential_carrier"]
    assert r["assemblies"][0]["state"]=="construction_unresolved"


def test_surface_alignment_without_overlap_or_declared_attachment_is_insufficient():
    p=sample() + [Member("remote","wall",(7,.05,0),(8,.7,2))]
    r=inspect_parts(p, interfaces=(Interface("flight","remote","bear"),
                                   Interface("flight","carrier","side")))
    assert r["interfaces"][0]["state"]=="insufficient_face_overlap"
    assert r["assemblies"][0]["decks"][0]["carriers"]==[]


def test_suspension_is_valid_only_as_candidate_with_chain_above():
    p=sample() + [
        Member("hanger","hanger",(2,.3,2.4),(2.3,.5,3),"steel"),
        Member("beam","beam",(1,.1,3),(4,.9,3.3),"steel"),
        Member("wall","wall",(4,0,0),(4.5,1,4),"masonry"),
    ]
    edges=(Interface("flight","hanger","hang"),Interface("hanger","beam","hang"),
           Interface("beam","wall","anchor",0),Interface("wall","ground","bear"))
    r=inspect_parts(p,interfaces=edges)
    assert r["assemblies"][0]["decks"][0]["carriers"][0]["family"]=="suspended"
    assert r["interfaces"][0]["material_relation"]=="material_transition"
    assert inspect_parts(p,interfaces=edges[:-1])["assemblies"][0]["decks"][0][
        "ungrounded_candidates"]==["hanger"]


def test_reserved_void_does_not_turn_other_unobserved_spaces_into_defects():
    passes=ReservedVoid("passage",(3.1,.2,0),(4,1,1.9))
    blocked=ReservedVoid("passage-test",(2,.2,0),(3.3,1,1.9))
    r=inspect_parts(sample(),interfaces=(),voids=(passes,blocked))
    assert r["voids"][0]["state"]=="clear_of_listed_members"
    assert r["voids"][1]["intrusions"]==["carrier"]
    assert r["voids"][1]["state"]=="blocked_by_modeled_solid"


def test_side_joint_gaps_and_material_labels_not_load_claims():
    p=sample() + [
        Member("left","parapet",(1,-.15,2),(2,0,2.4),"brick"),
        Member("right","parapet",(2.1,-.15,2),(3,0,2.4),"brick"),
    ]
    r=inspect_parts(p,interfaces=(Interface("left","right","continuity",0),
                                 Interface("flight","left","side",1)))
    assert r["interfaces"][0]["state"]=="gap"
    assert r["interfaces"][0]["material_relation"]=="same_label"
    assert r["interfaces"][1]["state"]=="geometric_contact"
    assert r["assemblies"][0]["decks"][0]["carriers"]==[]


def test_role_path_cycles_do_not_count_as_grounding():
    p=sample() + [Member("wall","wall",(4,0,0),(4.5,1,4))]
    r=inspect_parts(p,interfaces=(Interface("flight","wall","anchor",0),
                                 Interface("wall","flight","side",0)))
    assert r["assemblies"][0]["decks"][0]["ungrounded_candidates"]==["wall"]


def test_missing_member_is_unknown_but_duplicate_finite_witness_is_invalid():
    r=inspect_parts(sample(),interfaces=(Interface("flight","absent","bear"),))
    assert r["interfaces"][0]["state"]=="not_modeled"
    with pytest.raises(ValueError):
        inspect_parts(sample()+sample(),interfaces=())


def test_masonry_side_skin_over_pier_is_not_wall_all_the_way_to_ground():
    p=sample()[:2]+[
        Member("carrier","masonry_web",(1,.1,1),(3,.7,2)),
        Member("pier","pier",(2,.3,0),(2.3,.5,1)),
    ]
    edges=(Interface("flight","carrier","bear"), Interface("carrier","pier","bear"),
           Interface("pier","ground","bear"))
    r=inspect_parts(p, interfaces=edges)
    assert r["assemblies"][0]["decks"][0]["carriers"] == [
        {"family":"on_discrete_or_other_bearing","path":["flight","carrier","pier","ground"]}]


def test_two_geometrically_touching_parts_cannot_suspend_each_other():
    p=sample()[:2]+[Member("beam","beam",(1,.1,2.4),(4,.9,3))]
    edges=(Interface("flight","beam","hang"),Interface("beam","flight","bear"))
    r=inspect_parts(p,interfaces=edges)
    assert all(v["potential_carrier"] and v["state"]=="geometric_contact" for v in r["interfaces"])
    assert r["assemblies"][0]["decks"][0]["ungrounded_candidates"]==["beam"]
