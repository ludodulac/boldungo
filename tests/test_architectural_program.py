from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

from brickhouse.vision.architectural_program import apply_revision, compile_program, execute_program, revise_loop

ROOT=Path(__file__).resolve().parents[1]


def box(key,role,a,b):
    return dict(id=key,role=role,shape="box",min=a,max=b)


def basic():
    return dict(id="start",views=[f"P{i}" for i in range(1,6)],
                observations=[
                    dict(id="opening",view="P1",kind="door",status="observed",note="Rectangular door on front.",side="south"),
                    dict(id="recess",view="P2",kind="porch",status="observed",note="Paved approach visible behind piers."),
                    dict(id="hidden",view="P3",kind="porch",status="occluded",note="Far depth cannot be seen.")
                ],
                house=dict(width=10,depth=8,height=5,roof=dict(kind="gable",axis="x",rise=2),
                    openings=[dict(id="entry",side="south",role="door",u=5,z=0,width=1,height=2,evidence=["opening"])],
                    works=[dict(id="porch",kind="porch",evidence=["recess"],components=[
                        box("infill","fill",[1,4,0],[4,6,2.4])
                    ])]),locked_meshes=["wall-south"])


def open_work():
    return dict(id="porch",kind="porch",variant="covered_bay",orientation=[0,1,0],
        function="Protects the approach", form="Canopy and two posts",
        evidence=["recess"],components=[
            box("cover","roof",[1,4,2.4],[4,6,2.6]),
            box("left","post",[1,5.75,0],[1.2,6,2.4]),
            box("right","post",[3.8,5.75,0],[4,6,2.4]),
            dict(id="free",role="passage",shape="void",min=[1.22,4,0],max=[3.78,6,2.38],evidence=["recess"]),
            dict(id="occluded",role="far-edge",shape="occluded",evidence=["hidden"])
        ],links=[dict(source="left",target="cover",relation="supports",evidence=["recess"])])


def edit(key="opened",work=None):
    return dict(id=key,note="Posts bound but do not fill the approach.",evidence=["recess"],
                operations=[dict(op="replace_work",target="porch",value=work or open_work())])


def test_compile_preserves_observations_and_executable_provenance():
    p=basic()
    revised=apply_revision(p,edit())
    assert p["house"]["works"][0]["components"][0]["id"]=="infill"
    assert compile_program(revised)["views"][1]["features"][0]["note"].startswith("Paved")
    actual=execute_program(revised)
    assert len(actual["stages"])==6 and actual["active_candidate"]=="opened"
    model=actual["stages"][-1]["model"]
    work=next(w for w in model["assembly_hierarchy"]["works"] if w["id"]=="porch")
    assert set(m["id"] for m in model["meshes"] if m["id"].startswith("part-"))=={
        "part-porch-cover","part-porch-left","part-porch-right"}
    assert [c["occupied"] for c in work["components"]]==["solid"]*3+["free","occluded"]
    assert work["links"][0]["evidence"]==["P2/recess"]
    assert work["orientation"]==[0,1,0]
    assert actual["program_notes"]["decisions"][0]["evidence"]==["recess"]


def test_unknown_does_not_create_mesh_or_confirm_void():
    p=basic()
    w=open_work()
    w["components"][3]["evidence"]=["hidden"]
    a=execute_program(apply_revision(p,edit(work=w)))["stages"][-1]["model"]
    assert not any(m["id"]=="part-porch-free" for m in a["meshes"])
    work=next(w for w in a["assembly_hierarchy"]["works"] if w["id"]=="porch")
    assert work["components"][3]["occupied"]=="unknown"


@pytest.mark.parametrize("mutate",[
    lambda p:p.update(python="arbitrary expression"),
    lambda p:p["house"].update(width=float("nan")),
    lambda p:p["views"].__setitem__(1,"P1"),
    lambda p:p["house"]["openings"][0].update(evidence=["missing"]),
    lambda p:p["house"]["openings"][0].update(width=100),
    lambda p:p["house"]["works"][0]["components"][0].update(max=[1,4,0]),
    lambda p:p.update(locked_meshes=["not-present"]),
])
def test_rejects_malformed_or_unsafe_program(mutate):
    p=basic();mutate(p)
    with pytest.raises(ValueError):
        execute_program(p)


def test_real_render_gate_replaces_work_rejects_regression_then_keeps_scope():
    spec=importlib.util.spec_from_file_location("render_gate",ROOT/"docs/experiments/progressive-reconstruction/render_gate.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    initial=basic()

    def verify(model):
        opened=mod.compare_clear_vis(model,[2.5,6.6,1],[2.5,4.2,1])["visible_fraction"]
        p=mod.compare_clear_vis(model,[0,-6,1],[0,-3.8,1])["visible_fraction"]
        return [dict(id="approach",source="fixed image interpretation: two posts leave area free",
                     verified=True,error=1-opened),
                dict(id="front",source="reserved independent visible opening",verified=True,error=1-p),
                dict(id="canopy",source="reserved visible canopy",verified=True,
                     error=float(any(m["id"]=="part-porch-left" and m["vertices"][0][2]>1 for m in model["meshes"])))]

    wrong=open_work()
    wrong["components"][1]["min"][2]=2
    revisions=[edit("floating",wrong),edit("grounded"),
        dict(id="wide",note="Width looks too small.",evidence=["opening"],
             operations=[dict(op="set_mass",value=dict(width=11,depth=8,height=5))])]
    before=deepcopy(initial)
    result=revise_loop(initial,lambda a,b,c:revisions[len(c)],verify)
    assert initial==before
    rows=result["events"]
    assert rows[0]["reason"]=="an independent check regressed"
    assert rows[1]["status"]=="accepted_provisional" and rows[1]["rollback_to_stage"]==4
    assert rows[1]["errors"]["approach"]["before"]==1. and rows[1]["errors"]["approach"]["after"]==0.
    assert "protected geometry changed" in rows[2]["reason"]
    assert result["reconstruction"]["active_candidate"]=="grounded"


def test_reconsider_global_roof_rolls_back_stage_one():
    p=basic()
    roof=dict(id="rotate-ridge",note="Roof ridge in other direction",evidence=["recess"],
              operations=[dict(op="set_roof",value=dict(kind="gable",axis="y",rise=2))])
    r=revise_loop(p,lambda a,b,c:roof,
        lambda m:[dict(id="ridge",source="held image roof line",error=float(m["spec"]["roof"]["axis"]!="y"),
                       verified=True)],max_cycles=1)
    assert r["events"][0]["rollback_to_stage"]==1
    assert r["program"]["house"]["roof"]["axis"]=="y"


def test_no_measurement_or_moving_witness_does_not_validate():
    p=basic()
    def verify(m):
        return [dict(id="lane",source="fixed P2" if m["id"]=="start" else "new P2",
                     error=1 if m["id"]=="start" else 0,verified=True)]
    r=revise_loop(p,lambda *a:edit(),verify,max_cycles=1)
    assert r["events"][0]["reason"]=="missing or noncomparable independent evidence"
    assert r["program"]["id"]=="start"


def test_cli_builds_six_editable_checkpoints(tmp_path):
    p=tmp_path/"program.json"
    p.write_text(json.dumps(basic()))
    dest=tmp_path/"output"
    cmd=[sys.executable,"-m","brickhouse.vision.architectural_program",str(p),str(dest)]
    proc=subprocess.run(cmd,cwd=ROOT,env={**__import__("os").environ,"PYTHONPATH":str(ROOT/"backend")},
                        check=True,capture_output=True,text=True)
    assert len(list(dest.glob("phase-*.obj")))==6
    assert (dest/"phase-6.obj").read_text().count("\n")>30
    assert json.loads((dest/"reconstruction.json").read_text())["active_candidate"]=="start"


def test_wedge_interprets_high_end_and_separate_thickness():
    p=basic()
    p["house"]["works"][0]["components"]=[
        dict(id="sloped",role="roof",shape="wedge",min=[1,4,2.4],max=[4,6,3],
             axis="x",high_end="min",thickness=.1)
    ]
    model=execute_program(p)["stages"][-1]["model"]
    part=next(m for m in model["meshes"] if m["id"]=="part-porch-sloped")
    assert set(v[2] for v in part["vertices"] if v[0]==1)=={2.9,3.}
    assert set(v[2] for v in part["vertices"] if v[0]==4)=={2.3,2.4}
    p["house"]["works"][0]["components"][0].pop("thickness")
    part=next(m for m in execute_program(p)["stages"][-1]["model"]["meshes"] if m["id"]=="part-porch-sloped")
    assert len(part["vertices"])==6 and len(part["faces"])==5


def test_existing_failed_required_witness_cannot_be_hidden_by_other_improvement():
    p=basic()
    def verify(m):
        return [dict(id="structure",source="fixed visual opening",error=1.,verified=True,maximum=.08),
                dict(id="shape",source="separate roof check",error=float(m["id"]=="start"),verified=True)]
    r=revise_loop(p,lambda a,b,c:edit(),verify,max_cycles=1)
    assert r["events"][0]["reason"]=="a required independent control still fails"
    assert r["program"]["id"]=="start"
