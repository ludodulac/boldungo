"""Reproduce the offline synthetic correction experiment (no photos or network)."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from brickhouse.photo_scene_v2_loop import run_inspection_loop
from brickhouse.photo_scene_v2_render import ModelRenderCheck

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visual-output",type=Path,help="New directory for all five render PNGs per test building")
    options=parser.parse_args()
    base=json.loads((ROOT/"tests/fixtures/photo_scene_v2_synthetic.json").read_text())
    manifest={"derived_fields":{"stair":["total_rise_m"]}}
    checks=[]
    for i,(w,d,rise,n) in enumerate(((6,8,1,5),(11,4,1.8,9),(3.8,12,2.4,12)),1):
        scene=deepcopy(base)
        scene["building"]["footprint"].update(width_m=w,depth_m=d)
        scene["facades"][0]["width_m"]=w
        scene["stairs"][0].update(to_z_m=rise,total_rise_m=rise+0.38,flights=[
            {"steps":n,"direction":"+y","start_x_m":1,"start_y_m":-2-n*0.2}])
        scene["platforms"][0]["top_z_m"]=rise
        # A separate contradiction must survive on the last building.
        if i==3:
            scene["platforms"][0]["footprint"]["y_max_m"]=-0.5
            scene["platforms"][0]["supports"]=[]
        visual=ModelRenderCheck(scene)
        started=perf_counter()
        result=run_inspection_loop(scene, manifest, visual_check=visual)
        elapsed_ms=round((perf_counter()-started)*1000,1)
        report=result["report"]
        assert report["iterations"][0]["accepted"],report
        assert report["iterations"][0]["introduced"]==[]
        expected=deepcopy(scene)
        expected["stairs"][0]["total_rise_m"]=rise
        assert result["scene"]==expected
        visual(result["scene"])
        if options.visual_output:
            visual.write(options.visual_output/f"building-{i}")
        checks.append({
            "building":i,"footprint_m":[w,d],
            "before_errors":sum(f["severity"]=="error" for f in report["initial_findings"]),
            "after_errors":sum(f["severity"]=="error" for f in report["remaining_findings"]),
            "remaining_unknowns":sum(f["severity"]=="unknown" for f in report["remaining_findings"]),
            "remaining_errors":[f["code"] for f in report["remaining_findings"] if f["severity"]=="error"],
            "remaining_findings":report["remaining_findings"],
            "visual_consistent": visual.last_report["render_consistent"],"views":len(visual.last_views),
            "unchanged_mesh":visual.baseline_mesh==visual.last_report["scene_sha256"],
            "elapsed_ms":elapsed_ms,
        })
    print(json.dumps({"cases":checks,"median_ms":median(c["elapsed_ms"] for c in checks)},indent=2))


if __name__=="__main__":
    main()
