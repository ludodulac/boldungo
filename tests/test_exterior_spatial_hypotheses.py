import copy
from dataclasses import replace
import hashlib
import json

import pytest

from brickhouse.render_inspection import Camera, MeshObject, inspect_views, render_views
from brickhouse.scene.exterior_spatial_hypotheses import build_exterior
from scripts.benchmark_exterior_spatial import IDS,VARIANTS,experiment,read_scene


def test_pinhole_exposes_depth_that_orthographic_masks():
    a=MeshObject("near",(((0,-.7,-.6),(0,.7,-.6),(0,0,.7)),))
    b=replace(a,object_id="far",triangles=tuple(tuple((p[0]+4,*p[1:]) for p in t) for t in a.triangles))
    camera=Camera("fixed",(-6,0,0),(0,0,0),4,focal_px=240)
    first,=render_views([a],[camera],width=200,height=160)
    far,=render_views([b],[camera],width=200,height=160)
    assert first.object_pixels[0].visible_pixels>far.object_pixels[0].visible_pixels
    assert inspect_views([a],[camera],[first],width=200,height=160)["render_consistent"]
    orth=replace(camera,focal_px=None)
    an,=render_views([a],[orth],width=200,height=160)
    bn,=render_views([b],[orth],width=200,height=160)
    assert an.object_pixels[0].bounds_px==bn.object_pixels[0].bounds_px


def test_source_untouched_and_portal_probe_vetoes_solid_block():
    scene,_=read_scene()
    before=copy.deepcopy(scene)
    results=[build_exterior(scene,IDS,v) for v in VARIANTS]
    assert scene==before
    simple,corrected,a,b,blocked=[x[2] for x in results]
    assert simple["landing_stair_step_m"]==pytest.approx(.18)
    assert corrected["landing_stair_step_m"]==pytest.approx(0.)
    assert a["terminal_width_coverage_fraction"]==pytest.approx(.7)
    assert b["terminal_width_coverage_fraction"]==pytest.approx(1.)
    assert a["passage_probe_blocked"]==0 and blocked["passage_probe_blocked"]==9
    assert not any(v[2]["structural_certification"] for v in results)


def test_real_house_camera_and_saved_render_evidence(tmp_path):
    pytest.importorskip("cv2")
    out=experiment(tmp_path)
    assert not out["accepted_as_model_fact"]
    assert out["independent_photo_checks"]["allow_geometry_promotion"] is False
    rows=out["independent_photo_checks"]["photos"]
    assert len(rows)==6 and {x["status"] for x in rows}=={"rejected_pose"}
    assert all(x["independent_eave_px"] > x["training_window_rms_px"]*10 for x in rows)
    for result in out["variants"].values():
        assert result["render_consistent"]
    assert (tmp_path/"steps-support-a.obj").stat().st_size>10000
    assert hashlib.sha256((tmp_path/"steps-support-a-passage-oblique.png").read_bytes()).hexdigest()==out[
        "variants"]["steps-support-a"]["image_sha256"]["passage-oblique"]
