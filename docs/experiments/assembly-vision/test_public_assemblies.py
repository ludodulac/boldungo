"""Public work composition checks, photographic fidelity not implied."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import json
from freiwald_assemblies import replace_assemblies, describe, actual, PROGRESSIVE
from public_work_geometry import build_hierarchy, topology_checks, block
from public_relations import infer_frame,Patch
from public_wall_house import shell,identify


def test_rebuild_keeps_body_and_replaces_exact_works():
    before=actual(json.loads((PROGRESSIVE/"freiwald_reviewed.json").read_text()))
    m=replace_assemblies(before)
    assert "polygonal-turret" not in {x["id"] for x in m["meshes"]}
    assert sum(x in before["meshes"] for x in m["meshes"])==77
    graph=build_hierarchy(m,describe(m))
    wr={w["id"]:w for w in graph["works"]}
    assert [c["role"] for c in wr["corner_turret"]["components"]].count("window")==1
    assert {q["role"] for q in wr["roof_gable"]["components"]}>={"gable","window","opening","roof"}
    aisle=next(c for c in wr["wrap_porch"]["components"] if c["id"]=="aisle")
    assert aisle["occupied"]=="free" and not aisle["mesh_ids"]
    assert all(wr[k]["mesh_bindings_resolved"] for k in ("corner_turret","wrap_porch","roof_gable"))


def test_positive_and_negative_porch_probe_use_same_seg():
    before=actual(json.loads((PROGRESSIVE/"freiwald_reviewed.json").read_text()))
    m=replace_assemblies(before)
    rays=[((-3.2,-5.53,1.8),(-3.2,-4.16,1.8))]
    assert topology_checks(m,rays)==[1.]
    m["meshes"].append(block("controlled-fill","wall",-4.7,.47,-4.93,-3.78,.74,2.86,color="siding"))
    assert topology_checks(m,rays)==[0.]


def test_aperture_and_crown_are_not_generic_column():
    roof=Patch("roof",(.2,.04,.45,.16),.5)
    tower=Patch("tower",(.2,.04,.45,.63),.5)
    capwindow=Patch("window",(.27,.26,.35,.37),.5)
    assert infer_frame([roof,tower,capwindow])["turret"]
    assert not infer_frame([roof,tower,Patch("window",(.47,.26,.55,.37),.5)])["turret"]
    assert not infer_frame([roof,capwindow,Patch("column",tower.b,.5)])["turret"]


def test_wall_house_gap_is_not_a_solid_filler():
    m={"id":"wall_house","spec":{"roof":{"kind":"flat"}},"meshes":shell(0.)}
    graph=build_hierarchy(m,identify(m))
    assert {w["id"] for w in graph["works"]}>={"upper","middle","orange","access-wing"}
    assert topology_checks(m,[((7.2,3.4,.6),(4.2,3.4,.6)),((3.73,12.,1.2),(3.73,9.55,1.2))])==[1.,1.]
    assert {tuple(x["color"]) for x in m["meshes"] if x["role"]=="wall"}>={
        (.86,.55,.09),(.76,.66,.65),(.62,.65,.74),(.48,.57,.45),(.66,.25,.16)}
