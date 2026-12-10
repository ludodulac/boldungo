import pytest
from brickhouse.vision.bounded_surface_relations import Surface, inspect_surface_seams


def s(i,p,holes=(),frame="group-A"):
    return Surface(i,frame,tuple(p),holes,"observed",("P1",))


wall=s("wall",[(0,0,0),(2,0,0),(2,0,2),(0,0,2)])


def one(other,main=wall):
    return inspect_surface_seams([main,other])[0]


def test_finite_orthogonal_junction_requires_two_boundaries():
    side=s("side",[(2,0,0),(2,1,0),(2,1,2),(2,0,2)])
    q=one(side)
    assert q["relation"]=="boundary_to_boundary"
    assert q["orthogonal_candidate"] and q["source_visibility"]=="not_inferred"
    assert q["seams"][0]["length"]==pytest.approx(2)


def test_offset_same_infinite_planes_do_not_create_seam():
    side=s("side",[(2,.2,0),(2,1,0),(2,1,2),(2,.2,2)])
    assert one(side)["relation"]=="unwitnessed_plane_intersection"
    assert one(s("other",wall.outline,frame="group-B"))["relation"]=="unregistered"


def test_midwall_connection_not_called_bounded_corner_and_hole_stays_free():
    face=s("body",wall.outline,(((.5,0,.4),(1.5,0,.4),(1.5,0,1.6),(.5,0,1.6)),))
    side=s("side",[(1,0,0),(1,1,0),(1,1,2),(1,0,2)])
    q=one(side,face)
    assert q["relation"]=="boundary_to_interior"
    assert sum(x["length"] for x in q["seams"])==pytest.approx(.8)
    hidden=s("side",[(1,0,.7),(1,1,.7),(1,1,1.2),(1,0,1.2)])
    assert one(hidden,face)["seams"]==[]


def test_recess_is_not_merged_with_coplanar_facade():
    back=s("recess",[(0,.2,0),(2,.2,0),(2,.2,2),(0,.2,2)])
    assert one(back)["relation"]=="parallel_or_offset"
    far=s("coplanar",[(3,0,0),(4,0,0),(4,0,2),(3,0,2)])
    assert one(far)["relation"]=="coplanar_compatibility_only"
    invalid=s("warped",[(3,0,0),(4,0,0),(4,.4,2),(3,0,2)])
    with pytest.raises(ValueError,match="non-planar"):
        one(invalid)
