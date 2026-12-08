"""One-view street / façade cross-section sensitivity, using external normalized observations.

Input JSON: wall_quad (ordered as hybrid_facades.rectify), curb (image points on
the street reference **near the wall**, not paint or the outer curb), paint
(optional image points), held (withheld point indices), baseline_rise
(vertical rise/eave height), quad_jitter (list of alternate quadrilaterals).
Do not use the reported interval as statistical confidence or a metric grade.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from brickhouse.vision.hybrid_facades import rectify


def review(input_data):
    q = input_data["wall_quad"]
    curb = input_data["curb"]
    held = sorted(set(input_data["held"]))
    sources = [q, *input_data.get("quad_jitter", ())]
    if (len(curb) < 4 or len(held) < 2 or min(held) < 0 or max(held) >= len(curb)
            or len(curb) - len(held) < 2):
        raise ValueError("need at least two fit and two distinct evaluation samples")
    train = sorted(set(range(len(curb))).difference(held))
    if not np.isfinite(input_data["baseline_rise"]):
        raise ValueError("baseline must be finite")

    def fit(quad):
        x, y = rectify(quad, curb).T
        if not np.isfinite(x).all() or not np.isfinite(y).all() or np.ptp(x[train]) < .1:
            raise ValueError("training span too short or projection invalid")
        k = float(np.dot(x[train], y[train]) / np.dot(x[train], x[train]))
        return k, x, y

    k, x, y = fit(q)
    baseline = float(input_data["baseline_rise"])
    sensitivity = [fit(s)[0] for s in sources]
    lo, hi = min(sensitivity), max(sensitivity)

    def evaluation(s):
        return [float(e) for e in 100 * np.abs(s * x[held] - y[held])]

    paint = None
    if input_data.get("paint"):
        _, band = rectify(q, input_data["paint"]).T
        if not np.isfinite(band).all():
            raise ValueError("invalid paint rectification")
        paint = {"height_over_eave": float(np.median(band)),
                 "spread_pct_eave": float(100*np.ptp(band)), "not_a_ground_reference": True}
    return {
        "fit_count": len(train), "held_count": len(held),
        "relative_rise": k, "basis": "one_view_conditional_rectification",
        "metric": False, "independent_view": False, "paint": paint,
        "quad_sensitivity_range": [lo, hi], "baseline_in_range": lo <= baseline <= hi,
        "baseline_error_pct_eave": evaluation(baseline),
        "candidate_error_pct_eave": evaluation(k),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("observations", type=Path)
    p.add_argument("report", type=Path)
    a = p.parse_args()
    a.report.write_text(json.dumps(review(json.loads(a.observations.read_text())), indent=2)+"\n")
