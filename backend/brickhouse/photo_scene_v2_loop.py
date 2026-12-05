"""Bounded build → inspect → correct → rebuild loop for Scene V2 hypotheses."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from typing import Callable, Iterable

from .photo_scene_v2_inspection import Finding, inspect_photo_scene
from .photo_scene_v2_validation import number

VisualCheck = Callable[[dict], Iterable[Finding]]


def scene_digest(scene) -> str:
    payload = json.dumps(scene, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class Patch:
    index: int
    object_id: str
    field: str
    before: float
    after: float
    rule: str


def _proposals(scene, manifest, report, tolerance):
    # Derivations may be repaired, observations cannot. The manifest has to
    # name each permitted field; an object's coarse confidence is not consent
    # to overwrite individual measurements.
    derived = manifest.get("derived_fields", {})
    if not isinstance(derived, dict):
        return
    stairs = scene.get("stairs", [])
    ids = {x.get("stair_id") for x in stairs
           if sum(y.get("stair_id")==x.get("stair_id") for y in stairs)==1}
    flags = {(f.object_id, f.code) for f in report if f.severity=="error"}
    for i, s in enumerate(stairs):
        ident = s.get("stair_id")
        declared = derived.get(ident, [])
        if (not ident or ident not in ids or not isinstance(declared,list) or "total_rise_m" not in declared
                or s.get("provenance") in ("GIVEN", "PHOTO") or (ident, "STAIR_RISE") not in flags):
            continue
        a,b,r,h = (s.get(k) for k in ("from_z_m","to_z_m","total_rise_m","step_rise_m"))
        counts = [f.get("steps") for f in s.get("flights", [])]
        if not all(number(v) and abs(v)<=1e6 for v in (a,b,r,h)) or not counts or not all(
            type(n) is int and 0<n<=10000 for n in counts
        ):
            continue
        expected = abs(b-a)
        if expected>0 and h>0 and abs(sum(counts)*h-expected)<=tolerance and abs(r-expected)>tolerance:
            yield Patch(i, ident,"total_rise_m",r,expected,"stair_rise_from_endpoints_and_step_count")


def run_inspection_loop(scene, manifest=None, *, tolerance=0.02, max_iterations=5,
                        visual_check: VisualCheck | None = None, functional_review=None):
    if type(max_iterations) is not int or not 0<=max_iterations<=20:
        raise ValueError("max_iterations must be an integer between 0 and 20.")
    manifest = {} if manifest is None else manifest
    candidate = deepcopy(scene)

    def evaluate(model):
        geometric = inspect_photo_scene(model,manifest,tolerance)
        if any(f.code=="INVALID_STRUCTURE" for f in geometric.findings) or visual_check is None:
            visual = ()
        else:
            visual = tuple(visual_check(deepcopy(model)))
            if any(not isinstance(f,Finding) for f in visual):
                raise TypeError("visual_check must return Finding objects")
        functional = () if functional_review is None or any(
            f.code == "INVALID_STRUCTURE" for f in geometric.findings
        ) else tuple(functional_review.findings(model, geometry_findings=geometric.findings))
        return set(geometric.findings) | set(visual) | set(functional)

    def serial(findings):
        return [asdict(item) for item in sorted(findings,key=lambda f: (f.severity,f.code,f.object_id,f.reason))]

    first = found = evaluate(candidate)
    history = []
    rejected = set()
    stop = "iteration_limit"
    for _ in range(max_iterations):
        if not any(f.severity=="error" for f in found):
            stop = "no_detected_contradiction"
            break
        if any(f.code=="INVALID_STRUCTURE" for f in found):
            stop = "invalid_structure"
            break
        accepted = False
        for patch in _proposals(candidate, manifest, found, tolerance):
            if patch in rejected:
                continue
            if functional_review is not None and not functional_review.permits_patch(patch,candidate):
                history.append({"patch":asdict(patch),"accepted":False,
                                "reason":"functional_role_not_supported",
                                "before_sha256":scene_digest(candidate),"resolved":[],"introduced":[]})
                rejected.add(patch)
                continue
            trial = deepcopy(candidate)
            trial["stairs"][patch.index][patch.field] = patch.after
            after = evaluate(trial)
            removed, introduced = found-after, after-found
            target_resolved = any(f.code=="STAIR_RISE" and f.object_id==patch.object_id
                                  and f.severity=="error" for f in removed)
            accepts = target_resolved and not introduced
            history.append({
                "patch":asdict(patch), "accepted":accepts,
                "before_sha256":scene_digest(candidate),"candidate_sha256":scene_digest(trial),
                "resolved":serial(removed), "introduced":serial(introduced),
            })
            if accepts:
                candidate,found = trial,after
                accepted = True
                break
            rejected.add(patch)
        if not accepted:
            stop = "no_safe_patch"
            break
    return {
        "scene":candidate,
        "report":{
            "initial_findings":serial(first),"remaining_findings":serial(found),
            "iterations":history,"stop_reason":stop,"final_sha256":scene_digest(candidate),
            "visual_check":"provided" if visual_check else "not_run",
            **({"functional_reasoning":functional_review.report,
                "functional_checks":functional_review.inspect(candidate)
                if not any(f.code=="INVALID_STRUCTURE" for f in found) else {}}
               if functional_review is not None else {}),
            "photographic_status":"not_certified",
            "geometry_status":"contradicted" if any(f.severity=="error" for f in found) else
                "unresolved" if found else "consistent_within_checks",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene",type=Path)
    parser.add_argument("--manifest",type=Path)
    parser.add_argument("--functional-evidence",type=Path,help="Reviewed per-photo clues and visibility.")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--max-iterations",type=int,default=5)
    parser.add_argument("--visual-output",type=Path,help="Render and inspect five views of the diagnostic mesh.")
    opts=parser.parse_args()
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    scene=read(opts.scene)
    visual=None
    if opts.visual_output:
        from .photo_scene_v2_render import ModelRenderCheck
        visual=ModelRenderCheck(scene)
    functional=None
    if opts.functional_evidence:
        from .functional_reasoning import FunctionalSceneReview
        functional=FunctionalSceneReview(read(opts.functional_evidence))
    result=run_inspection_loop(scene,read(opts.manifest) if opts.manifest else None,
                               max_iterations=opts.max_iterations,visual_check=visual,
                               functional_review=functional)
    if opts.output.resolve() in {p.resolve() for p in (opts.scene,opts.manifest,opts.functional_evidence) if p}:
        parser.error("The result must not overwrite scene or measurement inputs.")
    if visual:
        visual(result["scene"])  # Report the accepted scene, never the last rejected candidate.
        visual.write(opts.visual_output)
    opts.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
