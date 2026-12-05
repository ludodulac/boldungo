"""Experimental, local profile discrimination on calibrated silhouette captures.

This is not a camera estimator. It assumes a locked Scene V2 frame, matched
orthographic cameras, and foreground distinguishable from a known backdrop.
No labels of stair/ramp or hand-marked regions are inputs to the pixel test.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .photo_scene_v2_inspection import _DIRS, _safe_shape, _values, inspect_photo_scene
from .photo_scene_v2_render import _quad, diagnostic_mesh
from .render_inspection import Camera, MeshObject, _digest, _prepare, _render
from .render_inspection import inspect_views

ROLES = ("ramp", "staircase")
_RGB = (112, 121, 145)


@dataclass(frozen=True)
class SilhouetteCapture:
    camera: Camera
    rgb: np.ndarray
    backdrop_rgb: tuple[int, int, int]
    holdout: bool = False


def _single_flight(scene, object_id):
    if not _safe_shape(scene, {}):
        raise ValueError("Invalid scene.")
    matches = [s for s in scene.get("stairs", []) if s.get("stair_id") == object_id]
    if len(matches) != 1:
        raise ValueError("Expected one uniquely identified unresolved access profile.")
    stair = matches[0]
    if stair.get("provenance") != "INFERRED" or len(stair.get("flights", [])) != 1 or stair.get("landings"):
        raise ValueError("Only one inferred straight flight without intermediate landings is supported.")
    flight, = stair["flights"]
    values = _values(stair, "from_z_m", "to_z_m", "total_rise_m", "step_rise_m", "step_run_m", "width_m")
    start = _values(flight, "start_x_m", "start_y_m")
    steps, direction = flight.get("steps"), flight.get("direction")
    if not values or not start or type(steps) is not int or not 2 <= steps <= 64 or direction not in _DIRS:
        raise ValueError("Unresolved flight dimensions.")
    low, high, rise, step, tread, width = values
    if not min(rise, step, tread, width) > 0 or high <= low or max(abs(v) for v in values + start) > 1e4:
        raise ValueError("Expected finite, ascending flight dimensions.")
    if abs(high-low-rise) > 1e-6 or abs(step*steps-rise) > 1e-6:
        raise ValueError("Resolve the elevation arithmetic before comparing profiles.")
    # Do not visualize this as a correction to a contradicted access route.
    findings = inspect_photo_scene(scene).findings
    if any(f.severity == "error" and f.object_id == object_id for f in findings):
        raise ValueError("The access route has a geometric contradiction.")
    return start, _DIRS[direction], low, step, tread, width, steps


def _profile(geometry, role):
    (x, y), (dx, dy), low, step, tread, width, steps = geometry
    run, rise = steps*tread, steps*step

    def p(u, side, z):
        return (x+dx*u-dy*side*width/2, y+dy*u+dx*side*width/2, low+z)

    def across(u0, z0, u1, z1):
        return _quad(p(u0,-1,z0), p(u1,-1,z1), p(u1,1,z1), p(u0,1,z0))

    # A solid envelope for inspection; it does not assert how the flight is built.
    tris = across(0,0,run,0) + across(run,0,run,rise)
    if role == "ramp":
        tris += across(0,0,run,rise)
        tris += tuple((p(0,s,0), p(run,s,0), p(run,s,rise)) for s in (-1,1))
    else:
        for i in range(steps):
            a,b,z = i*tread,(i+1)*tread,(i+1)*step
            tris += across(a,z-step,a,z) + across(a,z,b,z)
            for s in (-1,1):
                tris += _quad(p(a,s,0),p(b,s,0),p(b,s,z),p(a,s,z))
    return tris


def profile_mesh(scene, object_id, role):
    """Return one variant of the *same* scene, not a rescaled reconstruction."""
    if role not in ROLES:
        raise ValueError("Unsupported access profile.")
    geometry = _single_flight(scene, object_id)
    scene_mesh, omitted = diagnostic_mesh(scene)
    if not scene_mesh:
        raise ValueError("No reference mesh.")
    return (*scene_mesh, MeshObject("access:"+object_id, _profile(geometry, role), _RGB)), omitted


def _pixels(mesh, camera, width, height):
    objects = _prepare(mesh)
    return _render(objects, camera, _digest(objects), width, height, include_pixels=True)


def _silhouette(rgb, background):
    return np.max(np.abs(rgb.astype(np.int16)-np.asarray(background, dtype=np.int16)), axis=2) > 32


def probe_access_profile(scene, object_id, captures, *, baseline="ramp"):
    """Read each capture once; require two agreeing views and a separate check.

    Evaluate only pixels on which the profiles disagree, to prevent good
    walls/roof (identical for both) from drowning out the tiny stair signal.
    An unchanged region provides a conservative alignment/foreground guard.
    """

    if baseline not in ROLES:
        raise ValueError("Invalid baseline.")
    captures = tuple(captures)
    poses = {(c.camera.eye, c.camera.target, c.camera.span, c.camera.up) for c in captures}
    if (not 3 <= len(captures) <= 8 or any(type(c.holdout) is not bool for c in captures)
            or len(poses) != len(captures) or len({
        c.camera.view_id for c in captures
    }) != len(captures) or sum(c.holdout for c in captures) != 1):
        raise ValueError("Require 3–8 unique calibrated views, including exactly one holdout.")
    variants = {role: profile_mesh(scene, object_id, role) for role in ROLES}
    meshes = {role: variant[0] for role, variant in variants.items()}
    rows, views = [], {role: [] for role in ROLES}
    reference = None
    for capture in captures:
        rgb = capture.rgb
        background = capture.backdrop_rgb
        if (not isinstance(rgb,np.ndarray) or rgb.dtype != np.uint8 or rgb.ndim != 3
                or rgb.shape[2] != 3 or not (32 <= min(rgb.shape[:2]) <= max(rgb.shape[:2]) <= 1024)
                or len(background) != 3 or not all(type(v) is int and 0 <= v <= 255 for v in background)):
            raise ValueError("Expected uint8 RGB captures and a known RGB backdrop.")
        h,w = rgb.shape[:2]
        if reference is not None and reference != (w,h):
            raise ValueError("Captures must use the same raster dimensions.")
        reference = (w,h)
        observed = _silhouette(rgb, background)
        predicted = {}
        for role, mesh in meshes.items():
            view, _, labels = _pixels(mesh, capture.camera, w, h)
            views[role].append(view)
            predicted[role] = labels != 0
        changed = predicted["staircase"] ^ predicted["ramp"]
        shared_foreground = predicted["staircase"] & predicted["ramp"]
        shared_union = (~changed) & (observed | shared_foreground)
        alignment = np.count_nonzero(observed & shared_foreground) / max(1, np.count_nonzero(shared_union))
        pixels = int(np.count_nonzero(changed))
        residual = {r: int(np.count_nonzero((m ^ observed) & changed)) for r,m in predicted.items()}
        candidate = None
        if alignment >= 0.90 and pixels >= 24 and abs(residual["staircase"]-residual["ramp"])/pixels >= .25:
            candidate = min(residual, key=residual.get)
        rows.append({"view_id": capture.camera.view_id, "holdout": capture.holdout,
                     "common_foreground_iou": round(alignment, 4), "discriminating_pixels": pixels,
                     "residual_pixels": residual, "vote": candidate})
    training = {row["vote"] for row in rows if not row["holdout"] and row["vote"] is not None}
    votes = sum(row["vote"] is not None for row in rows if not row["holdout"])
    holdout = next(row["vote"] for row in rows if row["holdout"])
    selected = holdout if votes >= 2 and holdout and training == {holdout} else None
    results = {r: inspect_views(mesh, [c.camera for c in captures], views[r], width=w, height=h)
               for r, mesh in meshes.items()}
    audits_ok = all(r["render_consistent"] for r in results.values())
    if not audits_ok:
        selected = None
    return {"selected_role": selected, "status": "provisional" if selected else "unresolved",
            "baseline_role": baseline, "returned_render_role": selected or baseline,
            "geometry_changed": bool(selected and selected != baseline), "views": rows,
            "audit_ok": audits_ok, "scene_input_edited": False,
            "mesh_sha256": {r: views[r][0].scene_sha256 for r in views},
            "retained_scene_findings": [asdict(f) for f in inspect_photo_scene(scene).findings],
            "proxy_omissions": sorted({gap for _, gaps in variants.values() for gap in gaps
                                       if gap != "stairs: outside this proxy" or len(scene.get("stairs", [])) > 1} |
                                      {"Access profile is a solid envelope; supports and protections are not certified."}),
            "photographic_status": "not_certified"}, views


def profile_obj(scene, object_id, role):
    """Wavefront diagnostic export, with Z up and metres matching Scene V2."""
    mesh, _ = profile_mesh(scene, object_id, role)
    lines = ["# BOLDUNGO provisional profile; diagnostic only",
             "# Coordinates: Z up, metres; supports/protections may be omitted"]
    index = 1
    for obj in mesh:
        lines.append("o " + "".join(c if c.isalnum() or c in "_:-" else "_" for c in obj.object_id))
        for tri in obj.triangles:
            lines.extend("v " + " ".join(format(v,".10g") for v in point) for point in tri)
            lines.append(f"f {index} {index+1} {index+2}")
            index += 3
    return "\n".join(lines)+"\n"


def main():
    """Compare RGB captures against a single unresolved Scene V2 access route."""
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("scene",type=Path)
    parser.add_argument("object_id")
    parser.add_argument("manifest",type=Path,help="Calibrated orthographic camera and backdrop for each image.")
    parser.add_argument("--output",type=Path,required=True,help="New directory for renders and decision JSON.")
    args = parser.parse_args()
    try:
        import cv2
    except ImportError:
        parser.error("Install the optional opencv-python-headless package to read images.")
    if args.output.exists():
        parser.error("Output directory must not already exist.")

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    manifest = read(args.manifest)
    if not isinstance(manifest,list) or not 3 <= len(manifest) <= 8:
        parser.error("The manifest must have 3–8 views.")
    captures = []
    for i, item in enumerate(manifest,1):
        rgb = cv2.imread(str(args.manifest.parent/item["image"]),cv2.IMREAD_COLOR)
        camera = Camera(str(i),tuple(item["eye"]),tuple(item["target"]),item["span"],
                        tuple(item.get("up",(0,0,1))))
        captures.append(SilhouetteCapture(camera, None if rgb is None else cv2.cvtColor(rgb,cv2.COLOR_BGR2RGB),
                                          tuple(item["backdrop_rgb"]),item.get("holdout",False)))
    scene = read(args.scene)
    result, views = probe_access_profile(scene,args.object_id,captures)
    args.output.mkdir(parents=True,exist_ok=False)
    for role, rendered in views.items():
        for view in rendered:
            (args.output/f"angle-{view.camera.view_id}-{role}.png").write_bytes(view.image_png)
    for role in ROLES:
        (args.output/f"candidate-{role}.obj").write_text(profile_obj(scene,args.object_id,role),encoding="utf-8")
    (args.output/"report.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
