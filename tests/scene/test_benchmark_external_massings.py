"""Small checks for the optional calibrated public benchmark's metrics."""
from pathlib import Path
import runpy

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("scipy")
pytest.importorskip("PIL")
MODULE = runpy.run_path(str(Path(__file__).resolve().parents[2]/"scripts/benchmark_external_massings.py"))


def test_projection_and_stereo_fit_explicit_heldout_coordinates():
    # 3D reference is used only to audit this mathematical fixture.
    intrinsic = np.diag((80., 80., 1.))
    points = np.column_stack((np.linspace(-2,2,12), np.linspace(2,-2,12),
                              np.linspace(8,10,12)))
    descriptors = np.eye(len(points),dtype=np.float32)
    frames = []
    for eye in (np.zeros(3), np.array([4.,0.,0.])):
        p = intrinsic @ np.column_stack((np.eye(3),-eye))
        pixels,depth=MODULE["project"](p,points)
        assert np.all(depth>0)
        frames.append({"p":p,"eye":eye,"positions":pixels,"desc":descriptors})
    fitted,errors=MODULE["triangulate"](*frames)
    assert fitted == pytest.approx(points)
    assert max(errors)<1e-10


def test_convex_completion_and_interior_plane_score():
    points=np.array([[x,y,z] for x in (-1.,0.,1.) for y in (-2.,0.,2.) for z in (-3.,0.,3.)])
    variants,_,scale=MODULE["fit_closed"](points,np.array([0.,0.,1.]),np.array([1.,0.,0.]),
                                         np.array([[0.,-8.,1.],[1.,-9.,1.]]))
    _,hull=variants["box"]
    sample=np.array([[1.,0.,0.],[0.,0.,0.],[5.,0.,0.]])
    report=MODULE["score_surface"](hull,sample,scale)
    assert report["near_surface_at_2pct_diag"] == pytest.approx(1/3)
    assert report["median_abs_plane_residual_diag"] == pytest.approx(1/scale)
    assert report["points_outside"] == 1
