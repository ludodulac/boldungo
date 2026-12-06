"""Reproducible protocol tests; actual learned scores live in the experiment report."""
import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("scipy")

from scripts.audit_mast3r_cpu import audit_pair, loop_closures, track_summary


def viewpoints():
    rng = np.random.default_rng(42)
    xyz = rng.uniform((-2, -2, 4), (2, 2, 9), (600, 3))
    cameras = (xyz, xyz + [.75, 0, 0], xyz + [0, -.55, 0])
    pix = [v[:, :2] / v[:, 2:] * 400 + 200 for v in cameras]
    return rng, pix


def test_disjoint_tiles_support_genuine_triplet():
    _, pix = viewpoints()
    pairs = {}
    for i, j in ((0, 1), (0, 2), (1, 2)):
        result = audit_pair(np.column_stack((pix[i], pix[j])), (400, 400), (400, 400), 7)
        row, _, reserved = result
        assert row["edge_supported"] and row["reserved_off_dominant_homography"] > 25
        assert np.all(((reserved[:, 0] // 32) + 3 * (reserved[:, 1] // 32)) % 4 == 0)
        pairs[i + 1, j + 1] = result
    summary = track_summary(pairs, (1, 2, 3))
    assert summary["components"] == [[1, 2, 3]]
    assert summary["three_view_cycles"]["1-2-3"]["closure_with_reserved_ij_anchor"] > 40


def test_shuffled_pair_and_broken_triangle_are_not_supported():
    rng, (a, b, c) = viewpoints()
    shuffled = np.column_stack((a, b[rng.permutation(len(b))]))
    row, _, _ = audit_pair(shuffled, (400, 400), (400, 400), 7)
    assert not row["edge_supported"]
    assert loop_closures(np.column_stack((a, b)), np.column_stack((a, c)),
                         np.column_stack((b, c + 100))) == 0


def test_coarse_region_accounts_for_center_crop(tmp_path):
    from PIL import Image
    from scripts.audit_mast3r_cpu import compare_rois, house_mask

    path = tmp_path / "source.png"
    Image.new("RGB", (128, 49)).save(path)
    region = house_mask(path, (128, 49), ((4, 1), (12, 1), (12, 6), (4, 6)), (192, 512))
    assert region[2, 16] and not region[1, 16]  # 4× source y=1, minus 2 pixels of crop
    mask, counts = compare_rois(np.array([[16, 2, 16, 2], [16, 1, 16, 2], [16, 1, 16, 1]]),
                                region, region)
    assert mask.tolist() == [True, False, False]
    assert counts == {"both_inside": 1, "either_endpoint_outside": 2, "both_outside": 1}
