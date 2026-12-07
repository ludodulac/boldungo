import numpy as np
import pytest

from brickhouse.vision.frozen_camera import error_summary, fit_camera_profile, image_line_candidates, look_at


def test_project_blender_world_convention():
    c = look_at((0,-4,1), (0,0,1), 300., (400,600))
    q, d = c.project(((0,0,1),(1,0,2)))
    np.testing.assert_allclose(q, ((200,300),(275,225)))
    np.testing.assert_allclose(d, [4.,4.])


def test_refine_camera_on_frozen_host_and_check_off_plane():
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    c = look_at((-3,-7,2), (0,0,1.3), 480., (500,700))
    host = np.asarray([(-1,0,0), (1,0,0), (1,0,3), (-1,0,3), (0,0,1), (.5,0,1.6)])
    untouched = host.copy()
    fit, metrics = fit_camera_profile(host, c.project(host)[0], groups=["wall"]*4+["window"]*2,
                                     image_size=c.image_size, focal_px_options=[420,480,600])[0]
    assert fit.focal_px == 480
    assert metrics["rms_px"] < .001
    np.testing.assert_array_equal(host, untouched)
    hold = [(-.3,-1,2),(.7,-.9,.4)]
    assert error_summary(fit, hold, c.project(hold)[0])["rms_px"] < .001


def test_image_candidates_are_proposals_on_synthetic_eave():
    cv = pytest.importorskip("cv2")
    im = np.full((240,320,3), (175,200,236), dtype=np.uint8)
    cv.fillConvexPoly(im,np.array([[35,70],[285,110],[285,238],[35,238]],np.int32),(80,70,62))
    p = image_line_candidates(im)
    assert p["apparent_eaves"]
    er = np.asarray(p["apparent_eaves"][0]["endpoints"])
    assert np.abs(np.diff(er[:,0]))[0] > 200
    assert p["uprights"]
    assert p["roi_scope"] == "whole_image"


def test_reject_collinear_anchors():
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    with pytest.raises(ValueError):
        fit_camera_profile([(i,0,0) for i in range(4)], [(i,0) for i in range(4)],
            groups=["roof"]*4, image_size=(400,600), focal_px_options=[300])


def test_side_constraint_and_orthogonal_vanishing_direction():
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    c = look_at((-3,-7,2), (0,0,1.3), 480., (500,700))
    host = [(-1,0,0), (1,0,0), (1,0,3), (-1,0,3), (0,0,1), (.5,0,1.6)]
    segments=[((0,0,1),c.project([(x,0,.2),(x,0,2.4)])[0]) for x in [-1,1]]
    fit, metrics=fit_camera_profile(host,c.project(host)[0],groups=["roof","roof","roof","roof","window","window"],
                                   image_size=c.image_size,focal_px_options=[480],initial=c,
                                   center_bounds=((-20,-20,0),(-1,-1,5)),axis_lines=segments)[0]
    assert fit.center[0] < -1
    assert metrics["rms_px"] < .001


def test_reject_invalid_bounds_and_direction():
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    xyz=[(-1,0,0), (1,0,0), (1,0,3), (-1,0,3)]
    kw=dict(groups=["wall"]*4,image_size=(500,700),focal_px_options=[480])
    with pytest.raises(ValueError):
        fit_camera_profile(xyz,[(0,0)]*4,**kw,center_bounds=((2,0,0),(1,3,4)))
    with pytest.raises(ValueError):
        fit_camera_profile(xyz,[(0,0)]*4,**kw,axis_lines=[((0,0,0),[(0,0),(1,1)])])
