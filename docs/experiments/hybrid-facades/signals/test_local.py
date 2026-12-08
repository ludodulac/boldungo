import numpy as np
from fuse_local import plane_intersections, candidate

def sample_front():
    d=np.full((120,100),4.0)
    normals=np.zeros((*d.shape,3))
    normals[...,2]=-1
    return dict(depth=d,intrinsics=np.array([[.9,0,.5],[0,.8,.5],[0,0,1.]]),normal=normals)

def test_recover_candidate_and_width_height():
    d=sample_front()
    region=np.ones_like(d['depth'],bool)
    quad=[[.25,.25],[.75,.25],[.75,.75],[.25,.75]]
    r=candidate(d,region,quad)
    assert r['state']=='local_plane_candidate'
    assert r['held_inlier_fraction']==1.
    assert r['independent_sensor'] is False
    assert np.isclose(r['outline_mean_horizontal_over_vertical'],.8/.9)
    assert np.allclose(np.array(r['camera_frame_outline'])[:,2],4.)

def test_require_positive_finite_depth():
    d=sample_front()
    d['depth'][:]=float("inf")
    assert candidate(d,np.ones_like(d['depth'],bool),None)['state']=='insufficient_depth'

def test_grazing_and_back_facing_abstain():
    assert plane_intersections([[.5,.5]],sample_front()['intrinsics'],np.array([.1,0.,0.]),np.array([1.,0.,0.])) is None
    assert plane_intersections([[.5,.5]],np.eye(3),np.array([0.,0.,-2.]),np.array([0.,0.,1.])) is None
