from dataclasses import replace
from pathlib import Path

import pytest

from brickhouse.render_inspection import Camera, MeshObject, render_views, scene_sha256
from brickhouse.scene.lego_personalization import (
    LegoProfile,
    OwnerEdit,
    apply_lego_profile,
    independent_house_lego_profile,
)


def part(object_id, *, z=0.0, count=2):
    tris = (
        ((0., 0., z), (1., 0., z), (1., 1., z)),
        ((1., 1., z), (0., 1., z), (0., 0., z)),
    )
    return MeshObject(object_id, tris[:count])


def test_explicit_choices_preserve_evidence_and_render_separate_digest():
    architecture = tuple(part(name) for name in ("wall", "deck", "stair", "stack", "roof"))
    digest = scene_sha256(architecture)
    stair = part("stair", count=1)
    roof = part("roof", z=.25)
    profile = LegoProfile("owner", digest, (
        OwnerEdit("wall", "retain", "keep appearance"),
        OwnerEdit("stack", "remove", "avoid uncertain details"),
        OwnerEdit("stair", "simplify", "fewer bricks", stair),
        OwnerEdit("roof", "modify", "owner choice", roof),
    ))
    preview = apply_lego_profile(architecture, profile)
    assert scene_sha256(architecture) == preview.architecture_sha256 == digest
    assert preview.display_sha256 != digest
    assert preview.meshes == (architecture[0], architecture[1], stair, roof)
    assert preview.edits == profile.edits
    assert preview.kind == "owner_lego_preview"
    assert preview.architectural_evidence is False
    assert preview.assembly_validated is False
    camera = Camera("preview", (2., 2., 2.), (0., 0., 0.), 2.)
    view, = render_views(preview.meshes, (camera,), width=64, height=64)
    assert view.scene_sha256 == preview.display_sha256


def test_generic_default_does_not_make_any_objects_disappear():
    architecture = (part("rear-wall-envelope"), part("candidate-stack-front-left"))
    digest = scene_sha256(architecture)
    preview = apply_lego_profile(architecture, LegoProfile("empty", digest))
    assert preview.meshes == architecture
    assert preview.edits == ()
    assert preview.display_sha256 == digest


def test_source_and_replacement_are_snapshotted():
    editable = [[[0, 0, 0], [1, 0, 0], [0, 1, 0]]]
    architecture = (MeshObject("wall", editable), part("roof"))
    new_editable = [[[0, 0, 1], [1, 0, 1], [0, 1, 1]]]
    edit = OwnerEdit("roof", "modify", "owner choice", MeshObject("roof", new_editable))
    digest = scene_sha256(architecture)
    preview = apply_lego_profile(architecture, LegoProfile("owner", digest, (edit,)))
    assert editable[0][0] == [0, 0, 0]
    editable[0][0][2] = .2
    new_editable[0][0][2] = .3
    assert preview.meshes[0].triangles[0][0] == (0, 0, 0)
    assert preview.meshes[1].triangles[0][0] == (0, 0, 1)
    assert scene_sha256(preview.meshes) == preview.display_sha256


@pytest.mark.parametrize("edits, error", [
    ((OwnerEdit("typo", "remove", "choice"),), "Unknown architecture object"),
    ((OwnerEdit("wall", "retain", "choice"), OwnerEdit("wall", "remove", "choice")),
     "Conflicting owner edits"),
    ((OwnerEdit("wall", "remove", ""),), "must state their reason"),
    ((OwnerEdit("wall", "invent", "choice"),), "Unknown owner choice"),
    ((OwnerEdit("wall", "modify", "choice", part("typo")),), "keep the original object ID"),
    ((OwnerEdit("wall", "simplify", "choice", part("wall")),), "cannot add triangles"),
    ((OwnerEdit("wall", "retain", "choice", part("wall")),), "do not accept replacement"),
    ((OwnerEdit("wall", "modify", "choice", part("wall", z=float("nan"))),), "finite"),
    ((OwnerEdit("wall", "remove", "choice"),), "at least one visible object"),
])
def test_invalid_choices_fail_without_touching_architecture(edits, error):
    architecture = (part("wall", count=1),)
    digest = scene_sha256(architecture)
    with pytest.raises(ValueError, match=error):
        apply_lego_profile(architecture, LegoProfile("owner", digest, edits))
    assert scene_sha256(architecture) == digest


def test_edit_must_be_reviewed_again_when_architectural_revision_changes():
    wall = part("wall")
    profile = LegoProfile("owner", scene_sha256((wall,)))
    with pytest.raises(ValueError, match="different architecture revision"):
        apply_lego_profile((replace(wall, rgb=(1, 2, 3)),), profile)


@pytest.mark.parametrize("style", ["visual", "constructive"])
def test_real_house_profile_only_changes_a_separate_preview(style):
    from scripts import reconstruct_constructive_house as constructive

    directory = Path(__file__).resolve().parents[2] / "frontend/benchmarks/real-house-5"
    originals = [directory / f"{i:02d}-original.jpg" for i in range(1, 6)]
    objects, _ = constructive.build(originals, style=style)
    source_sha = scene_sha256(objects)
    profile = independent_house_lego_profile(objects)
    preview = apply_lego_profile(objects, profile)
    assert scene_sha256(objects) == source_sha
    assert {obj.object_id for obj in objects} - {obj.object_id for obj in preview.meshes} == {
        obj.object_id for obj in objects if obj.object_id.startswith("candidate-stack-")
    }
    by_id = {obj.object_id: obj for obj in preview.meshes}
    assert by_id["rear-wall-envelope"] == next(
        obj for obj in objects if obj.object_id == "rear-wall-envelope"
    )
    assert by_id["rear-gable"].triangles
    assert all("provisoire" in edit.reason for edit in profile.edits if edit.choice == "retain")
    with pytest.raises(ValueError, match="constructive house"):
        independent_house_lego_profile((part("rear-wall-envelope"),))
