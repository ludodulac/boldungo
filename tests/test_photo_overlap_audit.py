import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
from scripts.audit_photo_overlap import audit_overlap


def test_overlapping_planar_views_do_not_pass_as_3d_calibration():
    rng = np.random.default_rng(42)
    texture = rng.integers(0,256,(450,450),dtype=np.uint8)
    texture = cv2.GaussianBlur(texture,(5,5),.9)
    views = [texture]
    for deg in (10,-15):
        mat = cv2.getRotationMatrix2D((225,225),deg,1.08)
        views.append(cv2.warpAffine(texture,mat,(450,450)))
    audit = audit_overlap(views)
    assert all(p["status"]=="plane_dominated" for p in audit["pairs"])
    assert audit["camera_status"]=="not_calibrated" and audit["triplets"]==[]
    assert all(p["epipolar_inliers"]>=24 for p in audit["pairs"])


def test_no_features_or_insufficient_perspectives_does_not_invent_alignment():
    empty = np.full((300,300),127,dtype=np.uint8)
    audit = audit_overlap([empty,empty.copy(),255-empty])
    assert not audit["triplets"]
    assert all(p["status"]=="insufficient_support" and p["epipolar_inliers"]==0 for p in audit["pairs"])
    with pytest.raises(ValueError):
        audit_overlap([empty,empty])
