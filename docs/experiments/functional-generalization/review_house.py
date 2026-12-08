"""Combine a local detector run with mesh-based estimates; no network calls."""
import argparse
import json
from pathlib import Path

from brickhouse.vision.detected_openings import opening_observations
from brickhouse.vision.evidence_questions import infer_architecture
from brickhouse.vision.proportion_evidence import Reference, scale_consensus

# Broad plausibility priors for a residential scene, not building standards.
PRIORS = [
    ("left_opening", "openings", 1.80, 2.25, .04),
    ("right_opening", "openings", 1.80, 2.25, .06),
    ("lower_rise", "stairs", .15, .22, .07),
    ("upper_rise", "stairs", .15, .22, .09),
    ("wood_guard", "guard", .80, 1.12, .10),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("detections", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    state, cues = opening_observations(json.loads(args.detections.read_text()))
    questions = infer_architecture(state, cues)
    h = json.loads(args.audit.read_text())["relative_dimensions"]
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/"opening-questions.json").write_text(json.dumps(questions,ensure_ascii=False,indent=2)+"\n")
    reports = {}
    for mode in ("strict","pose_sensitivity"):
        reports[mode] = scale_consensus(
            Reference(key,family,h[key],lo,hi,err if mode=="pose_sensitivity" else 0.)
            for key,family,lo,hi,err in PRIORS)
    reports["priors"] = PRIORS
    (args.output/"scale.json").write_text(json.dumps(reports,ensure_ascii=False,indent=2)+"\n")


if __name__ == "__main__":
    main()
