
import numpy as np
import pytest

from scripts.benchmark_independent_ouvrage import (
    _angular_gap, _shape, _screen, _reverse_pixels, portal_poses, bracket,
)


def test_perspective_inverse_on_mouth_plane_and_no_behind_intersection():
    pose=portal_poses(5,1.62,mode="mouth_four_points")[0]
    corners=_shape(1,1.62)
    pix=_screen(corners,pose.camera)
    xyz=_reverse_pixels(pose.camera,pix,np.array((0,0,0)),np.array((0,1,0)))
    assert np.allclose(xyz,corners)
    assert _screen(corners-20*np.array((0,1,0)),pose.camera) is None


def test_p4_left_corner_reserved_differs_from_fit_not_a_false_confirmation():
    fit=portal_poses(4,1.62,mode="mouth_four_points")[0]
    held=portal_poses(4,1.62,mode="left_foot_reserved")[0]
    assert fit.mouth_upper_in_error<5 and fit.held_left_foot_error_px is None
    assert held.held_left_foot_error_px>25


def test_bracket_contains_counterexamples_and_keeps_count_unknown():
    hints={"riser_count":"undetermined"}
    policy=bracket(hints)
    assert {"left","right","straight","return"}=={q.configuration for q in policy.values()}
    assert {"open","solid"}=={q.cheek for q in policy.values()}
    assert {"stepped","raked"}=={q.guard_profile for q in policy.values()}
    assert _angular_gap(-88,89)==3
    with pytest.raises(ValueError):
        bracket({"riser_count":"confirmed"})
