import numpy as np
from pytest import approx, raises
from brickhouse.vision.depth_plane_bridge import check_other_view, fit_region

K=np.array([[100,0,45],[0,100,35],[0,0,1.]])
RT=np.c_[np.eye(3),np.zeros(3)]
D=np.full((70,90),5.)
M=np.ones(D.shape,bool)


def test_same_image_plane_keeps_independent_holdout_tile():
    p=fit_region(D,K,RT,M)
    assert p["state"]=="local_plane_candidate"
    assert p["held_inlier_fraction"]==1
    assert p["normal"]==approx([0,0,-1])
    assert not p["metric"]


def test_a_closer_surface_never_counts_as_a_plane_match():
    p=fit_region(D,K,RT,M)
    v=check_other_view(p,D-1,K,RT)
    assert v["agreement"]==0 and v["closer_possible_occlusion"]==v["target_pixels"]
    assert v["farther_surface_or_mismatch"]==0


def test_other_camera_agrees_after_shift_and_keeps_scope():
    p=fit_region(D,K,RT,M)
    v=check_other_view(p,D,K,np.c_[np.eye(3),np.array([.50,0,0])])
    assert v["agreement"]==1
    assert not v["semantic_identity_verified"] and not v["independent_sensor"]


def test_rejects_tiny_or_nonrigid_frames():
    assert fit_region(D,K,RT,np.zeros(D.shape,bool))["state"]=="insufficient_depth"
    with raises(ValueError):
        fit_region(D,K,RT*2,M)


def test_holds_out_disagreement_in_checker_cells():
    y,x=np.indices(D.shape)
    d=np.where((y//6+x//6)%2==0,D,D-1)
    p=fit_region(d,K,RT,M)
    assert p["state"]=="weak_local_plane"
    assert p["held_inlier_fraction"]==0
