"""Small regressions complement (but do not stand in for) actual pretrained runs."""
from pathlib import Path

import numpy as np
import pytest


def test_photo_alternative_changes_only_upper_flight_and_closes_modeled_contact():
    from scripts.benchmark_learned_architecture import build
    from scripts.benchmark_independent_house import PHOTOS, component_audit

    previous, current, old_report, new_report = build(PHOTOS)
    r = [component_audit(m,h["geometry"]["stair"]["flight_points"][-1])["relations"]
         for m,h in ((previous,old_report),(current,new_report))]
    key = "arrival_outer_edges_to_landing"
    assert r[0][key]["status"] == "mismatch_at_samples"
    assert r[1][key]["status"] == "coincident_at_samples"
    assert len(r[1][key]["samples"]) == 2
    for other in r[0].keys()-{key}:
        assert r[0][other] == r[1][other]
    assert new_report["metric_validated"] is False
    assert new_report["owner_measurements_used"] == 0


def test_miter_rejects_bad_landing():
    from scripts.reconstruct_constructive_house import _flight

    with pytest.raises(ValueError,match="inside"):
        _flight([],"example",(0.,1.,0.),(.3,0.,.4),.2,5,terminal_face=(1,.29,.31))
    with pytest.raises(ValueError,match="parallel"):
        _flight([],"example",(0.,1.,0.),(.3,1.,.4),.2,5,terminal_face=(1,-1,1))


def test_dust_cell_gate_rejects_disjoint_and_local_only_points():
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    from scripts.audit_dust3r_cpu import challenge, closed_tracks, mutual_directions

    invalid = np.zeros((80,2))
    info, edge = challenge(invalid,invalid,(240,240),(240,240))
    assert info["status"] == "insufficient_spatial_support"
    assert not len(edge[0])
    x = np.array([[10.,10.],[20.,20.],[30.,30.]])
    assert len(mutual_directions(x,x+20,x+10,x+20)[0]) == 0
    assert len(mutual_directions(x,x+20,x,x+20)[0]) == 3
    assert closed_tracks({(0,1):(x,x+5),(1,2):(x+5,x+9),(0,2):(x,x+9)},3)[0]["closed_8px_patches"] == 3
    assert closed_tracks({(0,1):(x,x+5),(1,2):(x+5,x+9),(0,2):(x,x+90)},3)[0]["closed_8px_patches"] == 0


def test_preprocessing_keeps_landscape_and_portrait(tmp_path:Path):
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    from PIL import Image
    from scripts.audit_dust3r_cpu import read_frame

    p = tmp_path/"portrait.png"
    Image.new("RGB",(303,983),(18,45,139)).save(p)
    image = read_frame(p)
    assert image.shape == (224,64,3)
    assert image[0,0].tolist()==[18,45,139]


def test_shared_images_do_not_certify_an_architectural_component():
    from brickhouse.scene.learned_guidance import PhotoInquiry, ViewOverlap, prioritize_inquiries

    deck = PhotoInquiry("deck",(1,3,5),"Are these fascia profiles on the same plane?")
    r = prioritize_inquiries([deck],[ViewOverlap("one",1,3,True),ViewOverlap("two",1,3,True),
                                    ViewOverlap("one",3,5,False),ViewOverlap("two",1,5,True)])[0]
    assert len(r["candidate_pairs"]) == 2
    assert len(r["candidate_pairs"][0]["supporting_methods"]) == 2
    assert not r["geometry_update_authorized"]
    assert not r["independent_metric_support"]


def test_joint_contact_without_access_fails_independent_clearance_probe():
    from scripts.benchmark_learned_architecture import build, open_access, probe_access
    from scripts.benchmark_independent_house import PHOTOS

    old, seam, first, second = build(PHOTOS)
    candidate, third = open_access(PHOTOS,seam)
    probes = [probe_access(mesh,r["geometry"]["stair"]["flight_points"][-1])
              for mesh,r in ((old,first),(seam,second),(candidate,third))]
    assert [r["blocked"] for r in probes] == [25,25,0]
    assert all(r["below_deck_lintel_retained"] for r in probes)


def test_vggt_local_control_can_only_seed_an_attempt():
    from scripts.reconcile_learned_overlap import reconcile

    candidate = {"neither_model_used_audit_features":True,"fixed_reference_matches":22,
                 "occupied_cells":[6,6],"scores":{
                     "baseline":{"depth_median_pct_raster":9.4},
                     "pair_only":{"depth_median_pct_raster":.52}}}
    got = reconcile(None,None,{},candidate)
    assert got["vggt_local_depth_seed"]["merge_into_scene"] is False
    assert got["vggt_local_depth_seed"]["views"] == [4,5]
    candidate["fixed_reference_matches"]=5
    assert reconcile(None,None,{},candidate)["vggt_local_depth_seed"] is None
