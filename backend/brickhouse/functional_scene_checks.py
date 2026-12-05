"""Role-specific questions over Scene V2, independent of evidence for the role.

A check marked met only describes the modeled relationship it names. It does
not verify role identity, structural strength, regulatory compliance or photos.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .photo_scene_v2_inspection import (
    _DIRS,
    _SIDES,
    _bounds,
    _overlap,
    _point_in,
    _safe_shape,
    _touched_wall,
    _values,
    _wall_xy,
    inspect_photo_scene,
)

Status = Literal["met", "violated", "unknown"]


@dataclass(frozen=True)
class Check:
    code: str
    status: Status
    message: str


_ALIASES = {"platform": "terrace", "stair": "staircase"}


def _record(code, findings, errors, unknowns, ready, yes, uncertain):
    matches = [f for f in findings if f.code in errors and f.severity == "error"]
    if matches:
        return Check(code, "violated", "; ".join(f.reason for f in matches))
    matches = [f for f in findings if f.code in unknowns]
    if matches or not ready:
        return Check(code, "unknown", "; ".join(f.reason for f in matches) or uncertain)
    return Check(code, "met", yes)


def check_object(scene, object_id: str, role: str, *, tolerance: float = 0.02,
                 geometry_findings=None) -> tuple[Check, ...]:
    """Test role requirements without changing the scene.

    Optionally reuse inspection findings from this same scene and tolerance.
    """
    role = _ALIASES.get(role, role)
    if role in {"ramp", "intermediate_landing"}:
        return (Check("ROLE_UNSUPPORTED", "unknown", "V2 cannot independently test this role in its current representation."),)
    if role not in {"staircase", "terrace", "balcony", "landing", "window", "cabinet", "ventilation", "door"}:
        return (Check("ROLE_UNSUPPORTED", "unknown", "No functional checks defined for this role."),)
    if not object_id or not _safe_shape(scene, {}):
        return (Check("OBJECT_UNRESOLVED", "unknown", "No usable Scene V2 object."),)

    stairs = scene.get("stairs", [])
    platforms = scene.get("platforms", [])
    facades = scene.get("facades", [])
    openings = [(facade, op) for facade in facades for op in facade.get("openings", [])]
    matches = [("staircase", s, {}) for s in stairs if s.get("stair_id") == object_id]
    matches += [("terrace", p, {}) for p in platforms if p.get("platform_id") == object_id]
    matches += [("facade_feature", op, facade) for facade, op in openings if op.get("opening_id") == object_id]
    if len(matches) != 1:
        return (Check("OBJECT_UNRESOLVED", "unknown", "Object is absent or not unique in the scene."),)
    kind, obj, facade = matches[0]
    expected = "terrace" if role in {"terrace", "balcony", "landing"} else (
        role if role == "staircase" else "facade_feature")
    if kind != expected:
        return (Check("MODEL_ROLE_COMPATIBILITY", "violated", "Declared geometry cannot represent this role in V2."),)

    findings = (inspect_photo_scene(scene, tolerance=tolerance).findings
                if geometry_findings is None else tuple(geometry_findings))
    own = [f for f in findings if f.object_id == object_id]
    bldg = scene.get("building", {})
    fp = _values(bldg.get("footprint", {}), "width_m", "depth_m")
    fp = fp if fp and min(fp) > 0 else None
    if role == "staircase":
        return _stairs(obj, platforms, openings, own, fp, tolerance)
    if expected == "terrace":
        checks = _terrace(obj, facades, bldg.get("levels", []), stairs, platforms, openings,
                          own, findings, fp, tolerance)
        if role == "balcony":
            return (*checks, Check("BALCONY_ATTACHMENT_MECHANISM", "unknown",
                                   "Facade contact alone does not establish a cantilever, anchorage or another bearing mechanism."))
        if role == "landing":
            return (*checks, Check("LANDING_ROUTE_CONTINUITY", "unknown",
                                   "A verified arrival alone does not establish an onward path or clear turning space."))
        return checks
    return _feature(role, obj, facade, bldg.get("levels", []), platforms, own, fp, tolerance)


def _stairs(stair, platforms, openings, own, fp, tolerance):
    flights = stair.get("flights", [])
    rise = _values(stair, "from_z_m", "to_z_m", "total_rise_m", "step_rise_m")
    run = _values(stair, "step_run_m")
    width = _values(stair, "width_m")
    check_steps = _record("STAIR_STEPS", own, {"STAIR_RISE"}, {"STAIR_UNRESOLVED"},
                         bool(rise and flights), "Step count and rise match the modeled elevation change.",
                         "Missing steps or endpoint elevations.")
    run_ready = bool(run and run[0] > 0 and width and width[0] > 0 and flights)
    if (run and run[0] <= 0) or (width and width[0] <= 0):
        check_run = Check("STAIR_RUN", "violated", "Step run and stair width must be positive.")
    else:
        check_run = _record("STAIR_RUN", own, {"STAIR_DIRECTION"}, {"STAIR_XY_UNKNOWN"}, run_ready,
                            "Positive width and run, with modeled straight segments.",
                            "Run length, width, or flight coordinates are missing.")
    junction = _record("STAIR_LANDING", own, {"STAIR_TURN_LANDING", "STAIR_JOINT_GAP"},
                       {"STAIR_XY_UNKNOWN", "STAIR_JOINT_UNKNOWN"}, run_ready,
                       "One flight needs no intermediate landing, or the modeled flight endpoints connect.",
                       "Flight junctions cannot be checked.")
    target = stair.get("serves")
    deck = next((p for p in platforms if p.get("platform_id") == target), None)
    threshold = next((o for _, o in openings if o.get("opening_id") == target), None)
    target_ready = bool(run_ready and rise and (deck and _bounds(deck.get("footprint", {}))
                        and _values(deck, "top_z_m") or threshold and fp
                        and threshold.get("type") in {"DOOR", "FRENCH_DOOR"}))
    final = flights[-1] if flights else {}
    start = _values(final, "start_x_m", "start_y_m")
    direction = _DIRS.get(final.get("direction"))
    steps = final.get("steps")
    end = None
    if start and direction and run and type(steps) is int and 0 < steps <= 10000:
        end = tuple(start[i] + direction[i] * steps * run[0] for i in range(2))
    connection = _record("STAIR_DESTINATION", own,
                         {"STAIR_PLATFORM_GAP", "STAIR_NOT_A_DOOR", "STAIR_THRESHOLD_GAP"},
                         {"STAIR_XY_UNKNOWN", "STAIR_THRESHOLD_UNKNOWN"}, target_ready and check_steps.status == "met",
                         "Final flight centerline reaches the modeled access target at its elevation.",
                         "Destination, endpoint or target elevation is unresolved.")
    if target and any(f.code == "STAIR_TARGET" for f in own):
        connection = Check("STAIR_DESTINATION", "violated", "The explicitly named access target does not exist.")
    if deck and rise and (elevation := _values(deck, "top_z_m")) and abs(rise[1] - elevation[0]) > tolerance:
        connection = Check("STAIR_DESTINATION", "violated", "The platform and stair finish at different elevations.")
    if deck and end and width and direction and connection.status == "met":
        bounds = _bounds(deck.get("footprint", {}))
        contact_axis = 1 if direction[0] else 0
        edge = tuple(end[contact_axis] + sign * width[0] / 2 for sign in (-1, 1))
        interval = bounds[2:] if contact_axis else bounds[:2]
        if _overlap(interval, edge) <= tolerance:
            connection = Check("STAIR_DESTINATION", "violated", "No usable width is shared with the destination.")
        elif edge[0] < interval[0] - tolerance or edge[1] > interval[1] + tolerance:
            connection = Check("STAIR_DESTINATION", "unknown", "Only part of the modeled stair width overlaps its landing.")
    return (check_steps, check_run, junction, connection,
            _stair_start(stair, platforms, tolerance), _stair_protection(flights))


def _stair_start(stair, platforms, tolerance):
    """Check a local measured surface, never extrapolate a facade ground datum.

    Optional start_contact: footprint, z_m, provenance (GIVEN/PHOTO), and
    alternatives_ruled_out (explicit evidence excludes other access paths).
    """
    flights = stair.get("flights", [])
    point = _values(flights[0], "start_x_m", "start_y_m") if flights else None
    elev = _values(stair, "from_z_m")
    contact = stair.get("start_contact")
    if point and elev and isinstance(contact, dict) and contact.get("provenance") in ("GIVEN", "PHOTO"):
        surface = contact.get("footprint")
        bounds = _bounds(surface) if isinstance(surface, dict) else None
        height = _values(contact, "z_m")
        if bounds and height:
            if _point_in(bounds, point, tolerance) and abs(height[0] - elev[0]) <= tolerance:
                return Check("STAIR_START_CONTACT", "met", "The model starts on the evidenced local surface at its elevation.")
            other_path = any(
                (b := _bounds(platform.get("footprint", {}))) and _point_in(b, point, tolerance)
                and (z := _values(platform, "top_z_m")) and abs(z[0] - elev[0]) <= tolerance
                for platform in platforms
            )
            if contact.get("alternatives_ruled_out") is True and not other_path:
                return Check("STAIR_START_CONTACT", "violated",
                             "The start misses the evidenced access surface and no alternative approach is established.")
    return Check("STAIR_START_CONTACT", "unknown",
                 "Need local start coordinates and an evidenced surface; facade ground alone does not establish contact.")


def _stair_protection(flights):
    """Inspect explicit V2 side treatments, without compliance/height claims."""
    sides = [flight.get(side) for flight in flights for side in ("side_minus", "side_plus")]
    if sides and all(side in ("SOLID", "RAILING") for side in sides):
        return Check("STAIR_SIDE_PROTECTION", "met", "Both sides of every modeled flight have a declared protection; continuity and height are not checked.")
    if "OPEN" in sides:
        return Check("STAIR_SIDE_PROTECTION", "violated", "At least one stair side is explicitly open; alternative protection or exposure still requires inspection.")
    return Check("STAIR_SIDE_PROTECTION", "unknown", "One or more flight side treatments are not documented.")


def _terrace(deck, facades, levels, stairs, platforms, openings, own, findings, fp, tolerance):
    bounds = _bounds(deck.get("footprint", {}))
    z = _values(deck, "top_z_m", "thickness_m")
    host = deck.get("attached_facade")
    facade = next((f for f in facades if f.get("facade_id") == host), {})
    side = facade.get("side")
    slab = _record("TERRACE_SLAB", own, {"PLATFORM_THICKNESS"}, {"PLATFORM_SLAB_UNKNOWN"},
                   bool(bounds and z), "Modeled slab has positive footprint and thickness.",
                   "Slab envelope is incomplete.")
    wall = _record("TERRACE_WALL_CONTACT", own, {"PLATFORM_WALL_GAP"}, set(),
                   False, "", "The slab elevation or declared facade contact is not established.")
    # Existing inspector checks plan adjacency and checks vertical separation only
    # when fully specified. Absence of its error is not proof of shared geometry.
    if host and not facade:
        wall = Check("TERRACE_WALL_CONTACT", "violated", "The explicitly named facade does not exist.")
    elif bounds and fp and side in _SIDES:
        if not _touched_wall(bounds, side, fp, tolerance):
            wall = Check("TERRACE_WALL_CONTACT", "violated", "Slab does not reach the declared facade.")
        elif wall.status == "unknown":
            ranges = [_values(level, "floor_z_m", "height_m") for level in levels]
            if z and z[1] > 0 and ranges and all(r and r[1] > 0 for r in ranges) and any(
                _overlap((z[0] - z[1], z[0]), (r[0], r[0] + r[1])) > tolerance for r in ranges
            ):
                wall = Check("TERRACE_WALL_CONTACT", "met", "Slab shares a modeled facade edge at its elevation; fastening is not verified.")
            else:
                wall = Check("TERRACE_WALL_CONTACT", "unknown", "Slab reaches the facade in plan; the shared vertical envelope is not established.")
    ground = _values(facade, "ground_z_m")
    bearing = _record("TERRACE_BEARING", own,
                      {"FLOATING_PLATFORM", "MISSING_PLATFORM_SUPPORT", "SUPPORT_OUTSIDE_SLAB"},
                      {"SUPPORT_NOT_VERIFIABLE"}, False, "", "V2 cannot verify a load path.")
    if bearing.status == "unknown" and bounds and z and z[1] > 0 and ground:
        if z[0] < ground[0] - tolerance:
            bearing = Check("TERRACE_BEARING", "violated", "The modeled slab surface lies below the facade ground datum.")
        elif abs(z[0] - z[1] - ground[0]) <= tolerance:
            bearing = Check("TERRACE_BEARING", "unknown", "The slab bottom matches the facade ground datum, not a modeled ground plane under it.")
    access = _record("TERRACE_ACCESS", own, {"PLATFORM_ACCESS_TARGET"}, set(), False, "",
                     "Access must be checked at the actual stair or door, not inferred from proximity.")
    refs = deck.get("access_refs")
    if access.status == "unknown" and isinstance(refs, list):
        candidates = []
        for stair in stairs:
            ident = stair.get("stair_id")
            if ident in refs and stair.get("serves") == deck.get("platform_id"):
                check = _stairs(stair, platforms, openings, [f for f in findings if f.object_id == ident], fp, tolerance)
                status = {c.status for c in check if c.code in
                          {"STAIR_STEPS", "STAIR_RUN", "STAIR_LANDING", "STAIR_DESTINATION"}}
                candidates.append("violated" if "violated" in status else "unknown" if "unknown" in status else "met")
        for host, opening in openings:
            ident = opening.get("opening_id")
            if ident in refs and opening.get("type") in {"DOOR", "FRENCH_DOOR"}:
                check = _feature("door", opening, host, levels, [deck],
                                 [f for f in findings if f.object_id == ident], fp, tolerance)
                candidates.append(next(c.status for c in check if c.code == "DOOR_THRESHOLD"))
        if "met" in candidates:
            access = Check("TERRACE_ACCESS", "met", "A declared door or stair reaches this slab in the modeled geometry.")
        elif candidates and all(status == "violated" for status in candidates):
            access = Check("TERRACE_ACCESS", "violated", "None of the declared modeled stairs or doors reach this slab.")
    return slab, wall, bearing, access


def _feature(role, obj, facade, levels, platforms, own, fp, tolerance):
    side = facade.get("side")
    dimensions = _values(obj, "x_m", "width_m", "sill_above_floor_m", "height_m")
    geometry = _record("FACADE_FEATURE_LOCATION", own, {"OPENING_BOUNDS"},
                       {"OPENING_UNRESOLVED"}, bool(dimensions and fp and side in _SIDES),
                       "The modeled rectangle fits within its facade and level.",
                       "The location or dimensions of the facade rectangle are missing.")
    if role == "window":
        return geometry, Check("WINDOW_FUNCTION", "unknown", "A rectangle does not establish glazing, light or window operation.")
    if role == "cabinet":
        return geometry, Check("CABINET_FUNCTION", "unknown", "Cabinet depth, panel, opening clearance and purpose are not encoded in V2.")
    if role == "ventilation":
        return geometry, Check("VENTILATION_FUNCTION", "unknown", "Air path, grille details and connection to the interior are not encoded in V2.")

    access = Check("DOOR_THRESHOLD", "unknown", "No measured exterior surface at the modeled threshold.")
    level = next((l for l in levels if l.get("level_id") == obj.get("level_id")), {})
    floor = _values(level, "floor_z_m")
    if geometry.status == "met" and floor:
        x, width, sill, _ = dimensions
        threshold_z = floor[0] + sill
        ends = [_wall_xy(side, x + offset, fp) for offset in (0, width)]
        refs = [p for p in platforms if isinstance(p.get("access_refs"), list)
                and obj.get("opening_id") in p["access_refs"]]
        for p in refs:
            if p.get("attached_facade") != facade.get("facade_id"):
                continue
            bounds, top = _bounds(p.get("footprint", {})), _values(p, "top_z_m")
            if not (bounds and top):
                continue
            if (abs(top[0] - threshold_z) <= tolerance
                    and _touched_wall(bounds, side, fp, tolerance)
                    and all(_point_in(bounds, point, tolerance) for point in ends)):
                access = Check("DOOR_THRESHOLD", "met", "The referenced slab touches the full modeled threshold at its elevation.")
                break
        else:
            if refs and any(p.get("attached_facade") == facade.get("facade_id") and
                            _bounds(p.get("footprint", {})) and _values(p, "top_z_m") for p in refs):
                if all(p.get("attached_facade") == facade.get("facade_id") and
                       _bounds(p.get("footprint", {})) and _values(p, "top_z_m") for p in refs):
                    access = Check("DOOR_THRESHOLD", "violated", "No referenced slab aligns with the full modeled threshold.")
    return geometry, access, Check("DOOR_FUNCTION", "unknown", "Swing, clear passage and opening operation are not established by this rectangle.")
