from copy import deepcopy

import pytest

from brickhouse.vision.assembly_hierarchy import build_hierarchy, rebuild_work
from brickhouse.vision.progressive_architecture import reconstruct


def baseline():
    return dict(id="closed", width=10, depth=8, height=5, roof=dict(kind="gable",rise=2),
                components=[dict(id="old-block", role="fill", status="assumed",
                                 vertices=[[1,4,0],[4,4,0],[4,5,0],[1,5,3]],
                                 faces=[[0,1,2],[0,2,3]])],
                works=[dict(id="porch", kind="porch", components=[
                    dict(id="infill",role="fill",mesh_ids=["old-block"],occupied="solid")])])


def opened():
    def primitive(id_, role, a, b, **kwargs):
        return dict(id=id_,role=role,occupied="solid",
                    primitive=dict(shape="box",min=a,max=b), **kwargs)
    return dict(id="porch",kind="porch",variant="covered_bay",orientation=[0,5,0],
                status="deduced",evidence=["P2/shoulder","P4/clear-floor"],components=[
                    primitive("cover","deck",[1,4,2.4],[4,6,2.6],status="deduced",evidence=["P2/overhead"]),
                    primitive("outboard","post",[1,5.75,0],[1.2,6,2.4]),
                    primitive("inboard","post",[3.8,5.75,0],[4,6,2.4]),
                    dict(id="walk",role="passage",occupied="free",status="deduced",evidence=["P4/clear-floor"],
                         zone_bounds=[[1.2,3.8],[4,6],[0,2.4]]),
                ],links=[
                    dict(source="outboard",target="cover",relation="supports",status="deduced"),
                    dict(source="cover",target="walk",relation="covers"),
                ])


def views():
    return [dict(id=f"P{k}") for k in range(1,6)]


def test_rebuild_replaces_block_with_editable_assembly_and_empty_passage():
    spec, target = baseline(), opened()
    inputs = deepcopy((spec,target))
    alt = rebuild_work(spec,"porch",target,candidate_id="open")
    assert (spec,target) == inputs
    assert {m["id"] for m in alt["components"]} == {"porch-cover","porch-outboard","porch-inboard"}
    result = reconstruct(dict(views=views(),proposals=[alt]))
    model = result["stages"][-1]["model"]
    work = next(x for x in model["assembly_hierarchy"]["works"] if x["id"]=="porch")
    assert work["orientation"] == [0,1,0]
    assert work["proportions"]["units"] == "scene-relative"
    assert work["model_bounds"] == [[1,4],[4,6],[0,2.6]]
    rows = {x["id"]:x for x in work["components"]}
    assert rows["walk"]["occupied"] == "free"
    assert rows["walk"]["model_bounds"] is None
    assert rows["walk"]["proposed_zone_bounds"] == [[1.2,3.8],[4,6],[0,2.4]]
    assert rows["walk"]["zone_bounds_status"] == "assumed"
    assert work["links"][0]["bounds_separation_xyz"] == [0,0,0]
    assert work["links"][0]["status"] == "assumed"
    assert work["links"][0]["geometry_is_not_contact_proof"]
    assert rows["cover"]["status"] == "deduced"
    assert not any(w["id"]=="porch" for w in result["stages"][2]["model"]["assembly_hierarchy"]["works"])


def test_progressive_rollback_reconstructs_a_different_composition_without_earlier_change():
    manifest = dict(views=views(),proposals=[baseline()],locked_meshes=["wall-north"],
                    work_rebuilds=[dict(base_id="closed",candidate_id="open",work_id="porch",replacement=opened())])
    seen=[]
    def audit(level,model,memory):
        seen.append((level,model["id"]))
        return [dict(stage=5,target_stage=4,candidate_id="closed",source="P4 independent clear path",
                     verdict="contradicts",verified=True)] if level==5 and model["id"]=="closed" else []
    output = reconstruct(manifest,audit)
    assert seen == [(1,"closed"),(2,"closed"),(3,"closed"),(4,"closed"),(5,"closed"),(4,"open"),(5,"open"),(6,"open")]
    assert output["active_candidate"] == "open"
    assert output["events"] == [dict(action="rollback",phase=5,rejected="closed",replacement="open",target_stage=4)]
    assert output["state"] == "provisional"


def test_rebuild_rejects_locked_changes_and_shared_mesh_changes():
    with pytest.raises(ValueError,match="locked"):
        rebuild_work(baseline(),"porch",opened(),locked_meshes=["old-block"])
    spec=baseline()
    spec["works"].append(dict(id="foundation",kind="volume",components=[
        dict(id="block",role="support",mesh_ids=["old-block"])]))
    with pytest.raises(ValueError,match="no removable"):
        rebuild_work(spec,"porch",opened())


def test_nonconvex_and_wrong_orientation_guard():
    proposal=opened()
    proposal["components"][0]["primitive"] = dict(shape="prism", outline=[[0,0],[1,1],[0,1],[1,0]],z0=1,z1=2)
    with pytest.raises(ValueError,match="convex"):
        rebuild_work(baseline(),"porch",proposal)
    row=dict(id="deck",kind="terrace",orientation=[0,0,0],components=[])
    with pytest.raises(ValueError,match="direction"):
        build_hierarchy(dict(meshes=[]),[row])


def test_hierarchy_uses_different_occupancy_and_allows_joins_between_works():
    works=[dict(id="landing",kind="landing",components=[]),
           dict(id="recess",kind="passage",parent="landing",
                components=[dict(id="interior",role="path",occupied="free",status="occluded")])]
    joins=[dict(source="landing",target="recess",relation="covers",status="deduced",evidence=["P4"])]
    info=build_hierarchy(dict(meshes=[]),works,work_links=joins)
    assert info["works"][1]["parent"] == "landing"
    assert info["works"][1]["components"][0]["occupied"] == "occluded"
    assert info["links"][0]["status"] == "deduced"
    works[0]["parent"]="recess"
    with pytest.raises(ValueError,match="containment cycle"):
        build_hierarchy(dict(meshes=[]),works)


def test_aperture_in_assumed_shell_does_not_confirm_a_route_and_gable_is_not_pediment():
    spec=baseline()
    spec["openings"]=[dict(id="entry",side="north",status="deduced",u=4,z=0,
                           width=1,height=2,role="door",evidence=["P1/entry"])]
    out=reconstruct(dict(views=views(),proposals=[spec]))
    model=out["stages"][-1]["model"]
    kids=model["assembly_hierarchy"]["works"]
    entry=next(k for k in kids if k["id"]=="auto-entry")
    aperture=next(x for x in entry["components"] if x["role"]=="door")
    assert aperture["occupied"]=="unknown"
    assert not any(k["kind"]=="pediment" for k in kids)


def test_observed_label_needs_sources_for_both_work_and_component():
    row=dict(id="terrace",kind="terrace",status="observed",
             components=[dict(id="door",role="door",status="observed")])
    data=build_hierarchy(dict(meshes=[]),works=[row])["works"][0]
    assert data["status"]=="assumed"
    assert data["components"][0]["status"]=="assumed"
