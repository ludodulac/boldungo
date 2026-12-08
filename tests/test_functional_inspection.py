from math import dist

import pytest

from brickhouse.vision.functional_inspection import inspect_scene


def ray(y=0, state="solid", source="P4", source_kind="photo"):
    return {"start":[0,y,0], "end":[2,y,0], "state":state,
            "source":source, "source_kind":source_kind}


def hit(obj, role, distance):
    return {"object":obj,"role":role,"distance":distance}


def one(kind, rays, trace, **extra):
    return inspect_scene({"checks":[{"id":"test","kind":kind,"rays":rays,**extra}]},trace)["checks"][0]


def test_voids_and_occlusion_are_distinct_even_if_the_mesh_trace_identical():
    rows=one("void", [ray(state=s) for s in ("void","solid","occluded","unknown")],
             lambda *_:[hit("wall","wall",1)])["samples"]
    assert [r["code"] for r in rows]==["blocked_void","solid_present_at_sample","sample_occluded","sample_unknown"]
    assert one("void",[ray(state="unknown")],lambda *_:[])["status"]=="incomplete"


def test_unseen_mass_remains_unverified_not_invented():
    result=one("mass",[ray(state="unknown"),ray(state="void",source="P5")],
               lambda *_:[hit("candidate","wall",1)],objects=["candidate"])
    assert [r["code"] for r in result["samples"]]==["unsupported_mass","invented_wall_candidate"]
    assert result["distinct_photo_sources"]==["P5"]


def test_opening_role_checks_frontmost_hits_not_window_behind_an_opaque_wall():
    result=one("opening",[ray(0),ray(1),ray(2)],
        lambda a,_: ([hit("target","window",.7),hit("tree","foreground",.4)] if a[1]==0 else
        [hit("target","window",.7)] if a[1]==1 else [hit("target","french_door",.6)]),
        roles=["french_door"],objects=["target"])
    assert [r["code"] for r in result["samples"]]==[
        "foreground_masks_target","opening_role_mismatch","opening_role_matches_sample"]
    assert result["distinct_photo_sources"]==["P4"]


def test_parapet_sparse_witnesses_find_single_gap():
    result=one("parapet",[ray(0),ray(1,source="P5"),ray(2,source="section",source_kind="geometry")],
        lambda a,_: [] if a[1] else [hit("wall","parapet",1)])
    assert result["counts"]=={"supports":1,"contradicts":2,"unresolved":0}
    assert result["distinct_photo_sources"]==["P4","P5"]


@pytest.mark.parametrize("gap,status",[(0,"joint_contact_at_sample"),(.2,"joint_gap"),(-.2,"joint_overlap")])
def test_joint_requires_forward_and_reverse_real_endpoint_samples(gap,status):
    x=one("joint",[ray(source_kind="geometry")],lambda a,b:
          [hit("left","landing",1)] if a[0]==0 else [hit("right","stair",1-gap)],
          objects=["left","right"])
    assert x["samples"][0]["code"]==status
    assert x["samples"][0]["gap_along_probe"]==pytest.approx(gap)
    assert not x["distinct_photo_sources"]


@pytest.mark.parametrize("value",[-1,4,float("inf"),float("nan")])
def test_trace_must_respect_finite_segment(value):
    with pytest.raises(ValueError):
        one("void",[ray(state="void")],lambda *_:[hit("wrong","wall",value)])


def test_duplicate_ids_rejected_and_empty_check_does_not_pass():
    a={"id":"empty","kind":"void","rays":[]}
    with pytest.raises(ValueError):
        inspect_scene({"checks":[a,a]},lambda *_:[])
    assert inspect_scene({"checks":[a]},lambda *_:[])["checks"][0]["status"]=="not_assessed"


def test_clipped_geometry_witness_keeps_no_hit_unknown():
    result=one("void",[ray(state="void"),ray(state="unknown")],
               lambda a,b:[] if dist(a,b)==2 else None)
    assert [r["verdict"] for r in result["samples"]]==["supports","unresolved"]


def test_uncertain_opening_role_is_not_mislabeled_as_a_wrong_role():
    result=one("opening",[ray()],lambda *_:[hit("opening","unresolved_aperture",1)],
               roles=["french_door"])
    assert result["samples"][0]["code"]=="opening_role_unresolved"
    assert result["counts"]["contradicts"]==0
