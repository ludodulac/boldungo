import importlib.util
from pathlib import Path

import pytest

HERE=Path(__file__).resolve().parents[1]/"docs/experiments/progressive-reconstruction"

def load(name):
    spec=importlib.util.spec_from_file_location(name,HERE/(name+".py"))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod


def test_window_has_sill_but_door_remains_clear():
    detail=load("facade_detail")
    scene={"spec":{"width":8,"depth":10,"height":3,"labels":{"entry":"door","light":"window"}},
        "meshes":[{"id":"wall"}],
        "openings":[{"id":"entry","side":"east","rectangle":[1,2,0,2]},
                    {"id":"light","side":"east","rectangle":[3,4,1,2]}]}
    profile={"openings":{"entry":{"frame_rel":.09},"light":{"muntins":[2,2]}},
             "cladding":{"courses":6,"sides":["east"]}}
    model,audit=detail.different_levels(scene,profile)
    assert model["openings"]==scene["openings"] and model["meshes"][0]==scene["meshes"][0]
    assert audit["original_meshes_preserved"]==1
    assert "light-appui" in audit["assembly_added"] and "entry-appui" not in audit["assembly_added"]
    for part in model["meshes"][1:]:
        if part["role"]!="cladding": continue
        u=[p[1]+5 for p in part["vertices"]]; z=[p[2] for p in part["vertices"]]
        for door in scene["openings"]:
            l,r,b,t=door["rectangle"]
            assert min(max(u),r)<=max(min(u),l) or min(max(z),t)<=max(min(z),b)


def test_empty_and_blocked_raster_witness_compare():
    gate=load("render_gate")
    block=gate.component({"id":"block","role":"wall","status":"assumed","bounds":[1,2,-1,1,0,3]})
    start,end=[3,0,1.3],[0,0,1.3]
    empty=gate.compare_clear_vis({"meshes":[]},start,end)
    blocked=gate.compare_clear_vis({"meshes":[block]},start,end)
    assert (empty["visible_fraction"],blocked["visible_fraction"]) == (1,0)
    assert empty["image_sha256"] != blocked["image_sha256"]
