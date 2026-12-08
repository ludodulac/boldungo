"""Hierarchical, reversible works over the progressive exterior model.

A work is a proposed composition, not a classifier or structural certificate.
Only component-level evidence is promoted; a label on a parent does not prove
its children, and an empty export does not prove photographically free space.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from math import hypot, isfinite
import re

from .architectural_grammar import CATALOGUE
from .building_mass import _mesh

_EVIDENCE = {"observed", "deduced", "assumed", "occluded", "unknown"}
_OCCUPANCY = {"solid", "free", "surface", "unknown", "occluded"}
_RELATIONS = {"supports", "founded_on", "joins", "guards", "bounds",
              "hosts", "opens_into", "drains_to", "approaches", "continues",
              "leaves_free", "covers", "aligns_with"}
_KINDS = {
    "porch": ("Protected approach or exterior sitting space", "roof on supports"),
    "turret": ("Projects an inhabitable or ornamental volume", "polygonal or curved volume"),
    "pediment": ("Terminates a façade composition beneath sloped roof edges", "triangular composition"),
    "roof": ("Covers and shelters the house", "roof envelope"),
    "opening": ("Potential light, air or access across a façade", "façade aperture"),
    "stair": ("Connects walkable levels", "one or more flights with level joins"),
    "landing": ("Provides a level continuation or turn", "horizontal slab and edges"),
    "passage": ("Provides a continuous free route", "bounded free space"),
    "terrace": ("Extends the walkable area beyond the wall", "platform with support and approach"),
    "facade": ("Defines the outer side of a building", "vertical wall assembly"),
    "volume": ("Defines an exterior volume", "envelope"),
}


def _key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}", value):
        raise ValueError(f"invalid hierarchy identifier: {value!r}")
    return value


def _generated_id(prefix, name):
    key = f"{prefix}-{name}"
    return key if len(key) <= 96 else key[:73] + "-" + sha256(key.encode()).hexdigest()[:22]


def _state(value):
    if not isinstance(value, str) or value not in _EVIDENCE:
        raise ValueError(f"invalid hierarchy status: {value!r}")
    return value


def _sources(value):
    if not isinstance(value, (tuple, list)) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError("evidence must be a sequence of nonempty source identifiers")
    return sorted(set(value))


def _number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"invalid finite local coordinate: {value!r}")
    return float(value)


def _vector(value, size):
    if not isinstance(value, (tuple, list)) or len(value) != size:
        raise ValueError(f"expected a {size}-coordinate vector")
    return [_number(x) for x in value]


def _bounds(verts):
    if not verts:
        return None
    return [[min(p[i] for p in verts), max(p[i] for p in verts)] for i in range(3)]


def _zone_bounds(value):
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        raise ValueError("zone needs three axis intervals")
    box = [_vector(pair, 2) for pair in value]
    if any(hi <= lo for lo, hi in box):
        raise ValueError("zone intervals must be positive")
    return box


def _proportions(bounds):
    if not bounds:
        return None
    size = [hi-lo for lo, hi in bounds]
    span = max(size)
    return dict(extents_xyz=size, normalized_xyz=[x/span for x in size] if span else None,
                units="scene-relative", status="model_only")


def _stage(declaration, default):
    stage = declaration.get("stage", default)
    if type(stage) is not int or not 1 <= stage <= 6:
        raise ValueError("work or component stage must be in 1..6")
    return stage


def _direction(value):
    direction = _vector(value, 3)
    scale = hypot(*direction)
    if scale <= 0 or not isfinite(scale):
        raise ValueError("direction must be nonzero and finite")
    return [x/scale for x in direction]


def _row(id_, role, mesh_ids, **fields):
    return dict(id=id_, role=role, mesh_ids=list(mesh_ids), **fields)


def _opening_role(opening):
    role = opening.get("role")
    return role if role in ("door", "french_door", "window", "recess") else "opening"


def _auto_works(model):
    """Describe compositions already proposed by the builders, not image identities."""
    meshes = model["meshes"]
    roof = [m for m in meshes if m["role"] in ("roof", "gable")]
    if roof:
        yield dict(id="auto-roof", kind="roof", stage=1, status="assumed",
                   form=model.get("spec", {}).get("roof", {}).get("kind", "roof envelope"),
                   components=[_row(m["id"], "gable_wall" if m["role"] == "gable" else "roof_plane",
                                     [m["id"]], status="assumed", occupied="surface") for m in roof])
    spec = model.get("spec", {})
    openings = {o["id"]: o for o in spec.get("openings", ())}
    for opening in model.get("openings", ()):
        name, side = opening["id"], opening["side"]
        yield dict(id=_generated_id("auto", name), kind="opening", stage=3, status=opening["status"],
                   orientation={"south": [0,-1,0], "north": [0,1,0],
                                "east": [1,0,0], "west": [-1,0,0]}[side],
                   evidence=openings.get(name, {}).get("evidence", ()),
                   components=[_row("host-wall", "wall", [f"wall-{side}"], occupied="surface"),
                               _row("aperture", _opening_role(openings.get(name, {})), (),
                                    occupied="unknown")],
                   links=[dict(source="host-wall", target="aperture", relation="hosts", status="assumed")])
    for m in meshes:
        # Metadata is emitted by the architecture builder. Never infer a
        # component from part of the name of an arbitrary imported mesh.
        if m["role"] != "platform" or "host" not in m:
            continue
        yield dict(id=_generated_id("auto", m["id"]), kind="terrace", stage=4, status="assumed",
                   components=[_row("platform", "platform", [m["id"]], occupied="solid"),
                               _row("support", "support", (), occupied="unknown"),
                               _row("space-under", "space_under", (), occupied="unknown")],
                   links=[dict(source="platform", target="space-under", relation="covers")])
    # Deliberately do not infer 'turret' from a column or 'pediment' from
    # a triangular silhouette. These require explicit role evidence.


def build_hierarchy(model, works=(), *, level=6, work_links=()):
    """Describe work → component → mesh without inventing evidence or contact.

    A relation is a hypothesis unless supported by explicit evidence; touching
    bounding intervals are a local compatibility hint, not a bearing check.
    """
    meshes = {m["id"]: m for m in model["meshes"]}
    declared = list(works)
    declared_ids = {w["id"] for w in declared}
    exclusive_parts = {"roof": {"roof_plane","gable_wall"}, "terrace": {"platform"}}
    explicit_meshes = {(w["kind"],k) for w in declared for c in w.get("components", ())
                       for k in c.get("mesh_ids", ())}
    inferred = []
    for work in _auto_works(model):
        if work["id"] in declared_ids:
            continue
        direct = {(work["kind"],k) for c in work["components"]
                  if c["role"] in exclusive_parts.get(work["kind"], ()) for k in c["mesh_ids"]}
        if not (direct and direct.issubset(explicit_meshes)):
            inferred.append(work)
    seen = set()
    rows = []
    all_works = {w["id"]:w for w in [*declared, *inferred]}
    for work in [*declared, *inferred]:
        id_ = _key(work["id"])
        active = _stage(work, 4)
        if id_ in seen:
            raise ValueError(f"duplicate work: {id_}")
        seen.add(id_)
        if active > level:
            continue
        kind = _key(work["kind"])
        variant = work.get("variant")
        if variant is not None and variant not in CATALOGUE:
            raise ValueError(f"unknown assembly variant: {variant}")
        grammar = CATALOGUE.get(variant)
        function, form = _KINDS.get(kind, ("Unspecified function", "unspecified form"))
        status = _state(work.get("status", "unknown"))
        evidence = _sources(work.get("evidence", ()))
        if status in {"observed", "deduced"} and not evidence:
            status = "assumed"
        parent = work.get("parent")
        cursor, trail = parent, {id_}
        while cursor is not None:
            _key(cursor)
            if cursor in trail or cursor not in all_works:
                raise ValueError(f"unknown parent or work containment cycle: {id_}")
            predecessor = all_works[cursor]
            if _stage(predecessor,4) > active:
                raise ValueError("work cannot predate its enclosing work")
            trail.add(cursor)
            cursor = predecessor.get("parent")
        out = dict(id=id_, kind=kind, variant=variant, stage=active, status=status, parent=parent,
                   function=work.get("function", grammar.function if grammar else function),
                   form=work.get("form", form), evidence=evidence,
                   orientation=_direction(work["orientation"]) if "orientation" in work else None,
                   components=[], links=[])
        parts = {}
        vertices = []
        all_parts = {_key(c["id"]) for c in work.get("components", ())}
        if len(all_parts) != len(work.get("components", ())):
            raise ValueError(f"duplicate component in {id_}")
        for component in work.get("components", ()):
            if _stage(component, active) < active:
                raise ValueError("component cannot predate its enclosing work")
            if _stage(component, active) > level:
                continue
            key, role = _key(component["id"]), _key(component["role"])
            ids = [_key(k) for k in component.get("mesh_ids", ())]
            if len(set(ids)) != len(ids):
                raise ValueError(f"duplicate mesh reference in {id_}/{key}")
            pts = [v for k in ids if k in meshes for v in meshes[k]["vertices"]]
            missing = [k for k in ids if k not in meshes]
            occupancy = component.get("occupied", "unknown")
            if occupancy not in _OCCUPANCY or (occupancy == "free" and ids):
                raise ValueError("free space is not renderable solid geometry")
            source = _sources(component.get("evidence", ()))
            supported_state = _state(component.get("status", "unknown"))
            if supported_state in {"observed", "deduced"} and not source:
                supported_state = "assumed"
            if occupancy == "free" and supported_state in {"unknown", "occluded"}:
                occupancy = supported_state
            bound = _bounds(pts)
            zone = _zone_bounds(component["zone_bounds"]) if "zone_bounds" in component else None
            if zone is not None and ids:
                raise ValueError("proposed zone bounds belong to nonmesh components")
            row = _row(key, role, ids, occupied=occupancy, status=supported_state, evidence=source,
                       orientation=_direction(component["orientation"]) if "orientation" in component else None,
                       model_bounds=bound, proportions=_proportions(bound), missing_meshes=missing,
                       proposed_zone_bounds=zone, zone_bounds_status="assumed" if zone else None)
            parts[key] = row
            vertices.extend(pts)
            out["components"].append(row)
        bound = _bounds(vertices)
        out.update(model_bounds=bound, proportions=_proportions(bound),
                   mesh_bindings_resolved=bool(parts) and all(not c["missing_meshes"] for c in parts.values()),
                   catalogue_links=[dict(relation=r.kind, first_slot=r.first,
                                         second_slot=r.second, explanation=r.explanation)
                                    for r in grammar.rules] if grammar else [],
                   catalogue_priors=[dict(quantity=p.quantity, minimum=p.minimum, maximum=p.maximum,
                                          unit=p.unit, source=p.source, status="prior")
                                     for p in grammar.priors] if grammar else [],
                   required_slots_not_linked=[s.name for s in grammar.slots
                                              if s.required and not any(c["role"] in s.roles
                                                                        for c in parts.values())] if grammar else [])
        for link in work.get("links", ()):
            a, b, relation = link["source"], link["target"], link["relation"]
            if a == b or a not in all_parts or b not in all_parts or relation not in _RELATIONS:
                raise ValueError(f"invalid relation in {id_}: {a!r}, {b!r}, {relation!r}")
            if a not in parts or b not in parts:
                continue
            status = _state(link.get("status", "assumed"))
            evidence = _sources(link.get("evidence", ()))
            if status in {"observed", "deduced"} and not evidence:
                status = "assumed"
            aa, bb = parts[a]["model_bounds"], parts[b]["model_bounds"]
            separation = [max(0., x0-y1, y0-x1) for (x0,x1),(y0,y1) in zip(aa,bb)] if aa and bb else None
            out["links"].append(dict(source=a, target=b, relation=relation, status=status, evidence=evidence,
                                     bounds_separation_xyz=separation, geometry_is_not_contact_proof=True))
        rows.append(out)
    present = {w["id"] for w in rows}
    links = []
    for link in work_links:
        a, b, relation = link["source"], link["target"], link["relation"]
        if a == b or a not in all_works or b not in all_works or relation not in _RELATIONS:
            raise ValueError(f"invalid inter-work relation: {a!r}, {b!r}, {relation!r}")
        if a not in present or b not in present:
            continue
        evidence = _sources(link.get("evidence", ()))
        status = _state(link.get("status", "assumed"))
        if status in {"observed", "deduced"} and not evidence:
            status = "assumed"
        links.append(dict(source=a, target=b, relation=relation, evidence=evidence, status=status))
    return dict(schema="boldungo.assembly-hierarchy.v1", works=rows, links=links,
                assessed_from="candidate mesh and declarations; not a photo classifier")


def _primitive(key, role, status, spec, stage):
    """Generate an editable component from a finite design primitive."""
    shape = spec["shape"]
    if shape == "box":
        a, b = _vector(spec["min"], 3), _vector(spec["max"], 3)
        if any(x >= y for x,y in zip(a,b)):
            raise ValueError("box intervals must be positive")
        base = [(a[0],a[1]), (b[0],a[1]), (b[0],b[1]), (a[0],b[1])]
        lo, hi = a[2], b[2]
    elif shape == "prism":
        base = [_vector(p, 2) for p in spec["outline"]]
        lo, hi = (_number(spec[k]) for k in ("z0", "z1"))
        if not 3 <= len(base) <= 64 or len({tuple(p) for p in base}) != len(base) or lo >= hi:
            raise ValueError("invalid finite polygonal prism")
        # Require a simple convex outline; concave/custom alternatives may
        # supply an explicit triangulated mesh instead.
        edges = [(p,q) for p,q in zip(base,base[1:]+base[:1])]
        sign = []
        for p,q in edges:
            values = [(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
                      for r in base if r != p and r != q]
            sign.append(1 if all(x>0 for x in values) else -1 if all(x<0 for x in values) else 0)
        if sign not in [[1]*len(base), [-1]*len(base)]:
            raise ValueError("outline must be ordered and strictly convex")
        if sign[0] < 0:
            base.reverse()
    else:
        raise ValueError(f"unknown reconstruction primitive: {shape!r}")
    floor, top = [(x,y,lo) for x,y in base], [(x,y,hi) for x,y in base]
    sides = [[floor[i-1], floor[i], top[i], top[i-1]] for i in range(len(base))]
    return _mesh(key, role, status, [floor[::-1], top, *sides], stage=stage)


def rebuild_work(spec, work_id, replacement, *, locked_meshes=(), candidate_id=None):
    """Replace one work's owned meshes, retaining the rest of the candidate.

    Ownership comes from the work's explicit components and references. A
    façade mesh or a mesh shared with other declared works cannot be removed.
    New components may use primitives or the caller's full explicit meshes.
    """
    result = deepcopy(spec)
    works = list(result.get("works", ()))
    positions = [i for i,w in enumerate(works) if w["id"] == work_id]
    if len(positions) != 1 or replacement.get("id") != work_id:
        raise ValueError("replacement must identify the same explicitly declared work")
    pos = positions[0]
    old = works[pos]
    new = deepcopy(replacement)
    if new.get("parent") != old.get("parent"):
        raise ValueError("rebuild cannot detach a work from its enclosing work")
    explicit = {m["id"] for m in result.get("components", ())}

    def all_referenced(w):
        return {k for c in w.get("components", ()) for k in c.get("mesh_ids", ())}

    external = set().union(*(all_referenced(w) for i,w in enumerate(works) if i != pos))
    removable = (all_referenced(old) & explicit) - external
    if not removable:
        raise ValueError("no removable meshes: rebuild needs explicit geometry owned by this work")
    if removable.intersection(locked_meshes):
        raise ValueError("replacement would modify locked geometry")
    kept = [m for m in result.get("components", ()) if m["id"] not in removable]
    supplied = list(new.pop("meshes", ()))
    geometry = {m["id"]:m for m in supplied}
    if len(geometry) != len(supplied):
        raise ValueError("duplicate replacement mesh id")
    active = _stage(new, 4)
    for c in new.get("components", ()):
        if "primitive" not in c:
            continue
        key = _key(c["id"])
        mesh_id = _key(c.pop("mesh_id", _generated_id(work_id, key)))
        if mesh_id in geometry or c.get("mesh_ids"):
            raise ValueError("primitive component must have exactly one new mesh")
        status = _state(c.get("status", "assumed"))
        if status in {"observed", "deduced"} and not _sources(c.get("evidence", ())):
            status = "assumed"
        if status in {"unknown", "occluded"} or c.get("occupied") == "free":
            raise ValueError("unobserved or free zones cannot be generated as solid primitives")
        mesh = _primitive(mesh_id, _key(c["role"]), status, c.pop("primitive"), _stage(c,active))
        geometry[mesh_id] = mesh
        c["mesh_ids"] = [mesh_id]
    seen = (explicit - removable) | set(locked_meshes)
    if not geometry or set(geometry).intersection(seen) or not set(geometry).issubset(all_referenced(new)):
        raise ValueError("new work must own new geometry without overwriting the surrounding model")
    dangling = (all_referenced(new) & removable) - set(geometry)
    if dangling:
        raise ValueError("replacement refers to a removed mesh")
    works[pos] = new
    result.update(id=_key(candidate_id or f"{spec['id']}-rebuild"), works=works,
                  components=[*kept, *geometry.values()])
    # Materials refer to mesh IDs, never carry obsolete entries to new slots.
    if "materials" in result:
        result["materials"] = {k:v for k,v in result["materials"].items() if k not in removable}
    return result
