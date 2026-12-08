import copy
import json

import numpy as np
import pytest

from brickhouse.vision.progressive_architecture import inspect_render_mask, reconstruct, spatial_memory


def views(*features):
    return [{"id":f"P{i+1}","features":items}
            for i,items in enumerate(list(features)+[[]]*(5-len(features)))]


def spec(id, width=8, depth=6):
    return {"id":id,"width":width,"depth":depth,"height":3,
            "roof":{"kind":"gable","axis":"x","rise":1}}


def _review(stage=5, candidate_id="base", target_stage=4, verified=True):
    return dict(stage=stage,candidate_id=candidate_id,target_stage=target_stage,
                verdict="contradicts",source="fixed image",verified=verified)


def test_memory_keeps_oriented_facades_and_distinguishes_unverified_identity():
    corner={"kind":"corner","side":"south","other_side":"east","state":"observed"}
    window={"kind":"opening","side":"south","descriptor":"narrow upper window beside corner"}
    neighbor={"kind":"neighbor","descriptor":"blue mass","state":"assumed"}
    m=spatial_memory(views([corner,window,neighbor],[window,neighbor]))
    assert m["calibrated"] is False
    assert m["facades"]["south"]["normal"]==[0,-1,0]
    assert m["facades"]["south"]["views"]==["P1","P2"]
    assert m["facades"]["north"]["status"]=="unknown"
    assert m["relations"][0]["evidence"]==["P1/1"]
    assert len(m["tracks"])==1
    assert m["tracks"][0]["geometric_confirmed"] is False


def test_repeated_source_is_not_independent_and_same_photo_content_rejected():
    feature={"kind":"roof","descriptor":"ridge shared behind porch"}
    data=views([feature],[feature])
    data[0].update(group="bundle",sha256="same")
    data[1].update(group="bundle",sha256="same")
    with pytest.raises(ValueError,match="duplicate photo content"):
        spatial_memory(data)
    del data[1]["sha256"]
    assert spatial_memory(data)["tracks"][0]["status"]=="same_source_only"


def test_reconstruction_builds_layered_hypotheses_but_does_not_invent_alignment():
    source=[{"kind":"roof","form":"gable","axis":"y"},
            {"kind":"levels","count":2},
            {"kind":"window","region":[.2,.3,.4,.5]},
            {"kind":"door","region":[.5,.4,.65,.85]}]
    r=reconstruct({"views":views(source)})
    assert r["state"]=="provisional"
    assert [s["level"] for s in r["stages"]]==list(range(1,7))
    assert len(r["proposals"])==8
    assert r["active_candidate"].startswith("gable-y")
    assert not r["stages"][0]["model"]["levels"]
    assert r["stages"][1]["model"]["levels"]
    assert not r["stages"][2]["model"]["openings"]


def test_opening_requires_documented_host_can_make_real_cut_in_phase_three():
    host={"kind":"wall","side":"south","region":[.10,.10,.9,.9],"rectified":True}
    opening={"kind":"window","region":[.27,.35,.40,.65]}
    r=reconstruct({"views":views([host,opening])})
    assert not r["stages"][1]["model"]["openings"]
    assert len(r["stages"][2]["model"]["openings"])==1
    assert r["stages"][1]["geometry_sha256"]!=r["stages"][2]["geometry_sha256"]


def test_foreground_and_dark_patch_do_not_fill_void_and_variant_is_candidate():
    steps={"kind":"stair","parts":["stair_flight","landing","parapet"]}
    r=reconstruct({"views":views([steps]),"volumes":[{"id":"porch","depth":1.5,
        "mouth":{"axis":0,"inward":1,"plane":0,"lateral":[1,2],"elevation":[0,2]},
        "views":[{"view":"P1","group":"P1","kind":"dark_patch","tied":True},
                 {"view":"P2","group":"P2","kind":"foreground","tied":True}]}]})
    assert r["stages"][3]["work_hypotheses"][0]["candidates"][1]["id"]=="stair_turning"
    q=r["stages"][4]["relations"]["volumes"][0]["report"]
    assert q["classification"]=="occluded"
    assert q["nonvoting_dark_views"]==["P1"]
    json.dumps(r,allow_nan=False)


def test_standard_overlap_requires_distinct_architectural_families():
    first={"kind":"door","measure_kind":"door_height","model_length":2,"relative_error":0}
    another={**first,"model_length":2.1}
    r=reconstruct({"views":views([first],[another])})
    assert r["scale"]["status"]=="insufficient_families"
    stair={"kind":"stair","measure_kind":"riser_height","model_length":.18,"relative_error":0}
    r=reconstruct({"views":views([first,stair],[another])})
    assert r["scale"]["status"]=="overlap"
    assert r["scale"]["nominal_geometry_unchanged"]
    assert 1.0>=r["scale"]["bounds"][0]
    assert 1.0<=r["scale"]["bounds"][1]


def test_visual_rollback_replays_from_first_affected_stage_and_logs_rejection():
    base,other=spec("base"),spec("alternative",depth=7)
    r=reconstruct(dict(views=views(),proposals=[base,other],baseline_id="base"),review=
                  lambda stage,model,memory: [_review()] if model["id"]=="base" and stage==5 else [])
    assert r["events"]==[dict(action="rollback",phase=5,rejected="base",replacement="alternative",target_stage=1)]
    assert r["review_log"][0]["candidate_id"]=="base"
    assert all(s["candidate_id"]=="alternative" for s in r["stages"])


def test_a_hypothesis_altering_locked_geometry_is_never_selected():
    base,other=spec("base"),spec("alternative",depth=7)
    r=reconstruct(dict(views=views(),proposals=[base,other],baseline_id="base",
                       locked_meshes=["wall-east"],reviews=[_review()]))
    assert r["skipped_due_to_locked_meshes"]==["alternative"]
    assert r["active_candidate"] is None
    assert r["events"][0]["action"]=="abstain"


def test_unverified_contradiction_can_never_roll_back():
    r=reconstruct(dict(views=views(),proposals=[spec("base")],reviews=[_review(verified=False)]))
    assert not r["events"] and r["active_candidate"]=="base"


def test_locked_components_pass_through_unrelated_reconstruction():
    a=spec("base")
    a["components"]=[dict(id="deck",role="platform",vertices=[[0,0,1],[0,1,1],[1,1,1]],faces=[[0,1,2]],
                          status="observed",stage=4)]
    b=copy.deepcopy(a)
    b.update(id="alternative",depth=7)
    r=reconstruct(dict(views=views(),proposals=[a,b],baseline_id="base",locked_meshes=["deck"],
                       reviews=[_review()]))
    assert not r["skipped_due_to_locked_meshes"]
    assert r["active_candidate"]=="alternative"
    assert r["stages"][5]["model"]["meshes"][-1]["id"]=="deck"


def test_mask_reviewer_only_acts_with_proven_registration_and_masks_unknown():
    a=np.ones((10,10),dtype=bool)
    b=a.copy()
    b[5:]=False
    visible=b
    assert inspect_render_mask(4,"base","photo",a,b)["verdict"]=="uncertain"
    assert inspect_render_mask(4,"base","photo",a,b,aligned=True)["verdict"]=="contradicts"
    r=inspect_render_mask(4,"base","photo",a,b,aligned=True,visible=visible)
    assert r["verdict"]=="supports" and r["error"]==0 and r["compared_pixels"]==50


def test_unresolved_architectural_void_can_generate_local_model_choice():
    a,b=spec("a"),spec("b")
    a["topology"]={"under-terrace":"free"}
    b["topology"]={"under-terrace":"niche"}
    b["components"]=[dict(id="stop",role="wall",status="assumed",
                          vertices=[[0,0,1],[0,1,1],[0,1,2]],faces=[[0,1,2]])]
    r=reconstruct({"views":views([{"kind":"porch"}]),"proposals":[a,b]})
    assert r["questions"][0]["property"]=="topology.under-terrace"
    assert r["questions"][0]["abstention"]=="Je ne sais pas"
