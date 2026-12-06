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


def test_unseeded_discovery_on_all_five_pinned_photographs(monkeypatch):
    pytest.importorskip("cv2")
    # The automatic path must not use a reviewed starting point, even when
    # those points are available in the module.
    monkeypatch.setattr(street, "TRACKS", None)
    monkeypatch.setattr(street, "POLE", None)
    result = street.run_automatic()
    assert set(result["views"]) == set("12345")
    assert result["signal_views"]["utility_pole"]["repeated_internal_contrast"] == ["2"]
    assert result["signal_views"]["construction"]["repeated_pickets_below_edge"] == ["3"]
    pole = result["views"]["2"]["candidates"]["parallel_pairs"]["utility_pole_or_pipe"]
    section = next(p for p in pole if (p["crossbar_probe"] or {}).get("repeat_candidate"))
    assert section["overlap_px"] > 350
    assert not section["crossbar_probe"]["constant_image_period"]["repeat_candidate"]
    assert section["crossbar_probe"]["width_scaled_period"]["holdout_correlation"] > .35
    terrace = result["views"]["3"]["candidates"]["structure_edge"]
    top = next(t for t in terrace if (t.get("picket_probe") or {}).get("picket_candidate"))
    assert np.mean(np.asarray(top["endpoint_fit_px"])[:, 1]) == pytest.approx(338, abs=20)
    assert "metric_depth_relation" not in result["observations"]["utility_pole"]
    assert "same_metric_plane" not in result["observations"]["curb"]


def test_picket_probe_requires_repeat_below_edge_and_tests_other_strip():
    pytest.importorskip("cv2")
    y, x = np.indices((280, 420))
    # Spacing and composition are not copied from the user's house.
    below = (100 < y) & (y < 160)
    periodic = 58 * (x % 18 <= 6)
    gray = (175 - np.where(below, periodic, 0)).astype(np.uint8)
    edge = ((45, 99), (370, 99))
    observed = street.rail_picket_probe(gray, edge)
    assert observed["picket_candidate"]
    assert observed["period_px"] == pytest.approx(18, abs=1.)
    # Same periodic texture on the nearby comparator: ambiguous cladding rather
    # than a hit. Do not rank it as a stronger rail just because contrast grew.
    repetitive_background = (175 - periodic).astype(np.uint8)
    check = street.rail_picket_probe(repetitive_background, edge)
    assert check is not None and not check["picket_candidate"]


def test_blank_frame_does_not_invent_linear_cues():
    pytest.importorskip("cv2")
    blank = np.full((300, 240, 3), 91, dtype=np.uint8)
    cues = street.detect_exterior_cues(blank)
    assert all(not items for name, items in cues.items() if name != "parallel_pairs")
    assert all(not items for items in cues["parallel_pairs"].values())
