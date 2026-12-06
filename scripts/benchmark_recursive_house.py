"""Reproducible, blind recursive investigation and whole-house render cycles."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from brickhouse.render_inspection import Camera, _camera_basis, inspect_views, render_views
from brickhouse.scene.photo_investigation import Interval
from brickhouse.scene.recursive_photo_inquiry import ScaleEvidence, fuse_scale, investigate
from brickhouse.vision.photo_render_comparison import (
    compare_candidates, compare_view, mask_from_labels, render_label_evidence,
)
from brickhouse.vision.structural_landmarks import detect_dark_apertures
from scripts import benchmark_blind_house as blind
from scripts.benchmark_exterior_spatial import _write_obj
from scripts.investigate_street_photo import detect_exterior_cues, run_automatic

SIZE = (700, 315)
# Reviewed P3 thumbnail polygons, no physical dimension, no owner datum. The
# terrace includes the railing envelope, not the transparent gaps or the posts.
# Only the area with a legible building outline enters this proxy comparison.
P3 = {
    "visible": [(237, 13), (493, 13), (493, 229), (237, 210)],
    "silhouette": [(242, 40), (493, 20), (485, 40), (485, 233), (243, 233)],
    "walls": [(244, 44), (484, 30), (485, 233), (243, 233)],
    "roof": [(242, 38), (493, 20), (485, 31), (244, 44)],
    "terrace": [(262, 150), (444, 150), (477, 165), (473, 207), (269, 201)],
}
# Photo-space directions are hypotheses (base and upper edge of lower flight),
# not tread nosings. P5 remains unused in selecting any profile.
P3_STAIR = ((81, 252), (155, 204))
P5_STAIR = ((214, 572), (105, 452))
P3_UPPER_WINDOW = (275, 78)
PROFILES = {
    "initial": {},
    "small_test": {"start": .32, "rail_height": .075, "outreach": .27},
    "rail_return": {"return_rail": True, "balusters": 30},
    "rail_return_taller": {"return_rail": True, "balusters": 30, "rail_height": .17},
    "rail_return_lower": {"return_rail": True, "balusters": 30, "rail_height": .11},
    "rail_return_raised_deck": {"return_rail": True, "balusters": 30, "deck_height": .39},
    "rail_return_short": {"return_rail": True, "balusters": 30, "start": .11, "rail_height": .14},
    "rail_return_inset": {"return_rail": True, "balusters": 30, "outreach": .22},
    "rail_return_outboard": {"return_rail": True, "balusters": 30, "outreach": .34},
}


def polygon(points, size=SIZE):
    w, h = size
    a = np.zeros((h, w), np.uint8)
    cv2.fillPoly(a, [np.asarray(points, np.int32)], 1)
    return a.astype(bool)


def terrace_envelope(m):
    # Convex hull is an approximation for this one contiguous timber bay. It
    # must not be used for disconnected terraces or to fill holes in a building.
    points = np.column_stack(np.where(m))[:, ::-1].astype(np.int32)
    return polygon(cv2.convexHull(points).reshape(-1, 2), m.shape[::-1]) if len(points) > 2 else m


def wall_camera(wall, yaw, *, pitch=.04):
    h, d = wall["height"], wall["depth"]
    # Weak-perspective proxy, fit using only the two eave limits. Multiple
    # azimuths are carried forward because the exterior return is not calibrated.
    length = d / np.sqrt(1 + yaw*yaw)
    scale = 242 / length
    target = np.array([0., d/2.+13/scale, h-(SIZE[1]/2-36)/scale])
    offset = np.array([-20., -20*yaw, 20*pitch])
    return Camera("P3", tuple(target + offset), tuple(target), SIZE[1]/scale)


def project(camera, point, size=SIZE):
    _, target, _, right, up = _camera_basis(camera)
    vector = np.array(point)-target
    w, h = size
    return (w/2 + float(vector @ right) * h/camera.span,
            h/2 - float(vector @ up) * h/camera.span)


def photo_p3():
    masks = {k: polygon(v) for k, v in P3.items()}
    # The patch behind the railing is not directly visible as a continuous
    # surface. Compare like with like and omit the observed framed opening.
    masks["walls"] &= ~(masks["terrace"] | polygon(
        [(259, 52), (291, 50), (290, 105), (258, 104)]))
    return {**masks, "openings": {"side_upper": P3_UPPER_WINDOW}}


def model_p3(mesh, camera, wall, size=SIZE):
    evidence = render_label_evidence(mesh, camera, width=size[0], height=size[1])
    terrace = terrace_envelope(mask_from_labels(evidence, ("wood-rail", "wood-deck")))
    h, d = wall["height"], wall["depth"]
    pred = {"silhouette": mask_from_labels(evidence, "") | terrace,
            "terrace": terrace,
            "roof": mask_from_labels(evidence, "roof:"),
            "walls": mask_from_labels(evidence, ("facade:", "gable:"))}
    for label in evidence[0].object_pixels:
        if label.object_id == "upper-side-marker" and label.bounds_px:
            x0,y0,x1,y1=label.bounds_px
            pred["openings"]={"side_upper": ((x0+x1)/2, (y0+y1)/2)}
    pred["stairs"]=(project(camera, (-h*.42, d*1.28, 0), size),
                    project(camera, (-h*.17, d*1.28, h*.16), size))
    return evidence[0], pred


def _json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+"\n")


def whole_views(variants, out):
    size = (680, 470)
    for name, mesh in variants.items():
        frames = render_views(mesh, blind.CAMERAS, width=size[0], height=size[1])
        review = inspect_views(mesh, blind.CAMERAS, frames, width=size[0], height=size[1])
        if not review["render_consistent"]:
            raise ValueError(f"{name}: mismatched render revision")
        for frame in frames:
            if any(min(p.bounds_px[0], p.bounds_px[1]) <= 0
                   or p.bounds_px[2] >= size[0]-1 or p.bounds_px[3] >= size[1]-1
                   for p in frame.object_pixels if p.bounds_px):
                raise ValueError(f"{name}: view crops model")
            (out/f"{name}-{frame.camera.view_id}.png").write_bytes(frame.image_png)
        _write_obj(out/f"{name}.obj", mesh)
        yield name, {"scene_sha256": review["scene_sha256"], "views": {
            frame.camera.view_id: frame.image_sha256 for frame in frames},
            "visible_parapets_by_view": {
                f.camera.view_id: sum(p.object_id.startswith("stair-parapet") and p.visible_pixels > 0
                                      for p in f.object_pixels) for f in frames}}


def _scale(report, investigation):
    value = report["revised_width"]
    width = Interval(value["low"],value["center"],value["high"])
    gate = investigation["scale_gates"]
    evidence = [ScaleEvidence("opening", "front-opening-group", "residential-openings-FR",
                              "rectified-P1-height-and-aspect", width, True)]
    # Non-metric investigations do not fabricate an interval. Preserve them as
    # explicit withheld candidates even if another condition has been met.
    return {"fusion": fuse_scale(evidence), "environmental_routes_not_submitted": [
        {"family": k, "gate": gate.get(k), "why": "no_identified_metric_transfer_to_facade"}
        for k in ("utility_pole","curb","paint_band","terrain","gutter","construction","stair")],
        "note": "The aspect ratio and height reuse P1 and are one chain, not two independent rulers."}


def run(out, directory=blind.BENCH):
    prior = blind.build(directory=directory)
    _, paths = blind.read_blind(directory)
    automatic = run_automatic(directory)
    obs = automatic["observations"]
    obs["opening"] = {"aperture_candidate": True if any(
        prior["investigation"]["aperture_counts_local"].values()) else None}
    inquiry = investigate({family: {} for family in obs}, probe=lambda family, clue: obs.get(family, {}).get(clue))
    wall = prior["cycles"]["reviewed"]["wall"]
    regions = prior["front_regions"]
    ph = photo_p3()
    p3_candidates = automatic["views"]["3"]["candidates"]
    rail_candidate = next((v for v in p3_candidates["structure_edge"]
                           if (v.get("picket_probe") or {}).get("picket_candidate")), None)
    automatic_rail = None
    if rail_candidate:
        roof_candidate = p3_candidates["roof_edge"][0] if p3_candidates["roof_edge"] else None
        if roof_candidate and roof_candidate["length_px"] > 0:
            automatic_rail = {
                "rail_candidate_px": rail_candidate["length_px"],
                "roof_candidate_px": roof_candidate["length_px"],
                "apparent_span_ratio": rail_candidate["length_px"] / roof_candidate["length_px"],
                "status": "same-P3 corroboration only; candidates independently extracted, not independent metric evidence",
            }
    reports = {}
    for name, settings in PROFILES.items():
        mesh, _ = blind.model(wall, regions, True, True, annex_variant=settings)
        reports[name] = []
        for i, yaw in enumerate((.11,.22,.33)):
            camera = wall_camera(wall, yaw)
            frame, pred = model_p3(mesh, camera, wall)
            rpt = compare_view(ph, pred, projection="proxy", partition="fit",
                               view_id=f"P3-pose-{i}", alignment_id=f"fixed-eaves-yaw-{yaw}",
                               photo_source_id=prior["photo_sha256"][2], coverage_tolerance=.012)
            reports[name].append(rpt)
            if i == 1:
                (out/f"proxy-P3-{name}.png").write_bytes(frame.image_png)
    def terrace_loss(name):
        return median(r["metrics"]["terrace"]["loss"] for r in reports[name])
    def non_regressing(name):
        for old, current in zip(reports["initial"],reports[name],strict=True):
            prev, new = old["metrics"], current["metrics"]
            if new["terrace"]["loss"] >= prev["terrace"]["loss"]:
                return False
            if any(new[key]["status"] != "scored" or new[key]["loss"] > ref["loss"] + .005
                   for key, ref in prev.items() if ref["status"] == "scored"):
                return False
        return True
    winner = min((n for n in PROFILES if n not in ("initial","small_test") and non_regressing(n)),
                 key=terrace_loss, default="initial")
    chosen = PROFILES[winner]
    invalid_holdout = compare_view({"stairs": P5_STAIR}, {}, projection="unknown", partition="holdout",
                                   view_id="P5", photo_source_id=prior["photo_sha256"][4])
    variants={name: blind.model(wall,regions,True,True,annex_variant=p)[0] for name,p in (
        ("00-ee55c3f", {}),("01-terrace-variant",chosen),("02-parapet-variant",{**chosen,"stair_parapets":True}))}
    full = dict(whole_views(variants,out))
    # P5 independently supports the presence of side walls but not their size.
    # Require exact persistence of the core building geometry through all cycles.
    def core(parts):
        return tuple(p for p in parts if p.object_id.startswith(
            ("facade:", "roof:", "gable:", "display-front-proxy", "upper-side-marker")))
    if any(core(mesh) != core(variants["00-ee55c3f"]) for mesh in variants.values()):
        raise ValueError("An exterior comparison unexpectedly changed the main building")
    _, side_pred = model_p3(variants["01-terrace-variant"], wall_camera(wall, .22), wall)
    direction = compare_view({"stairs": P3_STAIR}, {"stairs": side_pred["stairs"]},
                             projection="proxy", partition="fit")["metrics"]["stair_direction"]
    return {
        "mode": "no_owner_dimensions", "owner_measurements_used": 0,
        "photo_sha256": prior["photo_sha256"], "blind_width": prior["revised_width"],
        "automatic": automatic,"investigation": inquiry,"scale": _scale(prior,inquiry),
        "visual": {"provenance":"reviewed P3 2D polygons and ordered stair cue; no metric pose",
                   "fit": reports, "auto_p3_rail_span": automatic_rail, "median_terrace_loss": {n:terrace_loss(n) for n in PROFILES},
                   "preferred_fit_only": winner, "width_height_depth_unchanged": wall,
                   "holdout": invalid_holdout,
                   "gate": compare_candidates([*reports["initial"],invalid_holdout],
                                              [*reports[winner],invalid_holdout]),
                   "stair_direction_remaining": direction,
                   "parapets":"P5 shows side walls independently of terrace fit; schematic, no tread count",
                   "unresolved": ["alignment across all photos", "true side wall plan and ground elevation",
                                  "shared camera for P5", "stair turn orientation and height",
                                  "openings behind plants or railing", "exact wall/roof interfaces"]},
        "whole_views": full, "canonical_scene_changed": False,
    }


def external(path):
    rgb = cv2.imread(str(path), cv2.IMREAD_COLOR)
    im = None if rgb is None else cv2.cvtColor(rgb, cv2.COLOR_BGR2GRAY)
    if im is None:
        raise ValueError("Unreadable external photograph")
    # Same detector as the five-photo baseline, no targeting/personal data and
    # no scene reused. Raw detections are a transfer check, not precision/recall.
    rows = detect_dark_apertures(im)
    cues = detect_exterior_cues(rgb)
    obs = {"opening":{"aperture_candidate":True if rows else None}}
    return {"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "width_height_px":list(im.shape[::-1]),"aperture_proposals":len(rows),
            "candidate_counts": {k: len(v) for k,v in cues.items() if isinstance(v,list)},
            "retained_shaft_repetitions":sum(bool((v["crossbar_probe"] or {}).get("repeat_candidate"))
                                          for v in cues["parallel_pairs"]["utility_pole_or_pipe"]),
            "retained_picket_repetitions":sum(bool((v.get("picket_probe") or {}).get("picket_candidate"))
                                         for v in cues["structure_edge"]),
            "paired_candidates": {k: len(v) for k,v in cues["parallel_pairs"].items()},
            "hypotheses": investigate(obs)["hypotheses"]["opening"],
            "blind_metric_reconstruction_validated":False}


def comparison(out):
    names=("00-ee55c3f","01-terrace-variant","02-parapet-variant")
    captions=("Avant ee55c3f","Variante 1 : terrasse","Variante 2 : parapets")
    for selected,titles,name in ((names[:2],captions[:2],"01-terrasse"),
                                 (names[1:],captions[1:],"02-parapets")):
        im=Image.new("RGB",(1020,1020),"#f5f6f8")
        draw=ImageDraw.Draw(im)
        font=ImageFont.truetype("DejaVuSans.ttf",21)
        for col,title in enumerate(titles):
            draw.text((col*510+22,15),title,font=font,fill="#28323b")
        for row, view in enumerate(("terrasse","arriere","facade","rue")):
            pair=[Image.open(out/f"{n}-{view}.png").convert("RGB") for n in selected]
            coords=[np.argwhere(np.any(np.asarray(tile) != (245,246,248),axis=2)) for tile in pair]
            both=np.concatenate(coords)
            y0,x0=both.min(axis=0)-12
            y1,x1=both.max(axis=0)+13
            for col,tile in enumerate(pair):
                tile=tile.crop((x0,y0,x1,y1))
                tile.thumbnail((456,218))
                im.paste(tile,(col*510+(510-tile.width)//2,66+row*241))
                draw.text((col*510+22,47+row*241),view,font=font,fill="#535c66")
        im.save(out/f"comparatif-{name}.webp",quality=87)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="mode",required=True)
    b=modes.add_parser("build")
    b.add_argument("--output",type=Path,required=True)
    s=modes.add_parser("score")
    s.add_argument("--frozen",type=Path,required=True)
    s.add_argument("--output",type=Path,required=True)
    e=modes.add_parser("external")
    e.add_argument("--image",type=Path,action="append",required=True)
    e.add_argument("--output",type=Path,required=True)
    opt=parser.parse_args()
    if opt.mode=="external":
        _json(opt.output,{p.stem:external(p) for p in opt.image})
    elif opt.mode=="build":
        opt.output.mkdir(parents=True,exist_ok=False)
        _json(opt.output/"blind-recursive.json",run(opt.output))
        comparison(opt.output)
    else:
        raw = opt.frozen.read_bytes()
        frozen = json.loads(raw)
        if frozen["mode"] != "no_owner_dimensions" or frozen["owner_measurements_used"] != 0:
            raise ValueError("Expected a frozen blind report")
        ref = json.loads((blind.BENCH/"scene-v2-test/manifest.json").read_text())
        owner = next(d["value_m"] for d in ref["reference_dimensions"] if d["what"]=="front_facade_width")
        w = frozen["blind_width"]
        _json(opt.output,{"frozen_sha256":hashlib.sha256(raw).hexdigest(),
                          "owner_width_m":owner,"absolute_error_m":abs(owner-w["center"]),
                          "interval_covers":w["low"]<=owner<=w["high"],
                          "other_dimensions_evaluated":False})


if __name__=="__main__":
    main()
