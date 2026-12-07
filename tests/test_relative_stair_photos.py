import numpy as np
import pytest

from scripts.audit_relative_stair_photos import angular_distance, assess_view, foot_bands


def test_projected_angle_is_undirected():
    assert angular_distance(179, 1) == 2
    assert angular_distance(43., -36.5) == pytest.approx(79.5)


def test_absent_edge_cannot_derive_angle_from_corridor_seed():
    image=np.full((120,120,3),112,np.uint8)
    result=assess_view(image,{"lower_near":((18,27),(99,89)),
                              "upper_apparent":((20,85),(94,25))})
    assert result["lower_to_upper_screen_angle_gap_deg"] is None
    assert result["edge_tracks"]["lower_near"]["angle_median_deg"] is None


def test_alternating_pixel_holdout_and_lsd_recover_a_real_edge():
    yy,xx=np.indices((120,120))
    grey=np.where(yy>.8*xx+20,50,203).astype(np.uint8)
    image=np.stack((grey,grey,grey),axis=-1)
    result=assess_view(image,{"lower_near":((18,34),(92,94))})
    it=result["edge_tracks"]["lower_near"]
    assert it["stable"]
    assert it["angle_median_deg"] == pytest.approx(38.66,abs=1.5)


def test_foot_band_helper_clusters_nearly_equal_heights():
    lines=np.asarray([[(2,5),(21,6)],[(3,6),(20,6)],[(2,12),(21,13)],[(30,18),(41,18)]])
    assert foot_bands(lines,(0,0,24,24)) == 2
