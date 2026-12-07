from dataclasses import replace

import pytest

from brickhouse.vision.architectural_join import CellBox
from brickhouse.vision.solid_void import Mouth
from brickhouse.vision.volume_evidence import RayEvidence, ViewEvidence, classify_volume


M = Mouth(0,0.,1,(-.7,.7),(.1,2.1))
P, Q = (1,-.28,0), (1,.25,0)


def observation(view, kind, direction=None, clear=None, stop=None, group=None, certainty="observed", tied=True):
    return ViewEvidence(view,group or view,kind,certainty,tied,direction,clear,stop)


def test_darkness_and_unassigned_features_never_vote_as_aperture():
    report=classify_volume(M,1.,views=[observation("a","dark_patch",P,1.),
        observation("b","mouth",Q,1.,tied=False), observation("c","clear",Q,1.,certainty="assumed")])
    assert report["classification"]=="unknown"
    assert report["depth_check"]["proven_lower_bound"] is None
    assert report["nonvoting_dark_views"]==["a"]


def test_separated_camera_views_of_backing_confirm_only_sampled_niche():
    rows=[observation("a","back_surface",P,.35,(.35,.42)),
          observation("b","back_surface",Q,.38,(.38,.43))]
    report=classify_volume(M,1.,views=rows)
    assert report["classification"]=="niche"
    assert report["depth_check"]["depth_interval"]==(.38,.42)


def test_alternate_crop_and_near_duplicate_angle_do_not_confirm_depth():
    q=observation("second-crop","back_surface",Q,.39,(.39,.43),group="g")
    p=observation("a","back_surface",P,.37,(.37,.42),group="g")
    report=classify_volume(M,1.,views=[p,q])
    assert report["classification"]=="aperture_evidenced"
    assert report["depth_check"]["depth_interval"] is None
    b=observation("other","back_surface",P,.39,(.39,.43))
    assert classify_volume(M,1.,views=[p,b])["classification"]=="aperture_evidenced"


def test_foreground_is_occlusion_not_solid():
    ray=RayEvidence("a","a",(-2,0,1),(1,0,0),(1.2,1.3),"observed",True)
    result=classify_volume(M,1., rays=[ray])
    assert result["classification"]=="occluded"
    assert result["depth_check"]["proven_lower_bound"] is None


def test_ray_side_exit_does_not_confirm_a_through_passage():
    ray=RayEvidence("a","a",(-2,-.4,1),(1,.45,0),None,"observed",True,
                    surface="exit",visible_until=9)
    result=classify_volume(M,1.,rays=[ray])
    assert result["classification"]=="aperture_evidenced"
    assert result["depth_check"]["proven_lower_bound"]==pytest.approx(4/9)


def test_no_hit_is_unknown_without_a_positive_free_space_witness():
    ray=RayEvidence("a","a",(-2,0,1),(1,0,0),None,"observed",True)
    assert classify_volume(M,1.,rays=[ray])["classification"]=="unknown"


def test_actual_first_hit_identifies_sample_clearance_even_without_back_wall_role():
    ray=RayEvidence("a","a",(-2,0,1),(1,0,0),(2.3,2.38),"observed",True)
    result=classify_volume(M,1.,rays=[ray])
    assert result["classification"]=="aperture_evidenced"
    assert result["depth_check"]["proven_lower_bound"]==pytest.approx(.3)
    assert result["depth_check"]["depth_interval"] is None


def test_passage_needs_distinct_verified_exits_and_does_not_certify_route():
    rows=[observation("a","exit",P,1.),observation("b","exit",Q,1.)]
    report=classify_volume(M,1.,views=rows)
    assert report["classification"]=="passage_candidate"
    assert report["depth_check"]["photo_depth"]=="exit_observed_route_unverified"
    assert classify_volume(M,1.,views=rows[:1])["classification"]=="aperture_evidenced"


def test_solid_and_orientation_are_not_merely_single_view_labels():
    for kind,expected in [("front_surface","solid_surface_evidenced"),
                          ("direction_change","orientation_change_candidate")]:
        rows=[observation("a",kind,P),observation("b",kind,Q)]
        if kind=="direction_change":
            rows=[replace(w, normal_pair=((1,0,0),(0,1,0))) for w in rows]
        assert classify_volume(M,1.,views=rows)["classification"]==expected
        assert classify_volume(M,1.,views=rows[:1])["classification"]=="unknown"


def test_conflicting_surfaces_and_clear_path_never_resolve_by_majority():
    rows=[observation("a","front_surface",P),observation("b","front_surface",Q),
          observation("c","mouth",(1,0,0),.3)]
    report=classify_volume(M,1.,views=rows,masonry=[CellBox((.1,-.2,.2),(.2,.2,1.))])
    assert report["classification"]=="conflicting_evidence"
    assert report["depth_check"]["masonry_intrusions"]==[0]


def test_bearings_optional_only_with_externally_verified_independence():
    a=ViewEvidence("a","a","direction_change","observed",True,independence="verified")
    b=ViewEvidence("b","b","direction_change","observed",True,independence="verified")
    assert classify_volume(M,1.,views=[a,b])["classification"]=="orientation_change_candidate"


def test_orientation_labels_do_not_prove_a_turn_with_parallel_planes():
    a=replace(observation("a","direction_change",P),normal_pair=((1,0,0),(-1,0,0)))
    b=observation("b","direction_change",Q)
    r=classify_volume(M,1.,views=[a,b])
    assert r["classification"]=="unknown"
    assert r["alternatives"]["change_of_orientation"]=="competing"
