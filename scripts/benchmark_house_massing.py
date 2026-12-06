"""Whole-house, same-camera benchmark on real-house-5 (no camera calibration).

Run with python -m scripts.benchmark_house_massing --output NEW_DIRECTORY.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict, dataclass
import json
from math import atan, degrees, radians, tan
from pathlib import Path

from brickhouse.photo_scene_v2_inspection import _wall_xy
from brickhouse.photo_scene_v2_render import _box, _quad
from brickhouse.render_inspection import Camera, MeshObject, inspect_views, render_views
from brickhouse.scene.exterior_spatial_hypotheses import ExteriorVariant, build_exterior, _crosses_passage
from brickhouse.scene.massing_hypotheses import Footprint, REVIEW_ORDER, assembly_choices, transfer_inspection
from brickhouse.scene.models import ExteriorMaterial
from scripts.benchmark_exterior_spatial import BENCH, IDS, _write_obj, house_shell, read_scene


@dataclass(frozen=True)
class Trial:
    label: str
    shell: str
    annex: str


TRIALS = (
    Trial("00-reference-proxy", "source", "source"),
    Trial("01-width-only", "width", "source"),
    Trial("02-proportion-preserved", "front-ratio", "source"),
    Trial("03-separated-annex", "source", "front-adjacent"),
    Trial("04-mirrored-control", "source", "rear-adjacent"),
    Trial("05-split-stair-passage", "source", "split-routes"),
)

CAMERAS = (
    Camera("avant", (4.4, -26, 4.6), (4.4, 4.5, 4.2), 13, focal_px=865),
    Camera("cote-terrasse", (-27, 4.3, 5), (2, 4.3, 4.2), 13, focal_px=865),
    Camera("arriere-oblique", (-19, 26, 8), (2, 4.6, 3.9), 13, focal_px=915),
    Camera("cote-rue", (22, -21, 7), (3, 4.1, 4.0), 13, focal_px=900),
)


def _roof_and_envelope(scene, rule, stated_width):
    host, roof = scene["volumes"][0], scene["roofs"][0]
    w0, h0 = (host[x]["value"] for x in ("width", "height"))
    if rule not in {"source", "width", "front-ratio"}:
        raise ValueError(f"Unknown shell trial: {rule}")
    if rule != "source":
        # Explicit what-if only: change the frontal span, not the lateral
        # footprint, stair, exterior heights or any Survey measurements.
        f = stated_width/w0
        host["width"]["value"] = stated_width
        if rule == "width":
            # Keep ridge rise, not pitch, so width is the independent factor.
            roof["pitch_degrees"] = degrees(atan(tan(radians(roof["pitch_degrees"]))/f))
        else:
            host["height"]["value"] *= f
        for o in scene["openings"]:
            if o["facade"] in ("front", "rear"):
                o["offset_horizontal"] *= f
                o["width"] *= f
                if rule == "front-ratio":
                    o["offset_vertical"] *= f
                    o["height"] *= f
    w, h = (host[x]["value"] for x in ("width", "height"))
    rise = w/2*tan(radians(roof["pitch_degrees"]))
    return {"front_width_m": w, "wall_height_m": h, "reference_wall_height_m": h0,
            "wall_width_to_height": round(w/h, 5),
            "roof_rise_fraction_of_wall_height": round(rise/h, 5),
            "gable_pitch_deg_assumed": round(roof["pitch_degrees"], 5),
            "depth_m": host["depth"]["value"], "floors_described_not_measured": host["floors"]}


def _plan(platform):
    p = platform["position"]
    return Footprint(p["x"], p["x"]+platform["width"], p["y"], p["y"]+platform["depth"])


def _annex(scene, rule):
    platforms = {p["id"]: p for p in scene["platforms"]}
    stone = platforms[IDS.masonry]
    decks = [platforms[id_] for id_ in IDS.decks]
    hi = _plan(stone)
    ids = IDS
    if rule != "source":
        if rule not in {"front-adjacent", "rear-adjacent", "split-routes"}:
            raise ValueError(f"Unknown annex trial: {rule}")
        # Simplify into a single exposed deck, using existing span/projection
        # hypotheses. Hidden shape behind the landing is deliberately omitted.
        original, fragment = decks
        deck = deepcopy(original)
        x0 = min(_plan(p).x0 for p in decks)
        y = hi.y1 if rule == "rear-adjacent" else hi.y0-original["depth"]
        deck["position"].update(x=x0, y=y)
        deck["width"] = -x0
        deck["edges"] = {
            "x_max": deepcopy(original["edges"]["x_max"]),
            "x_min": deepcopy(fragment["edges"]["x_min"]),
        }
        scene["platforms"] = [p for p in scene["platforms"] if p["id"] not in IDS.decks]+[deck]
        ids = type(IDS)(IDS.masonry, (deck["id"],), IDS.flights, IDS.observed_wall)
        decks = [deck]

    stairs = {s["id"]: s for s in scene["stairs"]}
    flight = stairs[IDS.flights[-1]]
    if rule == "split-routes":
        # Separate the climbing approach near the wall from the covered
        # through-passage. Preserve the observed turn, rear crossing and heights.
        lane = hi.x1-float(flight["width"])/2-.05
        flight["start"]["x"] = flight["end"]["x"] = lane
        stairs[IDS.flights[0]]["end"]["x"] = lane
    parts, portal, metrics = build_exterior(
        scene, ids, ExteriorVariant("controlled-annex", True, 6, .45),
    )
    lo = tuple(_plan(p) for p in decks)
    transfer = transfer_inspection(hi, lo, stone["position"]["z"]-decks[0]["position"]["z"])
    if rule != "source":
        # Photo 4 gives a slab with a solid outer return rather than a solid
        # lower box. Fill only a bounded return segment, preserving the portal.
        # The visible profile and bearing remain distinct, neither certified.
        outer = MeshObject("massive-landing-provisional-outer-return",
                           _box(hi.x0, hi.x0+.16, hi.y0, hi.y1,
                                0., stone["position"]["z"]-stone["thickness"]), (211, 205, 190))
        # Near-end photo shows a solid outer parapet at the head of the stairs.
        # Only the outer edge is treated here; do not close route or timber step.
        rail = MeshObject("massive-landing-provisional-solid-parapet",
                          _box(hi.x0, hi.x0+.16, hi.y0, hi.y1,
                               stone["position"]["z"], stone["position"]["z"]+.75), (216, 208, 192))
        parts = tuple(p for p in parts if p.object_id!=IDS.observed_wall)+(outer, rail)
        # Represent the end aperture in the same orientation as the slab end;
        # use its outer side only in the distinct-route hypothesis.
        if rule == "split-routes":
            start, end = portal
            mid = (hi.x0+hi.x1)/2
            portal = ((start[0]+.16, *start[1:]), (mid, *end[1:]))
    # The photo comparison is qualitative. Rays audit the model;
    # they are not photo rays and cannot verify clear height.
    blocked = _crosses_passage(parts, portal)
    before = max(p.y1 for p in lo) <= hi.y0+1e-8
    passage_span = sorted(p[0] for p in portal)
    stair_half = float(flight["width"])/2
    stair_at_end = flight["end"]["x"]
    blocked_span = max(0., min(passage_span[1], stair_at_end+stair_half)-
                       max(passage_span[0], stair_at_end-stair_half))
    # A projected footprint check at one section, not longitudinal clearance.
    traces = {
        "timber_toward_front_of_masonry": before,
        "opening_probe_clear_at_end": blocked==0,
        "joint_conditions_met": before and blocked==0,
    }
    return parts, {
        "transfer": transfer, "open_passage_probe_blocked": blocked,
        "end_of_stair_landing_coverage": metrics["terminal_width_coverage_fraction"],
        "portal_end_projected_width_m": round(passage_span[1]-passage_span[0], 5),
        "stair_portal_plan_overlap_at_end_m": round(blocked_span, 5),
        "full_3d_through_clearance_verified": False,
        "timber_bearing": "post touches proxy; actual bearing and feet unverified",
        "photo_5_layout_check": traces,
        "terrace_footprints_m": [asdict(p) for p in lo], "landing_footprint_m": asdict(hi),
    }


def _opaque_opening_proxies(scene):
    """Make the same facade cuts readable in every panel; not window detailing."""
    host = scene["volumes"][0]
    fp = tuple(host[axis]["value"] for axis in ("width", "depth"))
    inward = {"FRONT": (0., .02), "BACK": (0., -.02), "LEFT": (.02, 0.), "RIGHT": (-.02, 0.)}
    for o in scene["openings"]:
        side = "BACK" if o["facade"] == "rear" else o["facade"].upper()
        x, z = o["offset_horizontal"], o["offset_vertical"]
        w, h = o["width"], o["height"]
        span = fp[0 if side in ("FRONT", "BACK") else 1]
        if not (0 <= x < x+w <= span and 0 <= z < z+h <= host["height"]["value"]):
            continue
        def point(offset, level):
            px, py = _wall_xy(side, offset, fp)
            dx, dy = inward[side]
            return px+dx, py+dy, level
        yield MeshObject("opening-proxy:"+o["id"],
                         _quad(point(x,z), point(x+w,z), point(x+w,z+h), point(x,z+h)),
                         (64, 77, 85))


def experiment(output=None):
    original, source = read_scene()
    reference = json.loads((BENCH/"scene-v2-test/manifest.json").read_text())
    width = next(d["value_m"] for d in reference["reference_dimensions"]
                 if d["what"]=="front_facade_width")
    materials = (
        ("cover", ExteriorMaterial.METAL, ("owner-zinc-description", "photos-1-2-eaves")),
        ("raised_deck", ExteriorMaterial.TIMBER, ("photo-3-boards", "photo-4-braces")),
        ("landing_over_void", ExteriorMaterial.MASONRY, ("photo-4-white-return-over-void",)),
    )
    entries = {}
    for trial in TRIALS:
        scene = deepcopy(original)
        shell_report = _roof_and_envelope(scene, trial.shell, width)
        shell, omitted = house_shell(scene)
        annex, annex_report = _annex(scene, trial.annex)
        geometry = (*shell, *_opaque_opening_proxies(scene), *annex)
        frames = render_views(geometry, CAMERAS, width=620, height=440)
        audit = inspect_views(geometry, CAMERAS, frames, width=620, height=440)
        if any(x0 <= 0 or y0 <= 0 or x1 >= f.width-1 or y1 >= f.height-1
               for f in frames for p in f.object_pixels if p.bounds_px
               for x0,y0,x1,y1 in (p.bounds_px,)):
            raise ValueError(f"Fixed camera clipped trial {trial.label}.")
        if not audit["render_consistent"]:
            raise ValueError("Frames did not come from the same experiment scene.")
        if output:
            for frame in frames:
                (output/f"{trial.label}-{frame.camera.view_id}.png").write_bytes(frame.image_png)
            _write_obj(output/f"{trial.label}.obj", geometry)
        entries[trial.label] = {
            "settings": asdict(trial), "shell": shell_report, "annex": annex_report,
            "render_consistent": audit["render_consistent"], "mesh_sha256": audit["scene_sha256"],
            "frames_sha256": {f.camera.view_id: f.image_sha256 for f in frames},
            "omissions": tuple(omitted)+("opaque opening markers, not modelled joinery", "chimney not in proxy", "terrain unresolved", "building ownership at rear unresolved"),
        }
    return {
        "source_sha256": source, "review_order": REVIEW_ORDER, "cameras": [asdict(c) for c in CAMERAS],
        "provenance": {
            "communicated_width_m": width, "canonical_width_confidence": "low/inferred",
            "photo_1": "broad front organisation; not a calibrated ratio",
            "photo_2": "long street elevation and eave; depth/grade not measured",
            "photo_3": "board/rail/post and side adjacency used for candidates",
            "photo_4": "white outer return and opening used for candidates",
            "photo_5": "qualitative check of ordering and aperture; known beforehand, no blind or metric guarantee",
            "regional_prior": "not used to infer material, pitch or dimension",
            "photos_registered_to_renders": False,
        },
        "assembly_reasoning": {role: dict(cues=cues, material=m.value,
                                          **asdict(assembly_choices(role, m, cue_ids=cues)))
                               for role, m, cues in materials},
        "trials": entries, "promoted_to_canonical": [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    opt = parser.parse_args()
    opt.output.mkdir(parents=True, exist_ok=False)
    report = experiment(opt.output)
    (opt.output/"report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    for label, item in report["trials"].items():
        print(label, item["shell"]["wall_width_to_height"], item["annex"]["transfer"],
              item["annex"]["photo_5_layout_check"])


if __name__=="__main__":
    main()
