"""Reproduce the plane envelope from only the five pinned photographs."""
from pathlib import Path
import runpy

import pytest

pytest.importorskip("cv2")
from brickhouse.render_inspection import scene_sha256

ROOT=Path(__file__).resolve().parents[2]


def test_five_photo_hulls_are_independent_and_distinguish_proxy_holdout(tmp_path):
    mod=runpy.run_path(str(ROOT/"scripts/reconstruct_photo_hull.py"))
    paths={}
    for i in range(1,6):
        photo=f"{i:02}-original.jpg"
        paths[i]=tmp_path/photo
        paths[i].symlink_to(ROOT/photo)
    meshes,info=mod["build"](paths)
    assert info["owner_measurements_used"] == info["previous_scene_inputs"] == 0
    assert set(meshes)=={"street_profile","garden_profile","balanced_profiles","balanced_oblique_opening"}
    assert len({scene_sha256(m) for m in meshes.values()})==4
    assert info["lateral_interval_overlap"]
    assert info["depth_by_variant"]["street_profile"] > info["depth_by_variant"]["garden_profile"]
    assert info["holdout"]["photo"]==5
    assert info["holdout"]["counts_for_metric_validation"] is False
    assert info["holdout_oblique_compromise"]["fit_photos_for_window"] == [3,4]
    assert info["holdout_oblique_compromise"]["median_center_error_normalized_wall"] < (
        info["holdout"]["median_center_error_normalized_wall"])
    assert info["promotion"] is False


def test_rejects_replaced_source(tmp_path):
    mod=runpy.run_path(str(ROOT/"scripts/reconstruct_photo_hull.py"))
    dummy=tmp_path/"other.jpg"
    dummy.write_bytes(b"not an original")
    with pytest.raises(ValueError,match="SHA-256"):
        mod["build"]({i:dummy for i in range(1,6)})
