import numpy as np
import pytest

from brickhouse.spatial_terrain import GroundSample, grade_height, investigate_terrain


def samples(f, view, group, offset=0, source="synthetic"):
    return [GroundSample((x+offset, y+offset, f(x+offset, y+offset)), view,
                         source, evidence_group=group, cue_id=f"{view}-{x}-{y}")
            for x in np.linspace(-1, 1, 12) for y in np.linspace(-.8, .8, 8)]


def test_a_step_survives_a_distinct_holdout_but_not_shared_reconstruction():
    f = lambda x, y: .04*y + (.26 if x >= 0 else 0)
    fit = samples(f, "P1P2", "g1")
    independent = investigate_terrain(fit, samples(f, "P3P4", "g2", .013))
    assert independent["selected"] == "terraced"
    assert independent["status"] == "independent_relative_discontinuity_candidate"
    h = independent["hypotheses"][0]
    assert h["height_jump_relative"] == pytest.approx(.26)
    assert grade_height(h, .31, .25) == pytest.approx(.27)
    assert independent["metric_validated"] is False
    same = investigate_terrain(fit, samples(f, "P3P4", "g1", .013))
    assert same["status"] == "surface_break_unconfirmed"
    assert same["selected"] in ("plane", "level")
    assert same["independent_reserve_points"] == 0


def test_a_break_in_slope_does_not_invent_step():
    f = lambda x, y: .3*max(0., x) + .025*y
    fit = samples(f, "A", "g1")
    report = investigate_terrain(fit, samples(f, "B", "g2", .008))
    assert report["selected"] == "broken_grade"
    focused = report["hypotheses"][0]
    assert focused["cut_axis"] == 0
    assert abs(grade_height(focused, -.001, 0) - grade_height(focused, .001, 0)) < .002


def test_owner_measurements_raster_lines_and_thresholds_never_drive_ground_fit():
    f = lambda x, y: .08*x
    fit = samples(f, "A", "g1")
    extra = [GroundSample((.5, .2, -11), "A", "owner", "surface", "g1"),
             GroundSample(None, "A", "photo_multiview", "pole", "g1"),
             GroundSample((.3, .7, .8), "A", "photo_multiview", "threshold", "g1"),
             GroundSample(None, "B", "photo_multiview", "paint", "g1"),
             GroundSample(None, "B", "photo_multiview", "curb", "g1")]
    held = samples(f, "B", "g2", .009)
    plain = investigate_terrain(fit, held, up_error_deg=6)
    contextual = investigate_terrain(fit+extra, held, up_error_deg=6)
    assert plain["hypotheses"] == contextual["hypotheses"]
    assert plain["selected"] == "plane"
    assert plain["hypotheses"][0]["absolute_slope_supported"] == [False]
    assert contextual["rejected"]["owner_or_untrusted"] == 1
    assert contextual["rejected"]["context_only"] == 4


def test_holdout_from_same_camera_and_leaked_tracks_are_not_independent():
    f = lambda x, y: .1*x
    fit = samples(f, "P1+2", "g1")
    report = investigate_terrain(fit, [fit[0], GroundSample((.11, .13, 0), "P3+4",
                                 "synthetic", evidence_group="g3", cue_id=fit[1].cue_id)] +
                                 samples(f, "P1+2", "g2", .002))
    assert report["independent_reserve_points"] == 0
    assert report["rejected"]["repeated_or_leaked"] >= 2


def test_model_rejects_collinear_sample_and_rotates_camera_up_copy():
    f = lambda x, y: 0.
    aligned = samples(f, "A", "g1")
    line = [GroundSample((i, 0, 0), "P", evidence_group="g1") for i in range(10)]
    assert investigate_terrain(line, [])["status"] == "degenerate_ground_coverage"
    up = np.array([0., 0., 2.])
    report = investigate_terrain(aligned, [], up=up)
    assert report["selected"] == "level"
    assert up[2] == 2.
    assert report["hypotheses"][0]["absolute_slope_supported"] is None


def test_named_stereo_pairs_cannot_hide_overlap():
    f = lambda x, y: .2*x
    from dataclasses import replace
    fit = [replace(s, photographs=("P1", "P2")) for s in samples(f, "first", "g1")]
    held = [replace(s, photographs=("P2", "P3")) for s in samples(f, "second", "g2", .013)]
    assert investigate_terrain(fit, held)["independent_reserve_points"] == 0
    fabricated = samples(f, "other", "g3", .017)
    real_fit = [replace(s, source="photo_multiview") for s in fit]
    assert investigate_terrain(real_fit, fabricated)["independent_reserve_points"] == 0


def test_raster_curb_slant_may_be_expected_perspective_not_ground_grade():
    from brickhouse.spatial_terrain import review_raster_cue
    curb = review_raster_cue((0, 20), (50, 35), "curb", horizontal_vanishing_points=[(100, 50, 1)])
    assert curb["status"] == "compatible_with_projection"
    assert curb["grade_inferred"] is False
    paint = review_raster_cue((0, 10), (10, 0), "paint", horizontal_vanishing_points=[(1, 0, 0)])
    assert paint["status"] == "direction_requires_review" and paint["grade_inferred"] is False
    pole = review_raster_cue((25, 10), (25, 40), "pole", horizontal_vanishing_points=[(1, 0, 0)])
    assert pole["status"] == "unconstrained"


def test_raster_semantic_ground_edges_are_cues_not_heights():
    from brickhouse.spatial_terrain import classify_raster_ground_edges
    sem = np.full((120, 160), 11, np.uint8)
    sem[61:] = 6
    edges = classify_raster_ground_edges([[(20, 61), (140, 61)], [(20, 45), (140, 45)]], sem)
    assert len(edges) == 1
    assert edges[0]["role"] == "curb"
    assert edges[0]["observed_height"] is None
