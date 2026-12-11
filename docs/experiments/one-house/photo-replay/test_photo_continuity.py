from brickhouse.vision.photo_continuity import Trace, continuity, repeated_offsets, scale_intersection, roof_fit, project

def edge(u,v=10,view="cam",frame="same",visible=True):
    return Trace(view,frame,((u,v),(u+3,v)),visible)

def test_separated_and_hidden():
    assert continuity(edge(0),edge(3,11),shared_depth=True)["state"]=="compatible"
    assert continuity(edge(0),edge(3,14),shared_depth=True)["state"]=="separated"
    assert continuity(edge(0),edge(3,11,visible=False),shared_depth=True)["state"]=="unknown"
    assert continuity(edge(0),edge(3,11,frame="background"),shared_depth=True)["state"]=="unknown"
    assert continuity(edge(0),edge(3,11))["state"]=="unknown"
    assert continuity(edge(0),edge(50),shared_depth=True)["state"]=="unknown"

def test_partial_sequence_never_counted_as_complete():
    f=lambda s:repeated_offsets(s,tangent=(1,0),gravity=(0,-1))
    assert f([edge(0,20),edge(10,16),edge(20,12)])["rise"]==4
    assert f([edge(0,20),edge(10,16),edge(20,12,visible=False)])["state"]=="unknown"
    assert f([edge(0,20),edge(10,16),edge(20,20)])["state"]=="unknown"

def test_family_and_inconsistent_metric_bounds():
    d=[("door",1,1.9,2.2,True),("door",1.01,1.9,2.2,True)]
    assert scale_intersection(d+[("rail",.5,.9,1.15,False)])["state"]=="insufficient_families"
    assert scale_intersection(d+[("stair",.09,.15,.19,True)])["state"]=="conditional"
    assert scale_intersection(d+[("stair",.24,.15,.19,True)])["state"]=="conflict"

def test_roof_extrapolation_does_not_require_slope_change():
    a={"registered":True,"run":1,"fall":.3}
    assert roof_fit([a,dict(a,run=2,fall=.6)])["state"]=="compatible"
    assert roof_fit([a,dict(a,run=2,fall=.9)])["state"]=="different"
    assert roof_fit([a,dict(a,registered=False)])["state"]=="unknown"

def test_project_is_local_map():
    assert project((2,4),((1,0,0),(0,1,0),(0,0,.5)))==(4,8)

def test_local_line_support_selects_parallel_intersecting_reach():
    from rebuild import line_support
    trace=[(0,0),(20,0)]
    points=[[-10,1,7,1], [0,8,20,8],[0,0,0,24],[30,0,40,0]]
    assert line_support(points,trace)==.35
    assert line_support(points[1:],trace)==0

def test_perspective_segment_conversion_is_not_division_between_raw_images():
    import pytest
    with pytest.raises(ValueError):
        project((2,4),((1,0,0),(0,1,0),(.5,0,-1)))
