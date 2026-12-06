"""Street appearance is reproducible and is deliberately not metric."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest


spec = importlib.util.spec_from_file_location(
    "investigate_street_photo", Path(__file__).resolve().parents[2] / "scripts/investigate_street_photo.py"
)
street = importlib.util.module_from_spec(spec)
spec.loader.exec_module(street)


def test_track_recovers_shifted_clean_colour_edge_and_resists_blank_input():
    y, x = np.indices((150, 200))
    signal = np.repeat(np.where(y[..., None] > 28 + x[..., None] * .28, 57, 91), 3, axis=2)
    result = street.edge_track(signal, ((23, 38), (166, 78)))
    assert result["locally_supported"]
    assert result["screen_angle_deg"] == pytest.approx(15.64, abs=1.)
    assert result["holdout_median_residual_px"] <= 1.
    assert result["median_normal_jump_rgb"] == [-34., -34., -34.]
    assert not street.edge_track(np.full_like(signal, 91), ((23, 38), (166, 78)))["locally_supported"]


def test_segments_union_does_not_double_count_support_or_include_crossings():
    segments = [((0, 0), (25, 0)), ((20, 0), (65, 0)), ((55, 0), (64, 15))]
    annotated_line = ((10, 0), (110, 0))
    assert street.supporting_segments(segments, annotated_line) == {
        "segment_count": 2, "covered_fraction_union": .55
    }


def test_real_street_views_keep_visible_cues_separate_from_metric_unknowns():
    pytest.importorskip("cv2")
    result = street.run()
    one, two = result["views"]["1"]["tracks"], result["views"]["2"]["tracks"]
    assert one["base_paint"]["locally_supported"]
    assert np.linalg.norm(one["base_paint"]["median_normal_jump_rgb"]) > 25
    assert np.linalg.norm(two["base_paint"]["median_normal_jump_rgb"]) < 20
    assert one["curb"]["screen_angle_deg"] < -10 and two["curb"]["screen_angle_deg"] < -10
    assert two["side_roof_eave"]["screen_angle_deg"] > 30
    pole = result["views"]["2"]["pole"]
    assert pole["tip_visible"] and not pole["ground_contact_confirmed"]
    assert pole["visible_axis_span_px"] > 900 and pole["metric_height_m"] is None
    assert result["facade_band_corner_continuity"].startswith("unverified")
    assert result["street_grade_pct"] is result["terrace_height_m"] is None
    assert not result["terrain_geometry_promoted"]
