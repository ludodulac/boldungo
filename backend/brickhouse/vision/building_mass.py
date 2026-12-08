"""Generate and assess editable, unitless whole-building hypotheses.

No camera solution is required. Observations supplied by a multimodal reader or
a detector are evidence, not measurements of the hidden sides of a building.
"""
from collections import Counter, defaultdict
from collections.abc import Mapping
from math import isfinite
from pathlib import Path
import re

SIDES = ("south", "east", "north", "west")
STATES = frozenset({"observed", "deduced", "assumed", "unknown"})
EPS = 1e-8


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _positive(value, name):
    result = _number(value, name)
    if result <= EPS:
        raise ValueError(f"{name} must be positive")
    return result


def _state(value):
    if value not in STATES:
        raise ValueError(f"unrecognized evidence state: {value!r}")
    return value


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}", value):
        raise ValueError(f"invalid object id: {value!r}")
    return value


def _mesh(id_, role, status, polygons, **meta):
    vertices, faces, index = [], [], {}
    for polygon in polygons:
        face = []
        for point in polygon:
            point = tuple(round(v, 12) for v in point)
            if point not in index:
                index[point] = len(vertices)
                vertices.append(list(point))
            face.append(index[point])
        if len(set(face)) >= 3:
            faces.append(face)
    return dict(id=id_, role=role, status=status, vertices=vertices, faces=faces, **meta)


def _footprint(w, d, x=0, y=0):
    return [(x - w/2, y - d/2), (x + w/2, y - d/2), (x + w/2, y + d/2), (x - w/2, y + d/2)]


def _horizontal(corners, z):
    return [(x, y, z) for x, y in corners]


def _roof(corners, z, kind, axis, rise):
    base = _horizontal(corners, z)
    if kind == "flat":
        return [(None, base)]
    # Rotate ordering so the first edge runs along the ridge.
    order = [0, 1, 2, 3] if axis == "x" else [1, 2, 3, 0]
    p, q, r, s = [base[i] for i in order]
    mid1 = [(p[i] + s[i])/2 for i in range(2)]
    mid2 = [(q[i] + r[i])/2 for i in range(2)]
    if kind == "hip":
        span = abs(q[0] - p[0]) + abs(q[1] - p[1])
        depth = abs(s[0] - p[0]) + abs(s[1] - p[1])
        t = min(.5, depth/(2*span))
    else:
        t = 0.
    a = (*(v + t*(u-v) for v, u in zip(mid1, mid2)), z + rise)
    b = (*(u + t*(v-u) for v, u in zip(mid1, mid2)), z + rise)
    return [
        (None, [p, q, b, a]), (SIDES[order[1]] if kind == "gable" else None, [q, r, b]),
        (None, [r, s, a, b]), (SIDES[order[3]] if kind == "gable" else None, [s, p, a]),
    ]


def _wall_polygons(a, b, height, cuts):
    dx, dy = b[0] - a[0], b[1] - a[1]
    span = abs(dx) + abs(dy)
    x = sorted({0., span, *(v for u0, u1, _, _ in cuts for v in (u0, u1))})
    y = sorted({0., height, *(v for _, _, z0, z1 in cuts for v in (z0, z1))})

    def point(u, z):
        return (a[0] + dx*u/span, a[1] + dy*u/span, z)

    for u0, u1 in zip(x, x[1:]):
        for z0, z1 in zip(y, y[1:]):
            if any(l <= (u0+u1)/2 <= r and btm <= (z0+z1)/2 <= top for l, r, btm, top in cuts):
                continue
            yield [point(u0, z0), point(u1, z0), point(u1, z1), point(u0, z1)]


def build_model(spec):
    """Build architecture with individual editable surfaces and provenance.

    XY origin is in the centre of the main footprint, grade is z=0. Local
    façade coordinate u increases left to right when viewed from outside,
    with u=0 on the left corner. Openings use centre u and sill z. A façade
    cut in a shell is not evidence that the volume behind it can be traversed.

    Optional extensions use side, centre u, width, depth measured outward,
    height above their own base (z), kind ('wing' or 'platform'), and status.
    A platform remains a surface and never fills the space beneath it.
    """
    w = _positive(spec["width"], "width")
    d = _positive(spec["depth"], "depth")
    h = _positive(spec["height"], "height")
    corners = _footprint(w, d)
    sides = {side: _state(spec.get("sides", {}).get(side, "unknown")) for side in SIDES}
    unknowns = [f"wall-{side}" for side, state in sides.items() if state == "unknown"]
    cuts = defaultdict(list)
    rejected, openings = [], []
    names = set()
    for opening in spec.get("openings", ()):
        key = _name(opening["id"])
        if key in names:
            raise ValueError(f"duplicate opening id: {key}")
        names.add(key)
        side = opening["side"]
        if side not in SIDES:
            raise ValueError(f"invalid opening side: {side!r}")
        status = _state(opening.get("status", "unknown"))
        if status not in {"observed", "deduced"}:
            rejected.append({"id": key, "reason": "unconfirmed-opening"})
            continue
        u = _number(opening["u"], "u")
        z = _number(opening["z"], "z")
        dw = _positive(opening["width"], "opening width")
        dh = _positive(opening["height"], "opening height")
        span = w if side in ("south", "north") else d
        rect = (u-dw/2, u+dw/2, z, z+dh)
        l, r, bottom, top = rect
        if l <= EPS or r >= span-EPS or bottom < 0 or top >= h-EPS:
            rejected.append({"id": key, "reason": "opening-outside-wall"})
            continue
        if any(min(r, ar)>max(l, al) and min(top, at)>max(bottom, ab) for al, ar, ab, at in cuts[side]):
            rejected.append({"id": key, "reason": "opening-overlap"})
            continue
        cuts[side].append(rect)
        openings.append({"id": key, "side": side, "status": status, "rectangle": list(rect)})
    meshes = [_mesh("ground-floor", "floor", "assumed", [_horizontal(corners[::-1], 0)])]
    for i, side in enumerate(SIDES):
        meshes.append(_mesh(f"wall-{side}", "wall",
                            "assumed" if sides[side] == "unknown" else sides[side],
                            _wall_polygons(corners[i], corners[(i+1)%4], h, cuts[side]),
                            side=side, differs_from_observation=sides[side] == "unknown"))
    for i, level in enumerate(spec.get("levels", ())):
        raw = level if isinstance(level, Mapping) else {"z": level}
        z = _number(raw["z"], "level z")
        if not EPS < z < h-EPS:
            raise ValueError("levels must be strictly inside the wall height")
        status = _state(raw.get("status", "assumed"))
        if status == "unknown":
            unknowns.append(f"level-{i+1}")
            continue
        # A storey datum is not evidence of full interior continuity. Leave the
        # assumption togglable, and do not intersect a known stair void with it.
        if spec.get("interior_unknown", True):
            continue
        meshes.append(_mesh(f"level-{i+1}", "level", status, [_horizontal(corners, z)]))
    roof = spec["roof"]
    kind = roof["kind"]
    axis = roof.get("axis", "x")
    if kind not in {"flat", "gable", "hip"} or axis not in ("x", "y"):
        raise ValueError("invalid roof form or axis")
    rise = 0 if kind == "flat" else _positive(roof["rise"], "roof rise")
    status = _state(roof.get("status", "assumed"))
    if status == "unknown":
        unknowns.append("roof")
        status = "assumed"
    for idx, (side, polygon) in enumerate(_roof(corners, h, kind, axis, rise)):
        if side:
            gable_status = sides[side]
            if gable_status == "unknown" or status == "assumed":
                gable_status = "assumed"
            meshes.append(_mesh(f"gable-{side}", "gable", gable_status, [polygon], side=side))
        else:
            clean = [point for i, point in enumerate(polygon) if point != polygon[i-1]]
            meshes.append(_mesh(f"roof-{idx+1}", "roof", status, [clean]))
    feature_names = set()
    for feature in spec.get("roof_features", ()):
        key = _name(feature["id"])
        if key in feature_names:
            raise ValueError(f"duplicate roof feature id: {key}")
        feature_names.add(key)
        role = feature["kind"]
        state = _state(feature.get("status", "unknown"))
        if role not in ("clerestory", "dormer", "chimney"):
            raise ValueError("invalid roof feature kind")
        if state == "unknown":
            unknowns.append(f"roof-feature-{key}")
            continue
        x = _number(feature["x"], "roof feature x")
        y = _number(feature["y"], "roof feature y")
        z = _number(feature["z"], "roof feature z")
        c = _footprint(_positive(feature["width"], "roof feature width"),
                       _positive(feature["depth"], "roof feature depth"), x, y)
        if not h-EPS <= z <= h+rise+EPS or not (-w/2 <= x <= w/2 and -d/2 <= y <= d/2):
            raise ValueError("roof feature outside roof region")
        t = z + _positive(feature["height"], "roof feature height")
        f = feature.get("roof", {"kind": "flat"})
        fk, fa = f["kind"], f.get("axis", "x")
        if fk not in {"flat", "gable", "hip"} or fa not in ("x", "y"):
            raise ValueError("invalid roof feature roof")
        fr = 0 if fk == "flat" else _positive(f["rise"], "roof feature rise")
        base, top = _horizontal(c, z), _horizontal(c, t)
        polys = [base[::-1]]
        polys.extend([base[j], base[(j+1)%4], top[(j+1)%4], top[j]] for j in range(4))
        for _, poly in _roof(c, t, fk, fa, fr):
            polys.append([point for i, point in enumerate(poly) if point != poly[i-1]])
        meshes.append(_mesh(f"roof-feature-{key}", role, state, polys))
    extension_names = set()
    for extension in spec.get("extensions", ()):
        key = _name(extension["id"])
        if key in extension_names:
            raise ValueError(f"duplicate extension id: {key}")
        extension_names.add(key)
        state = _state(extension.get("status", "unknown"))
        kind = extension["kind"]
        side = extension["side"]
        if kind not in ("wing", "platform") or side not in SIDES:
            raise ValueError("invalid extension kind or side")
        if state == "unknown":
            unknowns.append(f"extension-{key}")
            continue
        u = _number(extension["u"], "extension u")
        breadth = _positive(extension["width"], "extension width")
        depth = _positive(extension["depth"], "extension depth")
        thick = _positive(extension["height"], "extension height")
        z = _number(extension.get("z", 0), "extension z")
        i = SIDES.index(side)
        a, b = corners[i], corners[(i+1)%4]
        span = w if i%2 == 0 else d
        if u-breadth/2 < -EPS or u+breadth/2 > span+EPS or z+thick > h+rise+EPS:
            raise ValueError("extension not attached within main building")
        dx, dy = (b[0]-a[0])/span, (b[1]-a[1])/span
        x = a[0] + dx*u + dy*depth/2
        y = a[1] + dy*u - dx*depth/2
        outline = _footprint(breadth, depth, x, y) if i%2 == 0 else _footprint(depth, breadth, x, y)
        top, base = _horizontal(outline, z+thick), _horizontal(outline, z)
        polygons = [top, base[::-1]]
        polygons.extend([base[j], base[(j+1)%4], top[(j+1)%4], top[j]] for j in range(4))
        meshes.append(_mesh(f"extension-{key}", kind, state, polygons, host=side))
        if kind == "platform":
            unknowns.append(f"under-{key}")
    return {"id": _name(spec.get("id", "building")), "meshes": meshes, "unknowns": unknowns,
            "rejected_openings": rejected, "openings": openings, "levels": list(spec.get("levels", ())),
            "units": "relative"}


def write_obj(model, path):
    """Write editable OBJ groups; each retains its role and evidence state."""
    header = ["# BOLDUNGO: schematic hypotheses in relative units; no certified measurements"]
    offset = 1
    for mesh in model["meshes"]:
        header.append(f"g {mesh['id']}__{mesh['role']}__{mesh['status']}")
        header.extend("v " + " ".join(f"{coordinate:.12g}" for coordinate in point) for point in mesh["vertices"])
        header.extend("f " + " ".join(str(i+offset) for i in face) for face in mesh["faces"])
        offset += len(mesh["vertices"])
    Path(path).write_text("\n".join(header) + "\n", encoding="utf-8")


def _property(spec, path):
    if path in ("width/depth", "height/width", "height/depth"):
        numerator, denominator = path.split("/")
        return spec[numerator] / spec[denominator]
    if path in ("levels.count", "extensions.count", "roof_features.count"):
        return len(spec.get(path.split(".")[0], ()))
    value = spec
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            return None
        value = value[part]
    return value


def rank_candidates(specs, cues):
    """Rank by bounded consistency, not probability. Unknowns earn no credit.

    A group gives at most one vote per property. Repeat observations in one
    group never amplify its weight; mixed support and contradiction are
    recorded conservatively as a contradiction.
    """
    cues = list(cues)
    rows = []
    for spec in specs:
        verdicts = defaultdict(list)
        row = dict(id=spec["id"], score=0., supported=[], contradicted=[], missing=[])
        for cue in cues:
            path = cue["property"]
            score = _positive(cue.get("weight", 1), "cue weight")
            value = _property(spec, path)
            observed = cue.get("value")
            group = cue.get("group", cue["source"])
            if value is None or value == "unknown" or observed is None or observed == "unknown":
                row["missing"].append({"property": path, "source": cue["source"]})
                continue
            if isinstance(observed, (list, tuple)):
                if len(observed) != 2:
                    raise ValueError("numeric cue must have two bounds")
                lo, hi = (_number(v, "cue range") for v in observed)
                if lo > hi:
                    raise ValueError("numeric cue bounds are reversed")
                agrees = type(value) in (float, int) and lo <= value <= hi
            else:
                agrees = type(value) is type(observed) and value == observed
            verdicts[(group, path)].append((1 if agrees else -1, score, cue["source"]))
        for (group, path), results in sorted(verdicts.items()):
            sign = min(v[0] for v in results)
            weight = max(v[1] for v in results if v[0] == sign)
            key = "supported" if sign > 0 else "contradicted"
            row[key].append(dict(group=group, property=path, weight=weight,
                                 sources=sorted({v[2] for v in results if v[0] == sign})))
            row["score"] += sign*weight
        rows.append(row)
    return sorted(rows, key=lambda row: (-row["score"], row["id"]))


def semantic_tracks(observations):
    """Propose cross-view identity edges; never resolve pose or force a merge.

    A descriptor can be a sequence of distinguishing labels (side of a known
    corner, storey and position, etc.). Generic class alone is insufficient.
    Any repeated descriptor within one view or conflict between known sides
    makes the entire candidate track ambiguous. Missing sides stay missing.
    """
    groups = defaultdict(list)
    for observation in observations:
        descriptor = observation.get("descriptor")
        if isinstance(descriptor, str):
            descriptor = (descriptor,)
        if not descriptor or not all(isinstance(part, str) and part.strip() for part in descriptor):
            continue
        key = (observation["kind"], tuple(part.casefold().strip() for part in descriptor))
        groups[key].append(observation)
    result = []
    for (kind, descriptor), members in sorted(groups.items()):
        views = Counter(member["view"] for member in members)
        if len(views) < 2:
            continue
        known_sides = {member.get("side") for member in members} & set(SIDES)
        ambiguous = max(views.values()) > 1 or len(known_sides) > 1
        result.append(dict(kind=kind, descriptor=list(descriptor), observations=list(members),
                           side=next(iter(known_sides)) if len(known_sides) == 1 else None,
                           status="ambiguous" if ambiguous else "proposed", geometric_confirmed=False))
    return result


# Questions refer to explicit competing physical models, not to predefined
# targets from a particular house. A no-result is a legitimate decision.
_GLOBAL_DECISIONS = {
    "roof.kind": (3, "Quelle forme de toit correspond à ta maison ?"),
    "roof.axis": (2, "Dans quelle direction va l’arête principale du toit ?"),
    "roof_features.count": (1, "Un volume dépasse-t-il du toit comme dans l’une des maquettes ?"),
    "width/depth": (3, "Quelle emprise au sol ressemble le plus à la maison ?"),
    "height/width": (2, "Quelle hauteur relative ressemble le plus à la maison ?"),
    "levels.count": (2, "Combien de niveaux distincts reconnais-tu ?"),
    "extensions.count": (3, "Quel raccord avec le volume secondaire correspond à la réalité ?"),
}


def question_choices(specs, cues, *, max_questions=2, max_gap=1):
    """Produce compact whole-house A/B questions and their editable models.

    Each question changes one interpretable architectural attribute between
    competitive models. Coupled alternatives are kept but labelled as such
    instead of attributing the difference to one geometry choice. This is a
    comparative decision, not a calibrated probability or an answer replay.
    """
    specs = list(specs)
    if max_questions <= 0 or len(specs) < 2:
        return []
    ranked = rank_candidates(specs, cues)
    source = {spec["id"]: spec for spec in specs}
    best = ranked[0]
    first = source[best["id"]]
    result = []
    geometry_fields = ("width", "depth", "height", "levels", "roof", "extensions", "roof_features", "openings")
    for row in ranked[1:]:
        gap = best["score"]-row["score"]
        if gap > max_gap:
            break
        second = source[row["id"]]
        changed = []
        for path, (impact, prompt) in _GLOBAL_DECISIONS.items():
            a, b = _property(first, path), _property(second, path)
            if path == "roof.axis" and (first["roof"]["kind"] == "flat" or second["roof"]["kind"] == "flat"):
                continue
            if type(a) is float and type(b) is float:
                if abs(a-b) <= .15*max(abs(a), abs(b)):
                    continue
            elif a == b:
                continue
            if path != "height/width" or not any(field == "width/depth" for _, field, _ in changed):
                changed.append((impact, path, prompt))
        if not changed:
            continue
        impact, path, prompt = max(changed, key=lambda change: change[0])
        multiple = len(changed) > 1 or sum(first.get(k) != second.get(k) for k in geometry_fields) > 1
        result.append(dict(
            property=path,
            changed_properties=[field for _, field, _ in changed],
            prompt="Quelle maquette ressemble le plus à ta maison ?" if multiple else prompt,
            coupled=multiple, impact=impact, score_gap=gap, score_kind="uncalibrated_consistency",
            options=[{"id": spec["id"], "value": _property(spec, path)} for spec in (first, second)],
            abstention="Je ne sais pas",
        ))
    return sorted(result, key=lambda q: (-q["impact"], q["score_gap"], q["property"]))[:max_questions]
