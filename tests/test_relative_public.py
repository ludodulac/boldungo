import numpy as np

from scripts.audit_relative_public import _eval, ratios


def test_dimensional_ratios_ignore_global_resizing():
    a = np.array(((0.,0.),(1.,0.),(0.,2.),(2.,2.)))
    assert ratios(a,{"test":((0,1),(2,3))}) == ratios(744*a,{"test":((0,1),(2,3))})


def test_partially_visible_landmarks_cannot_vote_on_geometry():
    a = np.array(((0.,0.),(1.,0.),(0.,2.),(2.,2.)))
    b = a.copy()
    b[1] = (19.,25.)
    result = _eval(np.eye(3),b,a,{"test":((0,1),(2,3))},100,(1,))
    assert result["partially_visible_ratio_excluded"] == ["test"]
    assert result["ratio_absolute_error"] == {}
    assert result["landmark_p90_width_fraction"] == 0.
