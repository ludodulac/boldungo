"""Contract checks for editable and explicitly uncertain whole-house hypotheses."""
import copy

import pytest

from brickhouse.vision.building_mass import build_model, rank_candidates, semantic_tracks, write_obj


def specimen(**overrides):
    data = {"id": "candidate", "width": 10, "depth": 6, "height": 5,
            "sides": {"south": "observed"}, "levels": [2.4],
            "roof": {"kind": "gable", "rise": 2, "axis": "x"}}
    return data | overrides


def test_default_build_has_all_outer_surfaces_without_guessing_interior():
    model = build_model(specimen())
    assert len(model["meshes"]) == 9
    assert set(model["unknowns"]) == {"wall-east", "wall-west", "wall-north"}
    assert model["levels"] == [2.4]
    assert not any(mesh["role"] == "level" for mesh in model["meshes"])
    assert {mesh["id"]: mesh["status"] for mesh in model["meshes"]}["wall-east"] == "assumed"


@pytest.mark.parametrize(("axis", "sides"), [("x", {"east", "west"}), ("y", {"north", "south"})])
def test_gables_face_correct_directions(axis, sides):
    model = build_model(specimen(roof={"kind": "gable", "rise": 2, "axis": axis}))
    assert {mesh["side"] for mesh in model["meshes"] if mesh["role"] == "gable"} == sides


def test_square_hip_has_no_repeated_apex_indices():
    model = build_model(specimen(depth=10, roof={"kind": "hip", "rise": 2}))
    roofs = [mesh for mesh in model["meshes"] if mesh["role"] == "roof"]
    assert len(roofs) == 4
    assert all(len(mesh["faces"][0]) == len(set(mesh["faces"][0])) == 3 for mesh in roofs)
    assert all([0, 0, 7] in mesh["vertices"] for mesh in roofs)


def test_openings_only_cut_with_evidence_and_never_fill_unknown_side():
    case = specimen(openings=[
        {"id": "door", "side": "south", "u": 5, "z": 0, "width": 1, "height": 2, "status": "observed"},
        {"id": "window", "side": "west", "u": 3, "z": 1, "width": 1, "height": 1, "status": "assumed"},
        {"id": "bad", "side": "south", "u": 1, "z": 3, "width": 3, "height": 1, "status": "observed"},
        {"id": "overlap", "side": "south", "u": 5, "z": 1, "width": 1, "height": 1, "status": "deduced"},
    ])
    frozen = copy.deepcopy(case)
    model = build_model(case)
    south = next(mesh for mesh in model["meshes"] if mesh["id"] == "wall-south")
    areas = []
    for face in south["faces"]:
        u, y, z = zip(*(south["vertices"][i] for i in face))
        assert set(y) == {-3}
        areas.append((max(u)-min(u))*(max(z)-min(z)))
    assert sum(areas) == 48
    assert [opening["id"] for opening in model["openings"]] == ["door"]
    assert {r["reason"] for r in model["rejected_openings"]} == {
        "unconfirmed-opening", "opening-outside-wall", "opening-overlap",
    }
    assert case == frozen


def test_platform_has_nothing_under_and_unknown_clerestory_not_invented():
    model = build_model(specimen(
        extensions=[{"id": "deck", "side": "north", "kind": "platform", "u": 5, "width": 4,
                     "depth": 2, "z": 2.3, "height": .1, "status": "observed"}],
        roof_features=[{"id": "top", "kind": "clerestory", "status": "unknown"}],
    ))
    mesh = next(mesh for mesh in model["meshes"] if mesh["role"] == "platform")
    assert set(v[2] for v in mesh["vertices"]) == {2.3, 2.4}
    assert set(v[1] for v in mesh["vertices"]) == {3., 5.}
    assert {"under-deck", "roof-feature-top"} <= set(model["unknowns"])


def test_distinct_raised_core_stays_editable_in_obj(tmp_path):
    spec = specimen(roof={"kind": "flat"}, roof_features=[
        {"id": "upper-core", "kind": "clerestory", "x": 0, "y": 0, "z": 5,
         "width": 4, "depth": 3, "height": .8, "status": "deduced"}])
    model = build_model(spec)
    target = tmp_path / "house.obj"
    write_obj(model, target)
    lines = target.read_text().splitlines()
    assert "g roof-feature-upper-core__clerestory__deduced" in lines
    pos = 0
    for line in lines:
        if line.startswith("v "):
            pos += 1
        if line.startswith("f "):
            assert all(0 < int(i) <= pos for i in line.split()[1:])


def test_correlated_evidence_does_not_count_duplicates_and_missing_is_explicit():
    cues = [
        {"source": "P1", "group": "roof-view", "property": "roof.kind", "value": "gable"},
        {"source": "P1-repeat", "group": "roof-view", "property": "roof.kind", "value": "gable"},
        {"source": "P2", "property": "width/depth", "value": [1.4, 1.8]},
        {"source": "P3", "property": "materials.brick", "value": True},
    ]
    good, bad = rank_candidates([specimen(), specimen(id="flat", roof={"kind": "flat"})], cues)
    assert (good["score"], bad["score"]) == (2, 0)
    assert good["missing"] == [{"source": "P3", "property": "materials.brick"}]
    assert len(bad["contradicted"]) == 1


def test_semantic_tracks_preserve_view_ambiguity_and_do_not_claim_geometry():
    first = {"view": "P1", "kind": "window", "descriptor": ["upper", "beside drain"], "side": "west"}
    second = first | {"view": "P2"}
    assert semantic_tracks([first, second])[0]["status"] == "proposed"
    assert not semantic_tracks([first, second])[0]["geometric_confirmed"]
    assert semantic_tracks([first, second | {"side": "north"}])[0]["status"] == "ambiguous"
    assert semantic_tracks([first, second, second])[0]["status"] == "ambiguous"
    assert semantic_tracks([first, {"view": "P2", "kind": "window"}]) == []


@pytest.mark.parametrize("value", [float("nan"), -2, 0, True])
def test_invalid_scale_is_rejected(value):
    with pytest.raises(ValueError):
        build_model(specimen(width=value))


def test_questions_require_plausible_materially_different_choices():
    from brickhouse.vision.building_mass import question_choices

    base = specimen()
    close = specimen(id="almost", width=10.4)
    flat = specimen(id="roof-flat", roof={"kind": "flat"})
    assert question_choices([base, close], []) == []
    question = question_choices([base, close, flat], [])[0]
    assert question["property"] == "roof.kind"
    assert question["abstention"] == "Je ne sais pas"
    listed = {choice["id"] for choice in question["options"]}
    assert "roof-flat" in listed and len(listed) == 2
    cue = {"source": "P1", "property": "roof.kind", "value": "gable", "weight": 2}
    assert question_choices([base, flat], [cue]) == []


def test_questions_flag_coupled_alternatives_without_faking_attribution():
    from brickhouse.vision.building_mass import question_choices

    base = specimen()
    flat = specimen(id="roof-flat", depth=9, roof={"kind": "flat"})
    question = question_choices([base, flat], [])[0]
    assert question["coupled"]
    assert {"roof.kind", "width/depth"} <= set(question["changed_properties"])
