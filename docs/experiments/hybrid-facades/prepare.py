"""Generate editable-scene inputs from independent photo elevations; no raw data in Git.

Usage: PYTHONPATH=backend python prepare.py LOCAL_OBSERVATIONS OUTPUT [--moge LOCAL_PLANES]
The local observations contain ordered wall quadrilaterals, apertures measured
in normalized image coordinates and independent width/height hypotheses.
"""
import argparse
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from brickhouse.vision.hybrid_facades import (
    Span, ViewLink, mount_rectangular, plane_aspect, rectify, view_islands,
)


def prepare(raw, normal_estimates, links):
    records, accepted = {}, {}
    for facade, row in raw.items():
        quad = row["quad"]
        spans = [Span(*s) for s in row["spans"]]
        for c in normal_estimates.get(facade, []):
            result = plane_aspect(quad, c["normal"], c["intrinsic_normalized"])
            # Store a failed rectangle test, rather than silently using its aspect.
            accepted.setdefault(facade, []).append({**result, "source": c["source"]})
            if result["rectangular"]:
                a = result["aspect"]
                spans.append(Span("depth_geometry", a, .86*a, 1.14*a, c["source"]))
        fields = {}
        for role, (x0, y0, x1, y1) in row["apertures"]:
            pts = rectify(quad, ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
            lo, hi = np.clip(np.min(pts, axis=0), .015, .985), np.clip(np.max(pts, axis=0), .015, .985)
            if np.min(hi-lo) < .024:
                raise ValueError(f"{facade}: invisible/degenerate aperture")
            fields.setdefault("openings", []).append([*lo, *hi, role])
        for lab in ("ridge", "edge_probes", "level_probes"):
            if lab in row:
                fields[lab] = rectify(quad, [row[lab]] if lab=="ridge" else row[lab]).tolist()
        records[facade] = {**fields, "spans": spans, "view": row["view"]}
    shell = mount_rectangular({k: r["spans"] for k, r in records.items()}, 6)
    groups, yes, maybe = view_islands(("p1","p2","p3","p4","p5"), links)
    return {
        "facades": {k:{**r,"spans":[asdict(s) for s in r["spans"]]} for k,r in records.items()},
        "shell": shell, "local_plane_checks": accepted, "view_islands": groups,
        "verified_local_links": [asdict(x) for x in yes],
        "proposed_view_links": [asdict(x) for x in maybe],
        "construction_status": "plausible_architecture_not_metric",
    }


def add_local_module(plan, prior, audit):
    """Use a dimensionless local cue without promoting coordinates or pose."""
    module = dict(prior)
    module.pop("mouth_span_to_visible_pier", None)
    if audit:
        from lift import relative_lintel_observation
        evidence = relative_lintel_observation(audit["landmarks"])
        if evidence["lateral_candidate"]:
            module["mouth_span_to_visible_pier"] = evidence["ratio_proposal"]
        plan["local_module_evidence"] = evidence
    plan["module"] = module
    return plan


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("observations",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--planes",type=Path)
    p.add_argument("--links",type=Path)
    p.add_argument("--module",type=Path,help="local editable design hypotheses")
    p.add_argument("--lift",type=Path,help="optional depth observations; never a world-position source")
    a=p.parse_args()
    output=prepare(json.loads(a.observations.read_text()),
                   json.loads(a.planes.read_text()) if a.planes else {},
                   [ViewLink(**r) for r in json.loads(a.links.read_text())] if a.links else [])
    add_local_module(output,json.loads(a.module.read_text()) if a.module else {},
                     json.loads(a.lift.read_text()) if a.lift else {})
    a.output.write_text(json.dumps(output,indent=2,ensure_ascii=False))
