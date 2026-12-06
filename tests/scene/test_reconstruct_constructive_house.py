"""Fresh scene branch relies solely on original photos and reviewed 2D cues."""
from pathlib import Path
import runpy

import pytest

pytest.importorskip("PIL")
ROOT = Path(__file__).resolve().parents[2]


def _load():
    return runpy.run_path(str(ROOT/"scripts/reconstruct_constructive_house.py"))


def test_fresh_branches_are_renderable_in_isolation_and_disagree(tmp_path):
    from brickhouse.render_inspection import Camera, render_views, scene_sha256

    build=_load()["build"]
    paths=[]
    for i in range(1,6):
        name=f"0{i}-original.jpg"
        paths.append(tmp_path/name)
        paths[-1].symlink_to(ROOT/name)
    m1,a=build(paths,"visual")
    m2,b=build(paths,"constructive")
    assert a["previous_scene_used"] is False
    assert b["owner_measurements_used"] == 0
    assert not a["metric_validated"] and not b["metric_validated"]
    assert a["scale"] == b["scale"] == "unitless_front_width_1"
    assert a["geometry"]["main"]["depth_units"] < b["geometry"]["main"]["depth_units"]
    assert scene_sha256(m1) != scene_sha256(m2)
    assert scene_sha256(build(paths)[0]) == scene_sha256(m1)
    vp=Camera("garden",(-2.,1.4,1.3),(.25,.42,.4),1.7)
    picture=render_views(m2,[vp],width=420,height=300)[0]
    assert len(picture.image_png)>1000
    by_id={s.object_id:s for s in picture.object_pixels}
    assert by_id["garden-wall-opening-1"].visible_pixels>0
    assert by_id["timber-deck-fascia"].visible_pixels>0


def test_scope_and_components_preserve_unknowns_and_physical_guard():
    build=_load()["build"]
    paths=sorted(ROOT.glob("0*-original.jpg"))
    scene,r=build(paths,"constructive")
    ids={o.object_id for o in scene}
    assert {"stair-lower","stair-upper","stair-turn-landing","terrace-to-landing-threshold",
            "portal-lintel","portal-side-return","timber-post-witness","terrain-street"} <= ids
    assert sum(o.startswith("garden-wall-opening-") for o in ids)==3
    assert r["geometry"]["garden_openings"]["occluded_lower_sills"]==2
    assert r["geometry"]["chimney"]["rear_unassigned_candidate"]
    assert not r["geometry"]["chimney"]["confirmed_ownership"]
    assert r["geometry"]["terrain"]["modeled_clearance_below_low_recess_units"] >= .01099
    assert not r["geometry"]["terrain"]["validated"]
    swapped=[paths[1],paths[0],*paths[2:]]
    with pytest.raises(ValueError,match="identity"):
        build(swapped)
