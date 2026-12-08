"""Small public geometry regression tests, independent of weights and photos."""
import importlib.util
from pathlib import Path
import numpy as np
import pytest

module = Path(__file__).with_name("public_geometry.py")
spec=importlib.util.spec_from_file_location("public_geometry",module)
g=importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

def test_depth_roundtrip_in_estimated_nonidentity_camera():
    k=np.array([[200.,0,100],[0,200,100],[0,0,1]])
    rt=np.array([[0,1.,0,1],[-1.,0,0,-2],[0,0,1.,2]])
    uv=np.array([[50.,60],[90,93],[105,120]])
    dep=np.array([1.2,2.1,3.8])
    world=g.unproject(uv,dep,k,rt)
    render,z=g.project(world,k,rt)
    assert np.allclose(render,uv)
    assert np.allclose(z,dep)

def test_missing_reprojection_link_never_forces_transitive_fusion():
    assert g.components(5,{(1,2),(2,3)}) == [[1,2],[3],[4],[5]]
    assert g.components(5,{(1,2),(1,3),(2,3),(4,5)}) == [[1,2,3],[4,5]]

def test_unknown_missing_depth_is_not_made_into_a_wall():
    k=np.array([[60.,0,20],[0,60,20],[0,0,1]])
    rt=np.c_[np.eye(3),np.zeros(3)]
    d=np.zeros((40,40))
    assert g.patch([10,10,30,30],d,k,rt,d.shape) is None
    d.fill(2)
    result=g.patch([10,10,30,30],d,k,rt,d.shape)
    points,count,residual=result
    assert points.shape == (4,3)
    assert count == 1
    assert residual == 0
    assert np.allclose(points[:,2],2)

def test_two_similar_rectangles_no_conflict_when_registration_unverified():
    a=dict(id="P1.opening1",view=1,role="door",score=.5,box=[.1,.1,.3,.3],
        vertices=[[-.8,-.8,1],[-.4,-.8,1],[-.4,-.4,1],[-.8,-.4,1]])
    b=dict(a,id="P2.opening1",view=2,role="window")
    k=np.tile([[50.,0,50],[0,50,50],[0,0,1]],(2,1,1))
    rt=np.tile(np.c_[np.eye(3),np.zeros(3)],(2,1,1))
    mask=np.tile([0.,0.,100.,100.],(2,1))
    assert not g.conflicting_openings([a,b],[[1],[2]],mask,k,rt)
    conflicts=g.conflicting_openings([a,b],[[1,2]],mask,k,rt)
    assert len(conflicts)==1
    assert conflicts[0]["measure"]["min_mutual_bbox_iou"] == pytest.approx(1.)
    assert conflicts[0]["verdict"]=="unresolved"
