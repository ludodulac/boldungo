"""Audit whether a trial geometrical edit protects the existing exterior functions.

Usage: python owner.py BASE_CHECKS.JSON TRIAL_CHECKS.JSON [--out RESULT.JSON]
Builder outputs are in arbitrary drawing units. This guard compares controls
with the same meaning; it does not determine the depth or exit of a passage.
"""
import argparse
import json
from pathlib import Path


def clear_count(rays):
    return sum(row[-1] is None for row in rays)


def inspect_trial(baseline, trial):
    base_fn, trial_fn = (v["functional"] for v in (baseline, trial))
    bf, tf = (v["openings"] for v in (base_fn, trial_fn))
    deck = trial_fn["deck_outline"]
    coords = trial_fn["coordinates"]
    fraction = None
    if len(deck) == 4:
        left, right = sorted((deck[1][0], deck[2][0]))
        if right > left:
            fraction = (right - coords["post"][0]) / (right - left)
    controls = {
        "opening_roles_preserved": set(tf) == set(bf) and all(tf[k]["role"] == bf[k]["role"] for k in bf),
        "oblique_shape_preserved": len(deck) == 4 and deck[2][0] < deck[3][0] and deck[2][1] == deck[1][1],
        "axis_preserved": trial["opening_axis"] == baseline["opening_axis"],
        "near_corner_support": fraction is not None and 0 < fraction <= .20,
        "beam_and_ground_contacts": all(
            trial[key] and baseline[key] and trial[key][1] == baseline[key][1] and abs(trial[key][0] - baseline[key][0]) < .02
            for key in ("post_ground", "post_beam")
        ),
        "continuous_steps": trial["upper_landing_plan_join"]
        and max(trial["stair_turn_height_gap"], trial["stair_upper_height_gap"]) < 1e-5,
    }
    rays = {
        "approach": [x["approach_clear_count"] for x in (baseline, trial)],
        "mouth_axis": [x["covered_mouth_clear_within_relative_0_9"] for x in (baseline, trial)],
        "portal_intended_lane": [clear_count(x["walkable_lane_rays"]) for x in (base_fn, trial_fn)],
        "under_timber": [clear_count(x["under_timber_rays"]) for x in (base_fn, trial_fn)],
    }
    return {
        "checks": controls,
        "sample_counts_baseline_trial": rays,
        "no_regression_in_checked_functions": all(controls.values()) and all(b >= a for a, b in rays.values()),
        "corner_setback_fraction": fraction,
        "scope": "sampled design geometry, not structural safety, physical scale or photographic proof",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("trial", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    rendered = json.dumps(inspect_trial(json.loads(args.baseline.read_text()), json.loads(args.trial.read_text())),
                          indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
