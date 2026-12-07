"""Contract tests for the manually reviewed public transfer experiment."""
import numpy as np
import pytest

from scripts.audit_public_assembly import classify, fit_arch


def test_darkness_and_no_structure_cannot_prove_opening():
    assert classify(near_envelope=False, side_recedes=False, background_distinct=True,
                    separate_scene_witness=False) == 'unresolved'


def test_occlusion_removes_far_claim_without_destroying_near_claim():
    conditions = dict(near_envelope=True, side_recedes=True, separate_scene_witness=True)
    assert classify(**conditions, background_distinct=True) == 'continued_void_supported_size_unknown'
    assert classify(**conditions, background_distinct=False) == 'near_void_supported_far_end_unknown'


def test_arch_comparison_uses_reserved_points_and_handles_flat_returns():
    x = np.arange(9)
    y = (x - 4) ** 2
    assert fit_arch(np.c_[x,y])['arch_held_median_px'] < 1e-10
    assert fit_arch(np.c_[x, x])['straight_held_median_px'] < 1e-10
    with pytest.raises(ValueError):
        fit_arch(np.c_[x[:5], y[:5]])
