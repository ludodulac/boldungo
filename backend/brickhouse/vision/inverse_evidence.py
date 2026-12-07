"""Conservative inference from identified, view-specific architectural cues.

This fuses observations supplied by an annotator or vision system; it does not
detect these observations or assume that a mark in a photograph is a surface.
All input concerns one pre-identified feature, not a whole building.
"""
from dataclasses import dataclass
from math import isfinite
from typing import Iterable, Literal


CueKind = Literal[
    "projected_contact", "contact_traced", "separation_traced",
    "dark_patch", "jamb_return", "recess_stop", "traversed_exit", "face_continuous",
]
Status = Literal["unknown", "provisional", "supported", "conflict"]

_KINDS = frozenset({
    "projected_contact", "contact_traced", "separation_traced", "dark_patch",
    "jamb_return", "recess_stop", "traversed_exit", "face_continuous",
})


@dataclass(frozen=True)
class Cue:
    view: str
    kind: CueKind
    tied_to_structure: bool = False
    # True only after tracing a finite, unobstructed witness to the target
    # structure. A pot, shadow, foreground pole, touching silhouettes, or
    # gray value alone cannot make this assertion.

    def __post_init__(self):
        if not self.view.strip() or self.kind not in _KINDS:
            raise ValueError("A cue requires a source view and known kind")


@dataclass(frozen=True)
class Finding:
    status: Status
    alternative: str | None
    views: tuple[str, ...]


def assess_feature(cues: Iterable[Cue]) -> dict[str, Finding]:
    """Fuse distinct views without counting repeated marks as new witnesses.

    contact_traced: shared finite contact traced to both components.
    separation_traced: visible interruption/gap between those same components.
    jamb_return: interior surface continues behind the mouth at a jamb.
    recess_stop: identifiable end wall/door physically across that same void.
    traversed_exit: trace from entrance, through that void, to a distinct exit.
    face_continuous: an identified flat face runs across the supposed mouth.

    The return only establishes some relief, not a complete route or a depth.
    Callers must associate features and views first; a second crop is not a
    distinct view. No metric length, load bearing or human clearance is inferred.
    """
    sources: dict[str, set[str]] = {k: set() for k in _KINDS}
    for cue in cues:
        if cue.tied_to_structure:
            sources[cue.kind].add(cue.view)

    def fuse(*alternatives: tuple[str, set[str]]) -> Finding:
        witnessed = [(name, views) for name, views in alternatives if views]
        if not witnessed:
            return Finding("unknown", None, ())
        if len(witnessed) > 1:
            return Finding("conflict", None, tuple(sorted(set.union(*(v for _, v in witnessed)))))
        name, views = witnessed[0]
        return Finding("supported" if len(views) >= 2 else "provisional", name, tuple(sorted(views)))

    contact = fuse(("shared_contact", sources["contact_traced"]), ("separate", sources["separation_traced"]))
    passage = fuse(
        ("recessed_stop", sources["recess_stop"]), ("through", sources["traversed_exit"]),
        ("no_opening_in_face", sources["face_continuous"]),
    )
    if sources["jamb_return"]:
        if passage.alternative == "no_opening_in_face":
            passage = Finding("conflict", None, tuple(sorted(set(passage.views) | sources["jamb_return"])))
        elif passage.status == "unknown":
            passage = fuse(("relief_without_confirmed_exit_or_stop", sources["jamb_return"]))
    return {"contact": contact, "passage": passage}


@dataclass(frozen=True)
class PoseAlternative:
    """One admissible focal/pose solution, not a repeated observation.

    lateral_offset is relative to the reference edge (e.g. deck's wall-side
    span), in common units across alternatives, with an explicit interval.
    A positive offset is chosen by the caller's coordinate convention.
    """
    label: str
    alignment: str
    lateral_offset: tuple[float, float]

    def __post_init__(self):
        lo, hi = self.lateral_offset
        if not self.label.strip() or not self.alignment.strip() or not all(isfinite(x) for x in (lo, hi)) or lo > hi:
            raise ValueError("An admissible pose needs a label, direction and finite ordered bounds")


def pose_consensus(poses: Iterable[PoseAlternative], *, relative_tolerance: float,
                   has_independent_scale: bool = False) -> dict:
    """Separate stable orientation from sizing under focal/pose uncertainty.

    Use the envelope (not the intersection): unresolved alternative camera
    solutions remain possible. No quantity in metres is returned.
    """
    if not isfinite(relative_tolerance) or relative_tolerance < 0:
        raise ValueError("Tolerance must be finite and nonnegative")
    poses = list(poses)
    if len({p.label for p in poses}) != len(poses):
        raise ValueError("Repeat hypotheses do not increase pose coverage")
    unknown = {"alignment": None, "offset_sign": None, "offset_envelope": None,
               "size_status": "unknown", "independent_scale": has_independent_scale}
    if len(poses) < 2:
        return unknown
    signs = {1 if p.lateral_offset[0] > 0 else -1 if p.lateral_offset[1] < 0 else 0 for p in poses}
    directions = {p.alignment for p in poses}
    lo, hi = min(p.lateral_offset[0] for p in poses), max(p.lateral_offset[1] for p in poses)
    return {
        "alignment": directions.pop() if len(directions) == 1 else None,
        "offset_sign": signs.pop() if len(signs) == 1 and 0 not in signs else None,
        "offset_envelope": (lo, hi),
        "size_status": "ambiguous" if hi - lo > relative_tolerance else "stable_relative",
        "independent_scale": has_independent_scale,
    }
