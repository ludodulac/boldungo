"""Generate and inspect five synthetic RGB captures, optionally export the before/after."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

from brickhouse.photo_scene_v2_render import _box, diagnostic_mesh
from brickhouse.render_inspection import Camera, MeshObject, _BACKGROUND, _png
from brickhouse.stair_profile_probe import SilhouetteCapture, _pixels, probe_access_profile

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    scene = json.loads((ROOT / "tests/fixtures/photo_scene_v2_synthetic.json").read_text())
    scene["stairs"][0]["flights"][0]["start_x_m"] = 1.5
    for side in ("BACK", "LEFT", "RIGHT"):
        scene["facades"].append({"facade_id":side.lower(),"side":side,
                                 "width_m":6 if side=="BACK" else 8,"ground_z_m":0,"openings":[]})
    return scene


def captures_for(scene, *, stairs=True, noise=2):
    # Independent reference: five stacked rectangular solids, not the probe's
    # extruded profile implementation. A wedge makes the negative control.
    base = diagnostic_mesh(scene)[0]
    lo, hi = 1.05, 1.95
    if stairs:
        tris = sum((_box(lo, hi, -3+i/5, -2, 0, (i+1)/5) for i in range(5)), ())
    else:
        a,b,c = (lo,-3,0),(lo,-2,0),(lo,-2,1)
        d,e,f = (hi,-3,0),(hi,-2,0),(hi,-2,1)
        tris = ((a,b,c),(d,e,f),(a,c,f),(a,f,d),(a,b,e),(a,e,d),(b,c,f),(b,f,e))
    truth = (*base, MeshObject("reference-access", tris, (52,81,91)))
    # Profile 1 deliberately offers little evidence. Other angles, including
    # the withheld side, carry independent evidence; no box is supplied.
    eyes = ((1.5,-11,0.5),(10,-3,1.3),(5,-7,4),(1.5,9,0.4),(-9,-2.5,1.0))
    rng = np.random.default_rng(42)
    for i,eye in enumerate(eyes, 1):
        cam = Camera(f"angle-{i}",eye,(1.5,-2.5,0.8),5)
        _, pixels, _ = _pixels(truth,cam,320,240)
        rgb = np.clip(pixels.astype(np.int16)+rng.integers(-noise,noise+1,size=pixels.shape),0,255).astype(np.uint8)
        yield SilhouetteCapture(cam,rgb,_BACKGROUND,holdout=i==5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New directory for renders, captures, comparison and JSON.")
    args = parser.parse_args()
    scene = fixture()
    captures = list(captures_for(scene))
    before = deepcopy(scene)
    report, views = probe_access_profile(scene, "stair", captures)
    ramp, _ = probe_access_profile(scene, "stair", captures_for(scene,stairs=False))
    assert scene == before and report["selected_role"] == "staircase" and ramp["selected_role"] == "ramp"
    if args.output:
        out = args.output
        out.mkdir(parents=True, exist_ok=False)
        for i, cap in enumerate(captures):
            (out/f"{cap.camera.view_id}-reference.png").write_bytes(_png(cap.rgb))
            for role in views:
                (out/f"{cap.camera.view_id}-{role}.png").write_bytes(views[role][i].image_png)
        # Three columns, same camera and crop: reference, ramp, steps.
        sheet = []
        for i, cap in enumerate(captures):
            from brickhouse.stair_profile_probe import profile_mesh
            panels = [cap.rgb] + [_pixels(profile_mesh(scene, "stair", role)[0],cap.camera,320,240)[1]
                                  for role in ("ramp","staircase")]
            sheet.append(np.concatenate(panels,axis=1))
        (out/"comparison.png").write_bytes(_png(np.concatenate(sheet,axis=0)))
        (out/"report.json").write_text(json.dumps({"stairs":report,"ramp_control":ramp},indent=2)+"\n")
    print(json.dumps({"stairs":report,"ramp_control":ramp},indent=2))


if __name__ == "__main__":
    main()
