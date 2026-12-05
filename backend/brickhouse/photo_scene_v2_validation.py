"""Experimental Scene V2 geometry checks; no photographic certification."""
import math

def number(x):
    return abs(x) <= 1e6 if type(x) is int else type(x) is float and math.isfinite(x) and abs(x) <= 1e6

def validate_geometry(scene, manifest, tolerance=0.02):
    issues = []
    def fail(code, obj):
        issues.append({"code": code, "object": obj})
    if scene.get("schema_version") != "boldungo.scene.v2":
        fail("SCHEMA", "scene")
    if scene.get("units") != "meters":
        fail("UNITS", "scene")
    building = scene.get("building", {})
    footprint = building.get("footprint", {})
    width = footprint.get("width_m")
    for ref in manifest.get("reference_dimensions", []):
        if ref.get("what") == "front_facade_width":
            if not number(width) or not number(ref.get("value_m")) or abs(width-ref["value_m"]) > tolerance:
                fail("CONFIRMED_WIDTH", "building")
    levels = {x.get("level_id"): x for x in building.get("levels", [])}
    ids = set()
    def register(obj, key):
        ident = obj.get(key)
        if not ident or ident in ids:
            fail("MISSING_OR_DUPLICATE_ID", ident)
        ids.add(ident)
        return ident
    for facade in scene.get("facades", []):
        register(facade, "facade_id")
        span = facade.get("width_m")
        expected = width if facade.get("side") in ("FRONT", "BACK") else footprint.get("depth_m")
        if not number(span) or not number(expected) or abs(span-expected)>tolerance:
            fail("FACADE_WIDTH", facade.get("facade_id"))
        for op in facade.get("openings", []):
            ident = register(op, "opening_id")
            level = levels.get(op.get("level_id"), {})
            x,w,h,s = (op.get(k) for k in ("x_m","width_m","height_m","sill_above_floor_m"))
            if not all(number(v) for v in (x,w,h,s,span,level.get("height_m"))):
                fail("OPENING_UNRESOLVED", ident)
            elif min(w,h)<=0 or min(x,s)<-tolerance or x+w>span+tolerance or s+h>level["height_m"]+tolerance:
                fail("OPENING_BOUNDS", ident)
    for p in scene.get("platforms", []):
        ident = register(p, "platform_id")
        f = p.get("footprint", {})
        a,b,c,d = (f.get(k) for k in ("x_min_m","x_max_m","y_min_m","y_max_m"))
        if not all(number(v) for v in (a,b,c,d)) or a>=b or c>=d:
            fail("PLATFORM_FOOTPRINT", ident)
    for stair in scene.get("stairs", []):
        ident = register(stair, "stair_id")
        a,b,r,h = (stair.get(k) for k in ("from_z_m","to_z_m","total_rise_m","step_rise_m"))
        counts = [f.get("steps") for f in stair.get("flights", [])]
        if not all(number(v) for v in (a,b,r,h)) or not counts or not all(type(n) is int and 0<n<=10000 for n in counts):
            fail("STAIR_UNRESOLVED", ident)
        elif r<=0 or h<=0 or abs(abs(b-a)-r)>tolerance or abs(sum(counts)*h-r)>tolerance:
            fail("STAIR_RISE", ident)
    platforms = {p.get("platform_id"): p for p in scene.get("platforms", [])}
    openings = {o.get("opening_id"): o for f in scene.get("facades", []) for o in f.get("openings", [])}
    facades = {f.get("facade_id") for f in scene.get("facades", [])}
    for p in platforms.values():
        if p.get("attached_facade") not in facades:
            fail("PLATFORM_ATTACHMENT", p.get("platform_id"))
    for stair in scene.get("stairs", []):
        ident = stair.get("stair_id")
        target = stair.get("serves")
        if target not in platforms and target not in openings:
            fail("STAIR_TARGET", ident)
        if stair.get("attached_facade") not in facades:
            fail("STAIR_ATTACHMENT", ident)
        if target in platforms:
            z = platforms[target].get("top_z_m")
            end = stair.get("to_z_m")
            if not number(z) or not number(end) or abs(z-end)>tolerance:
                fail("STAIR_PLATFORM_LEVEL", ident)
        flights = stair.get("flights", [])
        directions = [f.get("direction") for f in flights]
        if any(d not in ("+x","-x","+y","-y") for d in directions):
            fail("STAIR_DIRECTION", ident)
        turns = sum(a != b for a,b in zip(directions,directions[1:]))
        if len(stair.get("landings", [])) < turns:
            fail("STAIR_TURN_LANDING", ident)
    return {"geometry_pass": not issues, "photo_pass": False, "issues": issues}
