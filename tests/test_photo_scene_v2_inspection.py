from copy import deepcopy

import pytest

from brickhouse.photo_scene_v2_inspection import Finding, inspect_photo_scene
from brickhouse.photo_scene_v2_loop import run_inspection_loop


def build(width=6, depth=8, side="FRONT"):
    """Synthetic rectangular house; no dimensions from the real benchmark."""
    f_width=width if side in {"FRONT","BACK"} else depth
    return {
        "schema_version":"boldungo.scene.v2","units":"meters",
        "building":{"footprint":{"width_m":width,"depth_m":depth},
                    "levels":[{"level_id":"L","floor_z_m":0,"height_m":3}],
                    "roof":{"type":"GABLE","ridge_direction":"X","pitch_deg":45}},
        "facades":[{"facade_id":"wall","side":side,"width_m":f_width,"ground_z_m":0,
                    "openings":[{"opening_id":"door","level_id":"L","type":"DOOR",
                                 "x_m":1,"width_m":1,"height_m":2,"sill_above_floor_m":1}]}],
        "platforms":[{"platform_id":"deck","attached_facade":"wall","top_z_m":1,"thickness_m":0.2,
                      "footprint":{"x_min_m":0,"x_max_m":3,"y_min_m":-2,"y_max_m":0},
                      "supports":[{"x_m":0.5,"y_m":-1.8}],"access_refs":["stair"]}],
        "stairs":[{"stair_id":"stair","attached_facade":"wall","from_z_m":0,"to_z_m":1,
                   "total_rise_m":1,"step_rise_m":0.2,"step_run_m":0.2,"width_m":0.9,
                   "serves":"deck","provenance":"INFERRED",
                   "flights":[{"steps":5,"direction":"+y","start_x_m":1,"start_y_m":-3}]}],
    }


def codes(scene, manifest=None):
    return {f.code for f in inspect_photo_scene(scene,manifest).findings}


def test_missing_support_is_not_certification():
    report=inspect_photo_scene(build())
    assert report.geometry_status=="unresolved"
    assert report.as_dict()["photographic_status"]=="not_certified"
    assert "SUPPORT_NOT_VERIFIABLE" in {i.code for i in report.findings}


def test_detects_detached_platform_and_geometric_collisions():
    s=build()
    slab=s["platforms"][0]
    slab["footprint"]["y_max_m"]=-0.5
    slab["supports"]=[]
    b=deepcopy(slab)
    b["platform_id"]="overlap"
    s["platforms"].append(b)
    op=deepcopy(s["facades"][0]["openings"][0])
    op["opening_id"]="overlapping-door"
    s["facades"][0]["openings"].append(op)
    assert {"PLATFORM_WALL_GAP","FLOATING_PLATFORM","PLATFORM_COLLISION","OPENING_COLLISION"}<=codes(s)


def test_landing_must_touch_both_flights_in_3d():
    s=build()
    stair=s["stairs"][0]
    stair["flights"]=[{"steps":2,"direction":"+y","start_x_m":1,"start_y_m":-3},
                      {"steps":3,"direction":"+x","start_x_m":2,"start_y_m":-2}]
    stair["landings"]=[{"x_min_m":3,"x_max_m":4,"y_min_m":-4,"y_max_m":-3,"z_m":0.4}]
    assert "STAIR_JOINT_GAP" in codes(s)
    stair["landings"]=[{"x_min_m":0.8,"x_max_m":2.2,"y_min_m":-2.7,"y_max_m":-1.9,"z_m":0.4}]
    assert "STAIR_JOINT_GAP" not in codes(s)
    stair["landings"][0]["z_m"]=0.7
    assert "STAIR_JOINT_GAP" in codes(s)


def test_target_is_checked_horizontally_and_vertically_from_exterior():
    s=build(6,8,"BACK")
    stair=s["stairs"][0]
    stair["serves"]="door"
    stair["flights"][0].update(direction="-y",start_y_m=9,start_x_m=4.5)
    assert "STAIR_THRESHOLD_GAP" not in codes(s)
    stair["flights"][0]["start_x_m"]=1.5
    assert "STAIR_THRESHOLD_GAP" in codes(s)


def test_gable_requires_independent_evidence_and_respects_ridge():
    s=build()
    obs={"gable_profiles":[{"side":"FRONT","provenance":"GIVEN","ridge_z_m":7},
                            {"side":"LEFT","provenance":"GIVEN","ridge_z_m":7.8}]}
    assert {"GABLE_WRONG_SIDE","GABLE_ROOF_MISMATCH","GABLE_EVIDENCE_INCOMPLETE"}<=codes(s,obs)
    obs["gable_profiles"]=[{"side":side,"provenance":"GIVEN","ridge_z_m":7} for side in ["LEFT","RIGHT"]]
    assert not codes(s,obs) & {"GABLE_WRONG_SIDE","GABLE_ROOF_MISMATCH","GABLE_EVIDENCE_INCOMPLETE"}


@pytest.mark.parametrize("shape",[None,{"building":[]},{"facades":[{"facade_id":[]}]}])
def test_bad_structure_has_a_diagnostic_instead_of_crash(shape):
    assert "INVALID_STRUCTURE" in codes(shape)


@pytest.mark.parametrize("width,depth,level,steps",[(6,8,1,5),(11,4,1.8,9),(3.8,12,2.4,12)])
def test_loop_improves_three_distinct_buildings_without_mutating_known_geometry(width,depth,level,steps):
    s=build(width,depth)
    s["stairs"][0].update(to_z_m=level,total_rise_m=level+0.38,flights=[
        {"steps":steps,"direction":"+y","start_x_m":1,"start_y_m":-2-steps*0.2}])
    s["platforms"][0]["top_z_m"]=level
    original=deepcopy(s)
    r=run_inspection_loop(s,{"derived_fields":{"stair":["total_rise_m"]}})
    assert r["report"]["iterations"][0]["accepted"]
    assert s==original
    s["stairs"][0]["total_rise_m"]=level
    assert r["scene"]==s
    assert "STAIR_RISE" not in {f["code"] for f in r["report"]["remaining_findings"]}
    assert r["report"]["photographic_status"]=="not_certified"


def test_rejects_visual_regression_and_cannot_rewrite_an_observation():
    s=build()
    s["stairs"][0]["total_rise_m"]=1.5
    m={"derived_fields":{"stair":["total_rise_m"]}}
    def visual(scene):
        if scene["stairs"][0]["total_rise_m"]==1:
            return [Finding("NEW_VISUAL_ISSUE","stair","error","Regression in the mocked visual audit.")]
        return []
    r=run_inspection_loop(s,m,visual_check=visual)
    assert not r["report"]["iterations"][0]["accepted"]
    assert r["report"]["stop_reason"]=="no_safe_patch"
    assert r["scene"]==s
    s["stairs"][0]["provenance"]="PHOTO"
    assert run_inspection_loop(s,m)["report"]["iterations"]==[]


def test_repair_does_not_hide_unrelated_anomaly():
    s=build()
    s["platforms"][0]["footprint"]["y_max_m"]=-0.5
    s["platforms"][0]["supports"]=[]
    s["stairs"][0]["total_rise_m"]=1.4
    r=run_inspection_loop(s,{"derived_fields":{"stair":["total_rise_m"]}})
    assert {f["code"] for f in r["report"]["remaining_findings"]}>={"FLOATING_PLATFORM","PLATFORM_WALL_GAP"}
    assert r["report"]["geometry_status"]=="contradicted"


def test_real_render_gate_preserves_scene_and_reports_omitted_features(tmp_path):
    import json
    from brickhouse.photo_scene_v2_render import ModelRenderCheck
    s=build()
    s["stairs"][0]["total_rise_m"]=1.4
    visual=ModelRenderCheck(s)
    r=run_inspection_loop(s,{"derived_fields":{"stair":["total_rise_m"]}},visual_check=visual)
    assert r["report"]["iterations"][0]["accepted"]
    assert r["report"]["visual_check"]=="provided"
    visual(r["scene"])
    visual.write(tmp_path/"views")
    data=json.loads((tmp_path/"views"/"visual-inspection.json").read_text())
    assert data["scene_sha256"]==visual.baseline_mesh and data["view_count"]==5
    assert "stairs: outside this proxy" in data["omitted_features"]
    moved=deepcopy(s)
    moved["platforms"][0]["top_z_m"]=1.3
    assert "VISUAL_GEOMETRY_CHANGED" in {f.code for f in visual(moved)}
