import numpy as np
import pytest

from brickhouse.spatial_terrain import review_raster_cue
from scripts.audit_constructive_context import common_vanishing_point, signed_bend


def test_vanishing_point_is_homogeneous_and_can_be_infinite():
    vertical = common_vanishing_point(((2, 1), (2, 4)), ((4, 1), (4, 4)))
    assert vertical[2] == pytest.approx(0)
    assert abs(vertical[1]) == pytest.approx(1)
    assert common_vanishing_point(((2, 0), (2, 4)), ((2, 9), (2, 5))) is None


def test_vanishing_uses_unoriented_finite_observations():
    point = common_vanishing_point(((0, 0), (2, 2)), ((2, 4), (0, 4)))
    assert point[:2] / point[2] == pytest.approx([4, 4])
    with pytest.raises(ValueError):
        common_vanishing_point(((0, 0), (0, 0)), ((2, 4), (0, 4)))


def test_same_grade_witness_does_not_infer_slope_or_height():
    point = common_vanishing_point(((0, 0), (2, 2)), ((2, 4), (0, 4)))
    # An inclined image edge converges to the same vanishing point.
    curb = review_raster_cue((0, 2), (2, 3), "curb", horizontal_vanishing_points=[point])
    assert curb["status"] == "compatible_with_projection"
    assert curb["grade_inferred"] is False
    missed = review_raster_cue((0, 2), (2, 1), "curb", horizontal_vanishing_points=[point])
    assert missed["status"] == "direction_requires_review"
    assert missed["grade_inferred"] is False


def test_projected_bend_cannot_choose_between_a_right_angle_and_an_oblique_return():
    # Orthogonal XY corner under one uncalibrated plane map; a 45 degree
    # oblique XY corner under a different map. Same pixels despite geometry.
    right = np.array([[0, 0], [1, 0], [1, 1]])
    oblique = np.array([[0, 0], [1, 0], [2, 1]])
    rect_projection = np.array([[1, 0], [.4, .25]])
    bevel_projection = np.array([[1, 0], [-.6, .25]])
    projection = right @ rect_projection
    np.testing.assert_allclose(oblique @ bevel_projection, projection)
    first, second = np.diff(projection, axis=0)
    angle = lambda direction: np.degrees(np.arctan2(direction[1], direction[0]))
    assert signed_bend(angle(first), angle(second)) == pytest.approx(32.005383)
    assert signed_bend(angle(-first), angle(second)) == pytest.approx(32.005383)
