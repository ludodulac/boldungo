import numpy as np
from geometry_islands import audit, similarity, sample_grid
from fuse_masked_planes import pad_region


def test_known_rotation_and_translate():
    pts=np.random.default_rng(42).standard_normal((300,3))
    rotate=np.array([[0,1,0],[-1,0,0],[0,0,1]])
    fixed=2*pts@rotate+[1,2,3]
    scale,R,t=similarity(pts,fixed)
    np.testing.assert_allclose((scale,R,t)[0],2,atol=1e-8)
    np.testing.assert_allclose(R,rotate,atol=1e-8)
    np.testing.assert_allclose(t,[1,2,3],atol=1e-8)


def test_wrong_depth_and_planar_proposals_not_promoted():
    rnd=np.random.default_rng(1)
    p=rnd.normal(size=(1024,3))
    uv=rnd.uniform(size=(len(p),2))
    good=2*p+[5,4,3]
    # Held checkerboard cells receive depth offsets not used for fitting.
    tiles=(uv*8).astype(int)
    held=(tiles[:,0]+3*tiles[:,1])%4==0
    assert audit(p,good,uv)[0]["status"]=="suggestion_only"
    good[held,2]+=1.7
    report,_=audit(p,good,uv)
    assert report["status"]=="reject_alignment"
    assert report["fit_fraction_within_point12"]==1
    assert report["held_fraction_within_point12"]==0
    p[:,2]=0
    assert audit(p,2*p,uv)[0]["status"]=="reject_alignment"


def test_rebase_padding_and_same_camera_pick():
    mask=np.ones((5,3),bool)
    padded=pad_region(mask,(12,10),(2,1,6,11),erosion=1)
    assert padded.sum()==16
    assert padded[2:10,3:5].all()
    z=dict(depth=np.ones((1,12,10))*3, confidence=np.ones((1,12,10)),
           masks=[[2,1,6,11]],rt=np.array([np.eye(3,4)]),k=np.array([np.eye(3)]))
    xyz=np.zeros((5,2,3))+[0,0,3]
    # Widen the region so the sparse sampling has columns after the safety margin.
    z["masks"]=[[1,1,9,11]]
    _source,target,uv=sample_grid(z,dict(xyz_a=xyz,conf_a=np.ones((5,2))*2),0,"a")
    assert len(uv)==4
    np.testing.assert_allclose(target[:,2],3)
