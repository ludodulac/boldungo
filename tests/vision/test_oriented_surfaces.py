import numpy as np
import pytest

from brickhouse.vision.oriented_surfaces import (
    Plane, compare_planes, fit_patch, intersect_pixels, inverse_depth_normal,
    orientation_gap, project, ray_evidence, unproject,
)


def test_perspective_roundtrip_and_parallel_distinct_planes():
    k = np.array([[30, 0, 10], [0, 30, 12], [0, 0, 1.]])
    rt = np.c_[np.eye(3), np.array([3, -1, 0])]
    uv = np.stack(np.meshgrid(np.arange(20), np.arange(20)), axis=-1).reshape(-1, 2)
    a = unproject(uv, np.full(len(uv), 4.), k, rt)
    b = unproject(uv, np.full(len(uv), 5.), k, rt)
    fa, QA = fit_patch(a, uv, .02)
    fb, QB = fit_patch(b, uv, .02)
    assert QA['held_fraction'] == QB['held_fraction'] == 1
    assert np.allclose(project(a, k, rt)[0], uv)
    assert np.allclose(intersect_pixels(uv, fa, k, rt)[0], a)
    result = compare_planes(fa, fb, b, .02)
    assert result['angle_deg'] == pytest.approx(0., abs=1e-5)
    assert result['holdout_supported_fraction'] == 0


def test_holdout_cells_never_refit():
    uv = np.stack(np.meshgrid(np.arange(30), np.arange(30)), axis=-1).reshape(-1, 2)
    noise = ((uv // 5).sum(axis=1) % 3 == 1).astype(float)
    xyz = np.c_[uv, noise * 12]
    p, score = fit_patch(xyz, uv, .1)
    assert orientation_gap(p.normal, (0, 0, 1)) < .001
    assert score['fit_fraction'] == 1 and score['held_fraction'] == 0


def test_depth_evidence_separates_occluded_and_missing():
    assert ray_evidence([2, 2, 2, 2], [2, 1, 3, 0], .1, [1, 1, 1, 1]) == dict(
        supported=1, potentially_hidden=1, predicted_in_front_of_evidence=1, unobserved=1)
    p = Plane(np.array([1., 0, 0]), np.array([1., 0, 0]))
    assert np.isnan(intersect_pixels(np.array([[0, 0], [-1, 0]]), p, np.eye(3), np.c_[np.eye(3), np.zeros(3)])[1]).all()


def test_relative_disparity_bias_changes_orientation():
    xy = np.stack(np.meshgrid(np.arange(15), np.arange(15)), axis=-1).reshape(-1, 2)
    k = np.diag([20, 20, 1.])
    n0 = inverse_depth_normal(2 + xy[:, 0] / 20, xy, k)
    n1 = inverse_depth_normal(1 + xy[:, 0] / 20, xy, k)
    assert orientation_gap(n0, (1, 0, 2)) < .001
    assert orientation_gap(n0, n1) > 15
    assert inverse_depth_normal(np.ones(15), np.array([[i, i] for i in range(15)]), k) is None


def test_dense_proposals_abstain_on_azimuth_and_focal_disagreement():
    from scripts.label_surface_orientations import dense_labels
    anchors = np.eye(3)
    n = np.zeros((3,10,30,3))
    n[:,:,:6] = [1,0,0]
    n[:,:,6:12] = [1,1,0]/np.sqrt(2)
    n[:,:,12:18] = [1,0,1]/np.sqrt(2)
    n[:,:,18:24] = [1,0,0]
    n[0,:,18:24] = [0,1,0]
    n[:,:,24:] = [0,0,1]
    use = np.ones((10,30),bool)
    use[:,24:] = False
    assert dense_labels(n,use,anchors)[4,[3,9,15,21,27]].tolist() == [1,0,4,0,0]
