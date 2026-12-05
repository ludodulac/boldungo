from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest

from brickhouse.stair_profile_probe import probe_access_profile, profile_mesh
from scripts.benchmark_stair_profile import captures_for, fixture


@pytest.mark.parametrize("role", ["staircase", "ramp"])
def test_locked_views_distinguish_steps_and_a_slope_from_pixels(role):
    scene = fixture()
    before = deepcopy(scene)
    report, views = probe_access_profile(scene, "stair", captures_for(scene,stairs=role=="staircase"))
    assert report["selected_role"] == role and report["status"] == "provisional"
    assert scene == before and report["audit_ok"]
    assert report["geometry_changed"] == (role == "staircase")
    assert report["views"][0]["vote"] is None
    assert [r["vote"] for r in report["views"]] == [None, role, role, None, role]
    assert sum(r["residual_pixels"][role] for r in report["views"]) < sum(
        r["residual_pixels"][next(x for x in views if x!=role)] for r in report["views"])
    assert len({v.scene_sha256 for v in views[role]})==1
    assert views["ramp"][4].image_png != views["staircase"][4].image_png
    assert profile_mesh(scene,"stair","ramp")[0][:-1] == profile_mesh(scene,"stair","staircase")[0][:-1]


def test_held_out_disagreement_vetoes_apparent_improvement():
    scene = fixture()
    caps = list(captures_for(scene))
    caps[-1] = list(captures_for(scene,stairs=False))[-1]
    report, _ = probe_access_profile(scene,"stair",caps)
    assert [r["vote"] for r in report["views"]] == [None,"staircase","staircase",None,"ramp"]
    assert report["selected_role"] is None and not report["geometry_changed"]


def test_bad_alignment_or_duplicate_view_cannot_vote():
    scene = fixture()
    caps = list(captures_for(scene))
    shifted = np.roll(caps[-1].rgb, 70, axis=1)
    report, _ = probe_access_profile(scene,"stair",[*caps[:-1],replace(caps[-1],rgb=shifted)])
    assert report["views"][-1]["common_foreground_iou"] < .90
    assert report["selected_role"] is None
    with pytest.raises(ValueError,match="unique calibrated"):
        probe_access_profile(scene,"stair",[*caps[:-1],replace(caps[0],holdout=True)])


@pytest.mark.parametrize("field,value", [("provenance","PHOTO"),("total_rise_m",1.3),
                                        ("serves","missing"),("landings",[{}])])
def test_probe_refuses_measured_or_inconsistent_flight(field,value):
    scene = fixture()
    caps = list(captures_for(scene))
    scene["stairs"][0][field] = value
    with pytest.raises(ValueError):
        probe_access_profile(scene,"stair",caps)


def test_cli_checks_captures_and_writes_two_different_3d_models(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    import json
    from brickhouse.render_inspection import _png
    from brickhouse.stair_profile_probe import main
    scene_path = tmp_path/"scene.json"
    manifest_path = tmp_path/"capture.json"
    output = tmp_path/"result"
    scene = fixture()
    scene_path.write_text(json.dumps(scene))
    manifest = []
    for c in captures_for(scene):
        name = c.camera.view_id+".png"
        (tmp_path/name).write_bytes(_png(c.rgb))
        manifest.append({"image":name,"eye":c.camera.eye,"target":c.camera.target,
                         "span":c.camera.span,"backdrop_rgb":c.backdrop_rgb,"holdout":c.holdout})
    manifest_path.write_text(json.dumps(manifest))
    monkeypatch.setattr("sys.argv",["profile",str(scene_path),"stair",str(manifest_path),"--output",str(output)])
    main()
    report = json.loads((output/"report.json").read_text())
    assert report["selected_role"]=="staircase" and report["retained_scene_findings"]
    assert report["mesh_sha256"]["staircase"]!=report["mesh_sha256"]["ramp"]
    a,b = ((output/f"candidate-{r}.obj").read_text() for r in ("staircase","ramp"))
    assert a!=b and "\no access:stair\n" in a
    assert len(list(output.glob("*.png")))==10
    assert json.loads(scene_path.read_text())==scene
