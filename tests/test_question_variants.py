import importlib.util
import json
from pathlib import Path
import sys

import pytest

from brickhouse.vision.architectural_questions import apply_answers
from brickhouse.vision.evidence_questions import infer_architecture


SCRIPT = Path(__file__).resolve().parents[1] / "docs/experiments/functional-generalization/variants.py"
SPEC = importlib.util.spec_from_file_location("testable_variants", SCRIPT)
V = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = V
SPEC.loader.exec_module(V)


def generate_opening():
    state = {"objects": {"rgb-opening-03": {"family":"opening", "role":"window", "label":"Façade & entrée"},
                         "host": {"family":"wall", "label":"Mur"}}}
    observations = [{"object_id":"rgb-opening-03","view":"V01","feature":"base_at_walk_level",
                     "value":.72,"quality":.82,"bbox":[.24,.27,.54,.67]}]
    return state, infer_architecture(state, observations, max_questions=3)


def test_engine_output_offline_variants_and_replay(tmp_path):
    state, report = generate_opening()
    question = V.selected_questions(report)[0]
    files = V.render(report, tmp_path)
    assert len(files) == 3
    page = (tmp_path/"index.html").read_text()
    assert page.count("<svg viewBox") == 9
    assert "Façade &amp; entrée" in page and "Façade & entrée" not in page
    assert '<input type="radio" name="rgb-opening-03.role" value="door">' in page
    assert '<input type="radio" name="rgb-opening-03.role" value="unknown">' in page
    assert 'https://' not in page
    models = [(h["id"], (tmp_path/f).read_text()) for h,f in zip(question["hypotheses"],files)]
    assert len({obj for _,obj in models}) == 3
    assert "o porte_pleine" in dict(models)["door"]
    assert "o vitrage_gauche" in dict(models)["french_door"]
    answers = json.loads('{"rgb-opening-03.role":"french_door"}')
    result = apply_answers(report["ambiguities"],state,answers)
    assert result["state"]["objects"]["host"] == state["objects"]["host"]
    assert result["state"]["objects"]["rgb-opening-03"]["role"] == "french_door"


def test_occlusion_unknown_neighbor_do_not_export_a_solid_guess():
    assert "o volume_plein" in V.obj_text(V.volume("solid"))
    assert "o volume_plein" not in V.obj_text(V.volume("occluded"))
    assert "o volume_plein" not in V.obj_text(V.volume("neighbor"))
    assert "o volume_plein" not in V.obj_text(V.volume("unknown"))
    assert "o masque_avant_plan_volume_non_construit" in V.obj_text(V.volume("occluded"))
    assert "o construction_voisine_contexte_separe" in V.obj_text(V.volume("neighbor"))


@pytest.mark.parametrize("layout",["straight","L","U"])
def test_stair_module_treads_reach_first_landing_and_assembly_is_editable(layout):
    model = {p.name:p for p in V.stair(layout=layout)}
    assert len([p for p in model.values() if "marche" in p.name]) == 10
    assert max(z for _,_,z in model["volee_1_marche_5"].vertices) == pytest.approx(.90)
    first, landing = model["volee_2_marche_1"], model["palier"]
    key = 1 if layout == "L" else 0
    bounds = [(min(v[key] for v in x.vertices),max(v[key] for v in x.vertices)) for x in (first,landing)]
    assert bounds[0][1 if layout == "U" else 0] == pytest.approx(bounds[1][0 if layout == "U" else 1])
    assert min(z for _,_,z in first.vertices) == 0


def test_terrace_contour_support_wood_variants_have_different_named_meshes():
    square, oblique, chamfer = [V.terrace(edge=edge) for edge in ("square","oblique","chamfer")]
    deck = lambda scene: next(p for p in scene if p.name == "platelage")
    assert len(deck(square).vertices) == len(deck(oblique).vertices) == 8
    assert deck(square).vertices != deck(oblique).vertices
    assert len(deck(chamfer).vertices) == 10
    assert sum(p.name.startswith("renfort_Y") for p in chamfer) == 2
    assert not any(p.name == "remplissage_sous_terrasse" for p in chamfer)


@pytest.mark.parametrize("pieces",[V.stair(), V.terrace(edge="chamfer"),V.volume("void"),V.opening("door")])
def test_exported_meshes_have_no_loose_edges_and_global_obj_indices(pieces):
    for p in pieces:
        incidence = {}
        for face in p.faces:
            for a,b in zip(face,(*face[1:],face[0])):
                key = tuple(sorted((a,b)))
                incidence[key] = incidence.get(key,0) + 1
        assert set(incidence.values()) == {2}
    payload = V.obj_text(pieces)
    lines = payload.splitlines()
    vertices = [line for line in lines if line.startswith("v ")]
    faces = [line for line in lines if line.startswith("f ")]
    assert len(vertices) == sum(len(p.vertices) for p in pieces)
    assert max(i for f in faces for i in map(int,f.split()[1:])) == len(vertices)


def test_opt_in_photo_crop_no_external_path_in_html(tmp_path):
    from PIL import Image
    image = tmp_path / "source.png"
    Image.new("RGB",(100,90),(147,24,91)).save(image)
    _, report = generate_opening()
    V.render(report,tmp_path/"preview",photos={"V01":image})
    html = (tmp_path/"preview/index.html").read_text()
    assert "data:image/jpeg;base64," in html
    assert str(image) not in html
    assert "Content-Security-Policy" in html


def test_variant_fixes_other_known_properties_during_comparison():
    state = {"objects":{"s":{"family":"stair","layout":"U","parapet":"partial","reaches_ground":True}}}
    report = infer_architecture(state, [{"object_id":"s","feature":"free_space","view":"V01","value":.55}])
    q = V.selected_questions(report)[0]
    assert q["property"] == "reaches_ground"
    options = {h["id"]:V.geometry(q,h) for h in q["hypotheses"]}
    for pieces in options.values():
        probes = {p.name:p for p in pieces}
        second = probes["volee_2_marche_1"]
        assert max(x for x,_,_ in second.vertices) == pytest.approx(1.5)  # kept U
        assert not any(x.startswith("parapet_2") for x in probes)  # kept incomplete
    assert min(z for _,_,z in next(p for p in options["to_grade"] if p.name=="volee_2_marche_1").vertices)==0
    assert min(z for _,_,z in next(p for p in options["raised"] if p.name=="volee_2_marche_1").vertices)>0
