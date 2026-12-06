"""Owner choices for a future LEGO preview, never architectural evidence.

Profiles bind to an exact mesh revision. A different reconstruction must be
reviewed separately, even if it happens to reuse the same object IDs. The
result is a display mesh, not a physical brick model or a readiness verdict.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal

from brickhouse.render_inspection import MeshObject, scene_sha256

Choice = Literal["retain", "remove", "simplify", "modify"]


@dataclass(frozen=True)
class OwnerEdit:
    object_id: str
    choice: Choice
    reason: str
    replacement: MeshObject | None = None


@dataclass(frozen=True)
class LegoProfile:
    profile_id: str
    architecture_sha256: str
    edits: tuple[OwnerEdit, ...] = ()


@dataclass(frozen=True)
class LegoDisplay:
    profile_id: str
    architecture_sha256: str
    display_sha256: str
    meshes: tuple[MeshObject, ...]
    edits: tuple[OwnerEdit, ...]

    @property
    def kind(self) -> Literal["owner_lego_preview"]:
        return "owner_lego_preview"

    @property
    def architectural_evidence(self) -> Literal[False]:
        return False

    @property
    def assembly_validated(self) -> Literal[False]:
        return False


def _snapshot(mesh: MeshObject) -> MeshObject:
    # Normalize mutable sequence inputs instead of sharing vertex storage with
    # either the reconstruction or a draft editable profile.
    triangles = tuple(tuple(tuple(float(x) for x in p) for p in t) for t in mesh.triangles)
    return MeshObject(mesh.object_id, triangles, tuple(mesh.rgb))


def apply_lego_profile(architecture: Iterable[MeshObject], profile: LegoProfile) -> LegoDisplay:
    """Apply explicit choices by object ID; all other source objects stay visible.

    A replacement is explicit geometry in the source frame, not a guess about
    the real building. Removing a part may remove load-bearing geometry: the
    normal LEGO support, contact and parts checks still have to run downstream.
    """
    objects = tuple(architecture)
    source_sha = scene_sha256(objects)
    if source_sha != profile.architecture_sha256:
        raise ValueError("LEGO profile belongs to a different architecture revision")
    if not isinstance(profile.profile_id, str) or not profile.profile_id.strip():
        raise ValueError("LEGO profile ID must be non-empty")

    source = {obj.object_id: obj for obj in objects}
    edits: dict[str, OwnerEdit] = {}
    for edit in profile.edits:
        if edit.object_id not in source:
            raise ValueError(f"Unknown architecture object {edit.object_id!r}")
        if edit.object_id in edits:
            raise ValueError(f"Conflicting owner edits for {edit.object_id!r}")
        if not isinstance(edit.reason, str) or not edit.reason.strip():
            raise ValueError("Owner edits must state their reason")
        if edit.choice not in ("retain", "remove", "simplify", "modify"):
            raise ValueError(f"Unknown owner choice {edit.choice!r}")
        replacement = edit.replacement
        if edit.choice in ("simplify", "modify"):
            if replacement is None or replacement.object_id != edit.object_id:
                raise ValueError("A replacement must keep the original object ID")
            # Validate before snapshotting to reject unsupported numeric/color values.
            scene_sha256((replacement,))
            if edit.choice == "simplify" and len(replacement.triangles) > len(
                source[edit.object_id].triangles
            ):
                raise ValueError("A simplification cannot add triangles")
            replacement = _snapshot(replacement)
        elif replacement is not None:
            raise ValueError("Retain and remove do not accept replacement geometry")
        edits[edit.object_id] = OwnerEdit(edit.object_id, edit.choice, edit.reason, replacement)

    visible = []
    for obj in objects:
        edit = edits.get(obj.object_id)
        if edit is not None and edit.choice == "remove":
            continue
        visible.append(edit.replacement if edit and edit.replacement else _snapshot(obj))
    meshes = tuple(visible)
    if not meshes:
        raise ValueError("A LEGO preview needs at least one visible object")
    return LegoDisplay(
        profile.profile_id, source_sha, scene_sha256(meshes), meshes, tuple(edits.values())
    )


def independent_house_lego_profile(architecture: Iterable[MeshObject]) -> LegoProfile:
    """The owner's preference for the independent constructive house variants.

    Those variants already contain a plain, provisional rear envelope and
    gable. Retain them only as a closure; neither is an observed rear facade.
    This opt-in profile does not apply to other mesh families or projects.
    """
    objects = tuple(architecture)
    digest = scene_sha256(objects)
    ids = {obj.object_id for obj in objects}
    rear = {"rear-wall-envelope", "rear-gable"}
    if not rear <= ids or "candidate-stack-front-left" not in ids:
        raise ValueError("Expected an independent constructive house variant")
    closure = "Fermeture arrière simple et provisoire, sans valeur de constat architectural."
    chimney = "Choix du propriétaire pour cette maquette : rattachement de la cheminée incertain."
    return LegoProfile("independent-house-owner-v1", digest, (
        *(OwnerEdit(object_id, "retain", closure) for object_id in sorted(rear)),
        *(OwnerEdit(object_id, "remove", chimney) for object_id in (
            "candidate-stack-front-left", "candidate-stack-rear-unassigned",
        ) if object_id in ids),
    ))
