import numpy as np
import pytest

from scripts.audit_public_masonry_modules import held_profile, opening_cue, repeated_rows


def test_profile_uses_three_reserved_marks_and_detects_curvature_when_present():
    x=np.arange(7,dtype=float)
    a=held_profile(np.c_[x,x*x])
    assert a["reserved_marks"] == 3 and a["fit_marks"] == 4
    assert a["quadratic_reserved_median_px"] < 1e-10
    assert a["line_reserved_median_px"] > .5
    with pytest.raises(ValueError):
        held_profile(np.c_[x*0,x])


def test_row_screen_does_not_count_blank_or_single_lane_contrast():
    a=np.full((30,18),10.)
    a[5:15,:6]=220
    assert repeated_rows(a)==[]
    a[17:25,:]=110
    assert repeated_rows(a)==[16,24]


def test_dark_patch_never_certifies_the_opening():
    blank=np.full((600,800),100.)
    blank[400:505,460:537]=2
    measures=opening_cue(blank,1)
    assert measures["opening_lower_median"]==2
    assert measures["left_jamb_median"]==100
    assert not measures["through_depth_confirmed_by_photometry"]
