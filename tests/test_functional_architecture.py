import pytest
from brickhouse.vision.functional_architecture import (
    beam_and_post, deck_footprint, developable_mass, opening_base, rake_profile,
)


def test_same_wall_attachment_different_edge_topology():
    a,ac=deck_footprint(2,8,2,"oblique",.24)
    b,bc=deck_footprint(2,8,2,"chamfer",.24)
    assert a[0]==b[0] and a[-1]==b[-1]
    assert len(a)==4 and len(b)==5
    assert ac==(7.76,-2) and bc==(7.46,-2)
    assert a[2][0]-a[1][0]<a[3][0]-a[0][0]


def test_corner_post_and_ties_are_inside_the_span():
    _,c=deck_footprint(1,6,2,"oblique",.18)
    p,ties=beam_and_post((1,c[0]),c,"near_corner")
    assert p[0]==pytest.approx(c[0]-.32) and 1<ties[0]<p[0]<ties[1]<c[0]


def test_doors_share_deck_level_windows_do_not():
    assert opening_base("french_door",2.4,2.1)==opening_base("door",2.4,2.1)==2.1
    assert opening_base("window",2.6,2.1)==2.6


def test_ground_bearing_is_not_inferred_from_covered_geometry():
    d=rake_profile(0,2,1,2,.8,0,False)
    w=rake_profile(0,2,1,2,.8,0,True)
    assert d[2:]==w[2:]
    assert [z for _,z in w[:2]]==[0,0]
    assert not developable_mass("unknown")
    assert not developable_mass("occluded")
    assert developable_mass("solid")
    with pytest.raises(ValueError):
        developable_mass("void",confirmed=True)


def test_exposed_guard_return_only_spans_the_gap():
    from brickhouse.vision.functional_architecture import exposed_edge_return
    assert exposed_edge_return(-1.8, -2.0) == (-2.0, -1.8)
    assert exposed_edge_return(-2.01, -2) is None
    assert exposed_edge_return(-1.999, -2) is None
