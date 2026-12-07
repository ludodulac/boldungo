import pytest
from facade_scale import rectified_deltas, estimate
from facade_geometry import remap


def test_known_skew_plane():
    quad=[(10,20),(200,20),(200,100),(10,100)]
    assert rectified_deltas(quad,{'ref':(0,(105,45),(200,45))})['ref']==pytest.approx(.5)

def test_crossed_rejected():
    with pytest.raises(ValueError):
        rectified_deltas([(0,0),(20,20),(0,20),(20,0)],{})

def test_replicated_family_is_not_corroboration():
    q=[(0,0),(100,0),(100,100),(0,100)]
    s={'a':(0,(0,0),(50,0)),'b':(0,(0,90),(50,90))}
    r=estimate([q],s,{'a':('windows',1,2),'b':('windows',1,2)})
    assert r['width']['status']=='single_family'
    assert r['width']['agreement'] is None

def test_disjoint_priors_are_not_averaged():
    q=[(0,0),(100,0),(100,100),(0,100)]
    s={'a':(0,(0,0),(50,0)),'b':(0,(0,90),(50,90))}
    r=estimate([q],s,{'a':('windows',1,2),'b':('door',3,5)})
    assert r['width']['status']=='conflict'
    assert r['width']['agreement'] is None

def test_shared_edges_and_outer_corners():
    assert remap(5,[0,5,10],[0,6,10])==6
    assert remap(0,[0,5,10],[0,6,10])==0
    assert remap(10,[0,5,10],[0,6,10])==10
    assert remap(-.1,[0,5,10],[0,6,10])==-.1
    with pytest.raises(ValueError):
        remap(5,[0,5,10],[0,10,10])
