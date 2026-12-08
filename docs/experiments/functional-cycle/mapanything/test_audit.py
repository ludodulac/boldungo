import numpy as np
from PIL import Image

from audit_apache import external, raster_warp


def test_raster_pixel_centres():
    mat = raster_warp((100, 40), (10, 4, 60, 24))
    assert np.allclose(mat @ np.array((0, 0, 1)), (9.75, 3.75, 1))
    assert np.allclose(mat @ np.array((99, 39, 1)), (59.25, 23.25, 1))


def test_external_calibration_does_not_hide_wrong_direction(tmp_path):
    k = np.array([[80., 0, 50.], [0,80.,50.], [0,0,1.]])
    extr = np.stack((np.c_[np.eye(3), np.zeros(3)], np.c_[np.eye(3),[-1.,0,0]]))
    files = []
    projections = []
    for i, t in enumerate(extr):
        f = tmp_path / f"{i}.png"
        Image.new("RGB",(100,100)).save(f)
        p = tmp_path / f"{i}.P"
        np.savetxt(p,k@t)
        files.append(f); projections.append(p)
    a = np.array([(u,v) for u in range(25,85,5) for v in range(20,90,5)],dtype=float)
    b = a - [16,0]
    z = {"k":np.stack((k,k)), "rt":extr.copy(), "masks":[[0,0,100,100]]*2, "depth":np.full((2,100,100),5.)}
    good=external(z,files,projections,a,b,100)
    assert good["depth_check_samples"]>40
    assert good["matches_against_external_cameras"]==len(a)
    assert good["baseline_direction_error_deg"]<1e-4
    assert max(good["depth_check_relative_error_pct"])<1e-4
    z["rt"][1,:,3]=[0,-1.,0]
    bad=external(z,files,projections,a,b,100)
    assert bad["baseline_direction_error_deg"]>89.9
    assert bad["rgb_on_external_matches"]["depth_median_px"]>22
