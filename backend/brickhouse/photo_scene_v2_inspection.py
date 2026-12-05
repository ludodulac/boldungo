"""Conservative inspection of the experimental metre-based photo Scene V2.

The existing V2 validator remains the structural baseline. This layer checks
what the geometry actually resolves; an unresolved observation is not a pass.
It does not certify load-bearing capacity or photographic fidelity.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import combinations
from math import hypot, radians, tan
from typing import Literal

from .photo_scene_v2_validation import number, validate_geometry

Severity = Literal["error", "unknown"]
_SIDES = {"FRONT", "BACK", "LEFT", "RIGHT"}
_DIRS = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}


@dataclass(frozen=True)
class Finding:
    code: str
    object_id: str
    severity: Severity
    reason: str


@dataclass(frozen=True)
class Inspection:
    findings: tuple[Finding, ...]

    @property
    def geometry_status(self) -> str:
        severity = {f.severity for f in self.findings}
        return "contradicted" if "error" in severity else "unresolved" if severity else "consistent_within_checks"

    def as_dict(self):
        return {
            "geometry_status": self.geometry_status,
            "photographic_status": "not_certified",
            "findings": [asdict(f) for f in self.findings],
        }


def _values(obj, *fields):
    vals = [obj.get(k) for k in fields]
    return tuple(vals) if all(number(v) and abs(v) <= 1e6 for v in vals) else None


def _bounds(val):
    v = _values(val, "x_min_m", "x_max_m", "y_min_m", "y_max_m")
    return v if v and v[0] < v[1] and v[2] < v[3] else None


def _overlap(a, b):
    return min(a[1], b[1]) - max(a[0], b[0])


def _xy_overlap(a, b, tol):
    return _overlap(a[:2], b[:2]) > tol and _overlap(a[2:], b[2:]) > tol


def _point_in(bounds, point, tol):
    x, y = point
    return bounds[0]-tol <= x <= bounds[1]+tol and bounds[2]-tol <= y <= bounds[3]+tol


def _wall(side, footprint):
    w, d = footprint
    return {"FRONT": (1, 0, w), "BACK": (1, d, w), "LEFT": (0, 0, d), "RIGHT": (0, w, d)}[side]


def _wall_xy(side, offset, footprint):
    w, d = footprint
    return {"FRONT": (offset, 0), "RIGHT": (w, offset),
            "BACK": (w-offset, d), "LEFT": (0, d-offset)}[side]


def _touched_wall(bounds, side, footprint, tol):
    axis, at, span = _wall(side, footprint)
    across, along = (bounds[2:], bounds[:2]) if axis else (bounds[:2], bounds[2:])
    return (any(abs(edge-at) <= tol for edge in across) and _overlap(along, (0, span)) > tol)


def _safe_shape(scene, manifest):
    """Minimum shape expected by the legacy validator; no coercion of evidence."""
    def object_list(src, key):
        seq = src.get(key, [])
        return isinstance(seq, list) and all(isinstance(v, dict) for v in seq)

    def identifiers(src, *keys):
        return all(src.get(k) is None or isinstance(src[k], str) for k in keys)

    if not isinstance(scene, dict) or not isinstance(manifest, dict):
        return False
    b = scene.get("building", {})
    if not isinstance(b, dict) or not isinstance(b.get("footprint", {}), dict):
        return False
    if not object_list(b, "levels") or not object_list(manifest, "reference_dimensions"):
        return False
    if not all(object_list(scene, k) for k in ("facades", "platforms", "stairs")):
        return False
    return (
        all(identifiers(l, "level_id") for l in b.get("levels", []))
        and all(identifiers(f, "facade_id", "side") and object_list(f, "openings")
                and all(identifiers(o, "opening_id", "level_id", "type") for o in f.get("openings", []))
                for f in scene.get("facades", []))
        and all(identifiers(p, "platform_id", "attached_facade") and isinstance(p.get("footprint", {}), dict)
                and object_list(p, "supports") for p in scene.get("platforms", []))
        and all(identifiers(s, "stair_id", "serves", "attached_facade")
                and object_list(s, "flights") and object_list(s, "landings")
                and all(identifiers(f, "direction") for f in s.get("flights", []))
                for s in scene.get("stairs", []))
    )


def inspect_photo_scene(scene, manifest=None, tolerance=0.02) -> Inspection:
    manifest = {} if manifest is None else manifest
    if not number(tolerance) or not 0 < tolerance <= 0.1:
        raise ValueError("Tolerance must be in (0, 0.1] metres.")
    found = {}

    def add(code, ident, why, severity: Severity = "error"):
        key = (code, str(ident or "scene"), severity, why)
        found[key] = Finding(code, key[1], severity, why)

    if not _safe_shape(scene, manifest):
        add("INVALID_STRUCTURE", "scene", "Malformed V2 containers or identifiers.")
        return Inspection(tuple(found.values()))

    for issue in validate_geometry(scene, manifest, tolerance)["issues"]:
        code = issue["code"]
        severity = "unknown" if code.endswith("_UNRESOLVED") else "error"
        add(code, issue["object"], "Existing V2 validation rule.", severity)

    b = scene.get("building", {})
    fp = _values(b.get("footprint", {}), "width_m", "depth_m")
    if not fp:
        add("FOOTPRINT_UNKNOWN", "building", "A horizontal reference dimension is unresolved.", "unknown")
    elif min(fp) <= 0:
        add("FOOTPRINT_NONPOSITIVE", "building", "Width and depth must both be positive.")
        fp = None
    levels = {}
    ranges = []
    for level in b.get("levels", []):
        ident = level.get("level_id")
        if not ident or ident in levels:
            add("LEVEL_ID", ident, "Level identifiers must be non-empty and unique.")
        levels[ident] = level
        dims = _values(level, "floor_z_m", "height_m")
        if dims is None:
            add("LEVEL_ELEVATION_UNKNOWN", ident, "Absolute floor and height are not both known.", "unknown")
        elif dims[1] <= 0:
            add("LEVEL_NONPOSITIVE", ident, "Level height must be positive.")
        else:
            ranges.append((ident, dims[0], dims[0]+dims[1]))
    for (a, lo, hi), (b_id, lo2, hi2) in combinations(ranges, 2):
        if _overlap((lo, hi), (lo2, hi2)) > tolerance:
            add("LEVEL_COLLISION", a, f"Occupied vertical ranges overlap: {b_id}.")
    wall_top = max((x[2] for x in ranges), default=None) if len(ranges) == len(levels) else None

    facades, openings, sides = {}, {}, set()
    for f in scene.get("facades", []):
        ident, side = f.get("facade_id"), f.get("side")
        facades[ident] = f
        if side not in _SIDES:
            add("FACADE_SIDE", ident, "Unknown facade axis.", "unknown" if side is None else "error")
        elif side in sides:
            add("FACADE_SIDE_DUPLICATE", ident, f"Multiple main facades on side {side}.")
        sides.add(side)
        rectangles = []
        for o in f.get("openings", []):
            oid = o.get("opening_id")
            openings[oid] = (f, o)
            v = _values(o, "x_m", "width_m", "sill_above_floor_m", "height_m")
            if not v or min(v[1], v[3]) <= 0:
                continue
            floor = _values(levels.get(o.get("level_id"), {}), "floor_z_m")
            rectangles.append((oid, o.get("level_id"), (v[0], v[0]+v[1]), (v[2], v[2]+v[3]), floor))
        for (a, la, xa, za, fa), (bo, lb, xb, zb, fb) in combinations(rectangles, 2):
            if la != lb:
                if fa is None or fb is None:
                    continue
                za = (za[0]+fa[0], za[1]+fa[0])
                zb = (zb[0]+fb[0], zb[1]+fb[0])
            if _overlap(xa, xb) > tolerance and _overlap(za, zb) > tolerance:
                add("OPENING_COLLISION", a, f"Opening interiors overlap: {bo}.")

    platforms = {p.get("platform_id"): p for p in scene.get("platforms", [])}
    stairs = {s.get("stair_id"): s for s in scene.get("stairs", [])}
    slabs = []
    for ident, p in platforms.items():
        bounds = _bounds(p["footprint"]) if "footprint" in p else None
        elev = _values(p, "top_z_m", "thickness_m")
        f = facades.get(p.get("attached_facade"), {})
        side = f.get("side")
        if elev is None:
            add("PLATFORM_SLAB_UNKNOWN", ident, "Slab elevation or thickness is absent.", "unknown")
        elif elev[1] <= 0:
            add("PLATFORM_THICKNESS", ident, "Slab thickness must be positive.")
        elif bounds:
            slabs.append((ident, bounds, (elev[0]-elev[1], elev[0])))
        if not (bounds and fp and side in _SIDES):
            add("SUPPORT_NOT_VERIFIABLE", ident, "Footprint or host coordinates are unresolved.", "unknown")
            continue
        ground = _values(f, "ground_z_m")
        vertical = None if not elev or not ranges or wall_top is None else (
            _overlap((elev[0]-elev[1], elev[0]), (min(x[1] for x in ranges), wall_top)) > tolerance)
        near_wall = _touched_wall(bounds, side, fp, tolerance)
        if not near_wall or vertical is False:
            add("PLATFORM_WALL_GAP", ident, "Declared slab and facade do not share an edge at the slab height.")
        supports = p.get("supports")
        positioned = []
        for i, support in enumerate(supports or []):
            point = _values(support, "x_m", "y_m")
            if point is None:
                continue
            positioned.append(point)
            if not _point_in(bounds, point, tolerance):
                add("SUPPORT_OUTSIDE_SLAB", ident, f"Support {i+1} is outside the slab footprint.")
        elevated = elev and ground and elev[0]-elev[1] > ground[0]+tolerance
        if elevated:
            if supports == [] and (not near_wall or vertical is False):
                add("FLOATING_PLATFORM", ident, "Raised slab has no declared supports, ground or wall contact.")
            elif supports and len(positioned)==len(supports) and not any(
                _point_in(bounds, x, tolerance) for x in positioned
            ) and (not near_wall or vertical is False):
                add("MISSING_PLATFORM_SUPPORT", ident, "No listed support beneath this detached slab.")
            else:
                add("SUPPORT_NOT_VERIFIABLE", ident, "V2 does not prove a continuous bearing path to ground.", "unknown")
        elif not elev or not ground:
            add("SUPPORT_NOT_VERIFIABLE", ident, "Terrain or slab bottom is unresolved.", "unknown")
        refs = p.get("access_refs")
        if isinstance(refs, list):
            for ref in refs:
                if not isinstance(ref, str) or (ref not in openings and ref not in stairs):
                    add("PLATFORM_ACCESS_TARGET", ident, "A declared access reference is absent.")
                elif ref in stairs and stairs[ref].get("serves") != ident:
                    add("PLATFORM_ACCESS_TARGET", ident, f"Stair {ref} serves a different target.")
    for (a, xa, za),(b_id, xb, zb) in combinations(slabs, 2):
        if _xy_overlap(xa, xb, tolerance) and _overlap(za, zb)>tolerance:
            add("PLATFORM_COLLISION", a, f"Solid slabs interpenetrate: {b_id}.")

    for ident, stair in stairs.items():
        runs, landings = stair.get("flights", []), stair.get("landings", [])
        v = _values(stair, "from_z_m", "to_z_m", "step_rise_m", "step_run_m")
        points = []
        if v and v[2] > 0 and v[3] > 0:
            sign = 1 if v[1]>v[0] else -1
            z = v[0]
            for f in runs:
                start = _values(f, "start_x_m", "start_y_m")
                steps, direction = f.get("steps"), f.get("direction")
                if not start or type(steps) is not int or not 0<steps<=10000 or direction not in _DIRS:
                    break
                dx,dy = _DIRS[direction]
                end = (start[0]+steps*v[3]*dx, start[1]+steps*v[3]*dy)
                z_end = z+sign*steps*v[2]
                points.append((start, end, z, z_end, direction))
                z = z_end
        if not points or len(points)!=len(runs):
            add("STAIR_XY_UNKNOWN", ident, "Flight endpoints cannot be derived from the supplied data.", "unknown")
        else:
            for i,(before, after) in enumerate(zip(points, points[1:]),1):
                _, end, _, z, direction = before
                start = after[0]
                if direction == after[4] and hypot(end[0]-start[0],end[1]-start[1]) <= tolerance:
                    continue
                if not any((bb:=_bounds(l)) and (zz:=_values(l,"z_m")) and abs(z-zz[0])<=tolerance
                           and _point_in(bb,end,tolerance) and _point_in(bb,start,tolerance) for l in landings):
                    if any(_bounds(l) is None or _values(l,"z_m") is None for l in landings):
                        add("STAIR_JOINT_UNKNOWN", ident, f"Landing geometry unresolved at junction {i}.", "unknown")
                    else:
                        add("STAIR_JOINT_GAP", ident, f"No landing connects both endpoints at junction {i}.")
            target = stair.get("serves")
            endpoint, end_z = points[-1][1:4:2]
            if target in platforms:
                target_bounds = _bounds(platforms[target].get("footprint", {}))
                if target_bounds and not _point_in(target_bounds, endpoint, tolerance):
                    add("STAIR_PLATFORM_GAP", ident, f"Final flight misses platform {target} horizontally.")
            elif target in openings:
                f, opening = openings[target]
                source = _values(opening, "x_m", "width_m", "sill_above_floor_m")
                level = _values(levels.get(opening.get("level_id"), {}), "floor_z_m")
                side = f.get("side")
                if opening.get("type") not in {"DOOR","FRENCH_DOOR",None}:
                    add("STAIR_NOT_A_DOOR", ident, f"Target {target} is not a door.")
                if not (fp and source and level and side in _SIDES):
                    add("STAIR_THRESHOLD_UNKNOWN", ident, "Door threshold coordinates are missing.", "unknown")
                else:
                    a = _wall_xy(side, source[0], fp)
                    bxy = _wall_xy(side, source[0]+source[1], fp)
                    if abs(end_z-level[0]-source[2])>tolerance or any(
                        not min(a[i],bxy[i])-tolerance<=endpoint[i]<=max(a[i],bxy[i])+tolerance for i in (0,1)
                    ):
                        add("STAIR_THRESHOLD_GAP", ident, f"Final flight does not reach the threshold of {target}.")

    roof = b.get("roof")
    if not isinstance(roof, dict):
        add("ROOF_UNKNOWN", "roof", "No roof geometry is available.", "unknown")
    else:
        rt = str(roof.get("type") or "").upper()
        ridge = roof.get("ridge_direction")
        pitch = _values(roof,"pitch_deg")
        if rt in {"GABLE","DOUBLE_SLOPE","TWO_SLOPES"}:
            if pitch and not 0 < pitch[0] < 90:
                add("ROOF_PITCH", "roof", "A gable pitch must be strictly between 0 and 90 degrees.")
            elif not fp or wall_top is None or ridge not in ("X","Y") or not pitch:
                add("GABLE_UNKNOWN", "roof", "Exact gable requires valid span, wall elevation, ridge axis and pitch.", "unknown")
            else:
                expected_sides = {"LEFT","RIGHT"} if ridge=="X" else {"FRONT","BACK"}
                rise = (fp[1] if ridge=="X" else fp[0])/2*tan(radians(pitch[0]))
                checked = set()
                gables = manifest.get("gable_profiles", [])
                for g in gables if isinstance(gables,list) else []:
                    if not isinstance(g,dict):
                        continue
                    side = g.get("side")
                    if g.get("provenance") not in ("GIVEN","PHOTO"):
                        continue  # Do not validate a generated guess against itself.
                    if side not in ("FRONT","BACK","LEFT","RIGHT"):
                        continue
                    z = _values(g,"ridge_z_m")
                    tol = _values(g,"tolerance_m")
                    if side not in expected_sides:
                        add("GABLE_WRONG_SIDE", side, "Observed gable is on an eaves facade for this ridge axis.")
                    if z and (g.get("provenance")=="GIVEN" or (tol and tol[0]>=tolerance)):
                        checked.add(side)
                        if abs(z[0]-wall_top-rise)>max(tolerance,tol[0] if tol else 0):
                            add("GABLE_ROOF_MISMATCH", side, "Observed gable apex does not meet the generated roof plane.")
                if not expected_sides <= checked:
                    add("GABLE_EVIDENCE_INCOMPLETE", "roof", "No quantified independent apex evidence for both gable ends.", "unknown")
        elif rt == "FLAT":
            candidates=manifest.get("gable_profiles",[])
            for g in candidates if isinstance(candidates,list) else []:
                if isinstance(g,dict) and g.get("side") in ("FRONT","BACK","LEFT","RIGHT") and g.get("provenance")=="GIVEN" and _values(g,"ridge_z_m"):
                    add("GABLE_ROOF_MISMATCH", g["side"], "Observed gable is incompatible with a flat roof.")
        else:
            add("ROOF_TYPE_UNCHECKED", "roof", "Roof type outside the exact gable/flat check.", "unknown")
    return Inspection(tuple(found[k] for k in sorted(found)))
