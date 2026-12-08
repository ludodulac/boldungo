"""Reapply independently reviewed public-photo answers without building an assumed threshold."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from brickhouse.vision.architectural_questions import apply_answers
from public_geometry import meshes


def replay(geometry, sheet):
    report=geometry["functional"]
    questions=report["exploratory_ambiguities"] if sheet["ranking"]=="exploratory" else report["ambiguities"]
    selections={q:a["answer"] for q,a in sheet["answers"].items()}
    rebuilt=apply_answers(questions,report["input_state"],selections)
    state=rebuilt["state"]
    base=geometry["patches"]
    assisted=deepcopy(base)
    affected=set(rebuilt["affected"])
    for patch in assisted:
        if patch["id"] in affected:
            latest=state["objects"][patch["id"]].get("role")
            if latest in {"door","french_door","window"}:
                patch["role"]=latest
    # Model-space support was never provided by the role answer alone.
    # Absence can only be fixed with actual reliable depth, not a closed proxy.
    initial={p["id"]:p for p in base}
    stats=dict(reviewed=len(selections),answered=sum(a is not None for a in selections.values()),
               semantic_changes=len(rebuilt["directly_changed"]),
               geometry_changes=sum(initial[p["id"]]["vertices"]!=p["vertices"] for p in assisted),
               changed_patch_role_count=sum(initial[p["id"]]["role"]!=p["role"] for p in assisted),
               unchanged_outside_affected=all(initial[p["id"]]==p for p in assisted if p["id"] not in affected))
    return stats,assisted


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry",type=Path)
    parser.add_argument("answers",type=Path)
    parser.add_argument("output",type=Path)
    a=parser.parse_args()
    source=a.geometry.read_bytes()
    geometry=json.loads(source)
    sheet=json.loads(a.answers.read_text())
    digest=hashlib.sha256(source).hexdigest()
    if sheet["geometry_sha256"]!=digest:
        parser.error("answers don't match the frozen geometry")
    stats,assisted=replay(geometry,sheet)
    a.output.mkdir(parents=True,exist_ok=True)
    meshes(a.output,assisted,geometry["groups"])
    (a.output/"replay.json").write_text(json.dumps({**stats,"frozen_geometry_sha256":digest,
        "reviewer_kind":"simulated responses from public photo inspection, not owner",
        "answer_sheet":sheet},indent=2,ensure_ascii=False)+"\n")


if __name__=="__main__":
    main()
