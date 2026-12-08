"""Replay a local architectural answer file into a new parametric Blender plan."""
import argparse
import hashlib
import json
from pathlib import Path

from brickhouse.vision.architectural_questions import apply_answers, rank_questions


def read(path):
    return json.loads(path.read_text())


def assemble(plan, frozen, hypotheses, answers):
    ranked=rank_questions(hypotheses,frozen)
    patch=apply_answers(hypotheses,frozen,answers)
    return {
        "autonomous_plan": {**plan, "functional_state": frozen},
        "assisted_plan": {**plan, "functional_state": patch["state"]},
        "rebuild_scope": patch["affected"],
        "directly_changed": patch["directly_changed"],
        "ranked":ranked,
    }


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("plan","frozen","hypotheses","answers","output_dir"):
        p.add_argument(key,type=Path)
    a=p.parse_args()
    bundle=assemble(read(a.plan),read(a.frozen),read(a.hypotheses),read(a.answers))
    as_files={k:v for k,v in bundle.items() if k.endswith("_plan")}
    as_files["trace"]={k:v for k,v in bundle.items() if not k.endswith("_plan")}
    as_files["trace"]["frozen_sha256"]=hashlib.sha256(a.frozen.read_bytes()).hexdigest()
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for k,data in as_files.items():
        (a.output_dir/f"{k}.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
