from math import isclose

import numpy as np
import pytest

from scripts.benchmark_surface_timber import (
    Corridor, Trace, _link, _trial_shapes, angle_delta, conditional_calibration,
    held_face_check, line_intersection, trace_corridor,
)


def test_trace_groups_coherent_fragments_without_merging_parallel_edges():
    segments = np.array([[[0,0],[22,0]],[[26,0],[51,0]],[[7,4],[33,4]],[[6,-3],[6,4]]],float)
    t = trace_corridor(segments, Corridor((0,0),(50,0),5.,12.))
    assert t.fragments == 2
    assert t.coverage > .85
    assert t.a[1] == t.b[1] == 0
    assert trace_corridor(segments, Corridor((0,50),(50,50),2.,12.)) is None


def tr(a,b):
    return Trace(a,b,1.,1)


def test_two_direction_return_predicts_held_band_distinct_from_front():
    f1 = tr((0,10),(40,10))
    f2 = tr((0,20),(40,20))
    f3 = tr((0,30),(40,30))
    r1 = tr((40,10),(70,30))
    r2 = tr((40,20),(70,35))
    r3 = tr((40,30),(70,40))
    traces = dict(guard_front=f1,guard_return=r1,fascia_front=f2,fascia_return=r2,
                  underside_front=f3,underside_return=r3)
    result = held_face_check(traces)
    assert np.allclose(result["return_vanishing_point_xy"],(100,50))
    assert result["errors"]["separate_return_deg"] < 1e-5
    assert result["errors"]["straight_front_deg"] > 15
    assert not result["plan_angle_recovered"]
    assert held_face_check({}) == {"state":"insufficient_visible_bands"}


def test_parallel_and_extrapolated_contacts_not_silently_accepted():
    a, b = tr((0.,0.),(1.,0.)), tr((0.,1.),(1.,1.))
    assert line_intersection(a,b) is None
    assert _link(a,None,max_extrapolation_px=2)["state"] == "unknown"
    far = tr((4.,0.),(4.,1.))
    found = _link(a,far,max_extrapolation_px=2)
    assert found["state"] == "unresolved_extension"
    assert found["max_segment_extension_px"] == 3


def test_conditional_vps_admit_right_angle_without_certifying_it():
    r = conditional_calibration((-150,49.5),(149,49.5),100,100)
    assert 60 < r["orthogonal_if_focal_px"] < 164
    assert r["conditional_acute_direction_angle_deg"][1] == 90
    assert r["conditional_acute_direction_angle_deg"][0] < 80
    assert not r["calibrated"]
    with pytest.raises(ValueError):
        angle_delta((0,0),(1,3))


def test_trials_change_the_end_not_the_projected_post_fraction_prior():
    rows, meshes = _trial_shapes()
    assert len({v["scene_sha256"] for v in rows.values()}) == len(meshes) == 3
    assert all(isclose(v["same_projected_post_fraction_prior"],.72) for v in rows.values())
    assert rows["right_angle"]["acute_plan_angle_vs_front_deg"] == 90
    assert rows["oblique_wide"]["acute_plan_angle_vs_front_deg"] < rows["oblique_mild"]["acute_plan_angle_vs_front_deg"]
    assert all(v["inspection"]["vertical_support_state"] == "contact_candidate" for v in rows.values())
