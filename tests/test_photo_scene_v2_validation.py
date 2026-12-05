from copy import deepcopy
from brickhouse.photo_scene_v2_validation import validate_geometry

def fixture():
    return {"schema_version":"boldungo.scene.v2","units":"meters",
        "building":{"footprint":{"width_m":6,"depth_m":8},"levels":[{"level_id":"L0","height_m":3}]},
        "facades":[{"facade_id":"F","side":"FRONT","width_m":6,"openings":[
            {"opening_id":"O","level_id":"L0","x_m":1,"width_m":1,"height_m":1,"sill_above_floor_m":1}]}],
        "platforms":[{"platform_id":"P","attached_facade":"F","top_z_m":2,"footprint":{"x_min_m":0,"x_max_m":2,"y_min_m":-2,"y_max_m":0}}],
        "stairs":[{"stair_id":"S","attached_facade":"F","from_z_m":0,"to_z_m":2,"total_rise_m":2,"step_rise_m":0.2,"flights":[{"steps":10,"direction":"+x"}],"serves":"P"}]}

def test_valid_geometry_is_not_photo_certification():
    result=validate_geometry(fixture(),{})
    assert result["geometry_pass"]
    assert not result["photo_pass"]

def test_wrong_reference_width():
    result=validate_geometry(fixture(),{"reference_dimensions":[{"what":"front_facade_width","value_m":7}]})
    assert not result["geometry_pass"]
    assert any(i["code"]=="CONFIRMED_WIDTH" for i in result["issues"])

def test_opening_outside_wall():
    scene=fixture()
    scene["facades"][0]["openings"][0]["x_m"]=6
    assert not validate_geometry(scene,{})["geometry_pass"]

def test_inconsistent_stair_height():
    scene=fixture()
    scene["stairs"][0]["flights"][0]["steps"]=8
    assert not validate_geometry(scene,{})["geometry_pass"]

def test_duplicate_opening():
    scene=fixture()
    scene["facades"][0]["openings"].append(deepcopy(scene["facades"][0]["openings"][0]))
    assert not validate_geometry(scene,{})["geometry_pass"]

def test_missing_stair_target():
    scene=fixture()
    scene["stairs"][0]["serves"]="missing"
    assert not validate_geometry(scene,{})["geometry_pass"]

def test_invalid_platform():
    scene=fixture()
    scene["platforms"][0]["footprint"]["x_max_m"]=-1
    assert not validate_geometry(scene,{})["geometry_pass"]

def test_stair_must_reach_platform_height():
    scene=fixture()
    scene["platforms"][0]["top_z_m"]=3
    assert any(i["code"]=="STAIR_PLATFORM_LEVEL" for i in validate_geometry(scene,{})["issues"])

def test_turn_requires_landing():
    scene=fixture()
    scene["stairs"][0]["flights"]=[{"steps":5,"direction":"+x"},{"steps":5,"direction":"+y"}]
    assert any(i["code"]=="STAIR_TURN_LANDING" for i in validate_geometry(scene,{})["issues"])

def test_platform_attachment_exists():
    scene=fixture()
    scene["platforms"][0]["attached_facade"]="missing"
    assert any(i["code"]=="PLATFORM_ATTACHMENT" for i in validate_geometry(scene,{})["issues"])
