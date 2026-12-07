from brickhouse.vision.assembly_relations import Link, Part, infer_relationships


def test_window_in_wall_but_does_not_assign_a_floor_automatically():
    report=infer_relationships([
        Part("window","window",(1,-.03,.7),(2,.03,1.3),"observed"),
        Part("wall","wall",(0,0,0),(3,.1,2),"observed"),
        Part("floor","floor",(0,0,-.2),(3,2,0),"observed"),
    ])
    links={r["mode"]:r for r in report["relations"]}
    assert links["hosted_in"]["evidence"]=="inferred"
    assert links["hosted_in"]["void_not_verified"]
    assert links["serves_level"]["state"]=="unknown"


def test_competing_hosts_abstain_from_selecting_identity():
    a=Part("w","window",(1,0,1),(1.4,.15,1.4))
    b=Part("a","wall",(0,0,0),(2,.08,2))
    c=Part("b","wall",(0,.08,0),(2,.15,2))
    result=infer_relationships((a,b,c))["relations"]
    assert all(r["identity_selection"]=="ambiguous_candidates" for r in result)


def test_steps_and_doors_need_connected_walking_surface_and_level():
    parts=[
        Part("door","door",(1,-.1,1),(2,0,3),"observed"),
        Part("lower","stair_lower_endpoint",(1,-1,.1),(2,-.8,.14)),
        Part("upper","stair_upper_endpoint",(1,-.3,1),(2,-.2,1.05)),
        Part("upper-floor","landing",(0,-.2,.9),(3,2,1)),
        Part("far-floor","floor",(0,.7,.9),(3,2,1)),
        Part("near-step","floor",(0,-2,-.2),(3,-.8,0)),
    ]
    rows=infer_relationships(parts,links=[
        Link("door","far-floor","walkable_threshold","observed"),
        Link("lower","near-step","meets_level"),
    ])["relations"]
    pair={(r["a"],r["b"]):r["state"] for r in rows}
    assert pair["door","upper-floor"]=="compatible"
    assert pair["door","far-floor"]=="mismatch"
    assert pair["lower","near-step"]=="mismatch"
    assert pair["upper","upper-floor"]=="compatible"


def test_post_beam_deck_chain_needs_ground_and_finite_overlap():
    p=[
        Part("ground","ground",(0,0,-1),(2,2,0)),
        Part("post","post",(.5,.8,0),(.7,1,1.5)),
        Part("beam","beam",(.4,.8,1.5),(1.6,1,1.8)),
        Part("deck","deck",(0,0,1.8),(2,2,2)),
    ]
    r=infer_relationships(p)
    assert r["chains"][0]["parts"]==["ground","post","beam","deck"]
    assert r["chains"][0]["evidence"]=="assumed"
    assert not infer_relationships(p[1:])["chains"]


def test_parapet_and_roof_report_contact_not_whole_route_or_bearing_capacity():
    p=[
        Part("guard","parapet",(1,-.1,0),(2,0,1)),
        Part("deck","deck",(0,0,-.3),(4,2,0)),
        Part("wall","wall",(0,0,0),(4,.1,2)),
        Part("roof","roof",(-.1,-.2,2),(4.1,2,2.1)),
    ]
    r={(x["a"],x["b"],x["mode"]):x for x in infer_relationships(p)["relations"]}
    assert r["guard","deck","guards"]["guarded_span_fraction_of_edge"]==.25
    assert r["roof","wall","borne_by"]["load_capacity_not_verified"]


def test_missing_witness_abstains_and_direct_claim_does_not_override_gap():
    a=Part("post","post",(0,0,.2),(1,1,2),"observed")
    b=Part("grade","ground",(0,0,-1),(1,1,0),"observed")
    links=[Link("post","grade","founded_on","observed"),Link("post","absent","supports")]
    r=infer_relationships([a,b],links=links)["relations"]
    assert {q["state"] for q in r}=={"mismatch","unknown"}
    assert not any(q.get("observed_relation_supported") for q in r)


def test_explicit_visual_evidence_preserves_weakest_part_provenance():
    a=Part("roof","roof",(0,0,2),(1,1,2.2),"observed")
    b=Part("wall","wall",(0,0,0),(1,.1,2),"assumed")
    link=Link("roof","wall","borne_by","observed")
    r=infer_relationships([a,b],links=[link])["relations"][0]
    assert r["state"]=="compatible" and r["evidence"]=="assumed"


def test_transition_tolerance_can_allow_a_step_without_loosened_bearing():
    door = Part("door","door",(0,0,.03),(1,.1,2))
    road = Part("road","ground",(0,-1,-1),(1,0,0))
    report = infer_relationships([door,road], transition_tolerance=.04)
    assert report["relations"][0]["state"]=="compatible"
    assert infer_relationships([door,road])["relations"][0]["state"]=="mismatch"
