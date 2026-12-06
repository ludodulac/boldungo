from __future__ import annotations

import json

import numpy as np
import pytest

from brickhouse.vision.hybrid_surfaces import extract_surfaces


def _cloud():
    axis = np.linspace(.02, .98, 36)
    u, v = (a.ravel() for a in np.meshgrid(axis, axis))
    uv = np.c_[u, v]
    rng = np.random.default_rng(42)
    noise = lambda: rng.normal(0, .001, len(u))
    wall = np.c_[u, noise(), .11 + v]
    ground = np.c_[u, v, noise()]
    deck = np.c_[u, .12 + .55 * v, .45 + noise()]
    outliers = rng.uniform([0, .05, .01], [1, 1, 1], size=(300, 3))
    xyz = np.concatenate([wall, ground, deck, outliers])
    image_uv = np.concatenate([uv, uv, uv, rng.random((300, 2))])
    subject = np.repeat([True, False, True, True], [len(uv)] * 3 + [300])
    return xyz, image_uv, subject


def test_surface_fit_keeps_context_and_does_not_name_observed_deck():
    xyz, uv, coverage = _cloud()
    up = np.array([0., 0., 2.])
    result = extract_surfaces(xyz, uv=uv, up=up, subject_mask=coverage, max_planes=6)
    assert up[-1] == 2, "must not mutate supplied directions"
    assert result["metric_validated"] is False
    assert "stairs" in result["unknown"]
    result = json.loads(json.dumps(result, allow_nan=False))
    by_role = {s["role"]: s for s in result["surfaces"] if s["status"] == "supported_relative_plane"}
    assert {"wall_candidate", "ground_candidate", "elevated_plane_candidate"} <= set(by_role)
    assert by_role["ground_candidate"]["region"] == "context"
    assert "deck" in by_role["elevated_plane_candidate"]["unresolved_role_alternatives"]
    assert by_role["elevated_plane_candidate"]["extent_provisional"] is True
    assert len(by_role["wall_candidate"]["vertices"]) >= 3
    assert any(r["status"] == "parallel_offsets_distinct_or_conflicting" for r in result["relations"])


def test_rotations_scale_and_translation_do_not_supply_absolute_units():
    xyz, uv, coverage = _cloud()
    a = extract_surfaces(xyz, uv=uv, up=[0, 0, 1], subject_mask=coverage)
    xyz = 5 * xyz[:, [2, 0, 1]] + [8, 3, 4]
    b = extract_surfaces(xyz, uv=uv, up=[1, 0, 0], subject_mask=coverage)
    roles = lambda rows: {r["role"] for r in rows["surfaces"] if r["status"] == "supported_relative_plane"}
    assert roles(a) == roles(b)
    assert b["tolerance_local_units"] == pytest.approx(5 * a["tolerance_local_units"])
    assert b["unit"] == "arbitrary_local_frame"


def test_fit_without_reserved_cells_cannot_be_promoted():
    axis = np.linspace(.01, .1, 20)
    u, v = (a.ravel() for a in np.meshgrid(axis, axis))
    result = extract_surfaces(np.c_[u, np.zeros(len(u)), v], uv=np.c_[u, v])
    assert len(result["surfaces"]) == 1
    assert result["surfaces"][0]["role"] == "plane_unclassified"
    assert result["surfaces"][0]["fit_points"] > 100
    assert result["surfaces"][0]["reserve_points"] == 0
    assert result["surfaces"][0]["status"] == "provisional_weak_reserve"


@pytest.mark.parametrize("kwargs", [
    {"uv": np.array([[.2, 0], [1.01, 0]])},
    {"up": [0, 0, 0]},
    {"view_ids": [1]},
    {"subject_mask": [True]},
])
def test_bad_provenance_shapes_are_rejected(kwargs):
    with pytest.raises(ValueError):
        extract_surfaces(np.zeros((2, 3)), **kwargs)
