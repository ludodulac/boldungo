"""Local quantitative inspection of corresponding photographic and rendered cues.

Masks describe *visible* labelled pixels, not inferred hidden surfaces. A camera
or registration must be established separately. Projection proxies can flag
what to investigate but never validate a candidate. Nothing here infers
structural soundness or metric dimensions from 2D overlap.
"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np

from brickhouse.render_inspection import Camera, MeshObject, _digest, _prepare, _render


MASK_KEYS = ("silhouette", "terrace", "roof", "walls")
UNKNOWN = "unknown"


def render_label_evidence(objects: tuple[MeshObject, ...], camera: Camera, *,
                          width: int, height: int):
    """Reuse the depth-tested render pass; label i means object_pixels[i-1]."""
    if not all(type(v) is int and 16 <= v <= 1024 for v in (width, height)):
        raise ValueError("resolution must be between 16 and 1024 pixels per axis")
    prepared = _prepare(objects)
    frame, _, labels = _render(prepared, camera, _digest(prepared), width, height,
                                include_pixels=True)
    labels.flags.writeable = False
    return frame, labels


def mask_from_labels(evidence, prefixes):
    """Convert render object ID prefixes to a mask, without approximating boxes."""
    frame, labels = evidence
    prefixes = (prefixes,) if isinstance(prefixes, str) else tuple(prefixes)
    if not prefixes or any(not isinstance(p, str) for p in prefixes):
        raise ValueError("provide at least one valid prefix (empty string means all objects)")
    ids = [i for i, item in enumerate(frame.object_pixels, 1)
           if item.object_id.startswith(prefixes)]
    return np.isin(labels, ids)


def _unknown(reason):
    return {"status": UNKNOWN, "reason": reason}


def _metric(loss, **fields):
    return {"status": "scored", "loss": float(loss), **fields}


def _mask(raw):
    a = np.asarray(raw)
    if a.ndim != 2 or not a.size or a.dtype != np.bool_:
        raise ValueError("evidence masks must be nonempty 2D boolean arrays")
    return a


def _bounds(mask):
    ys, xs = np.nonzero(mask)
    return int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


def _iou(a, b):
    union = np.count_nonzero(a | b)
    return float(np.count_nonzero(a & b) / union) if union else 1.


def _interface(a, b):
    # Mark the roof side of each 4-neighbour roof/wall boundary. No wrap.
    contact = np.zeros_like(a)
    contact[1:] |= a[1:] & b[:-1]
    contact[:-1] |= a[:-1] & b[1:]
    contact[:, 1:] |= a[:, 1:] & b[:, :-1]
    contact[:, :-1] |= a[:, :-1] & b[:, 1:]
    return contact


def _dilate(a, radius=2):
    out = a.copy()
    for _ in range(radius):
        old = out.copy()
        out[1:] |= old[:-1]
        out[:-1] |= old[1:]
        out[:, 1:] |= old[:, :-1]
        out[:, :-1] |= old[:, 1:]
    return out


def _point(raw):
    p = np.asarray(raw, dtype=float)
    if p.shape != (2,) or not np.isfinite(p).all():
        raise ValueError("a point must contain two finite coordinates")
    return p


def _line(raw):
    a = np.asarray(raw, dtype=float)
    if a.shape != (2, 2):
        raise ValueError("a stair direction needs an ordered start and end")
    return _point(a[1]) - _point(a[0])


def _fingerprint(masks, points, stairs):
    h = hashlib.sha256()
    for key, mask in sorted(masks.items()):
        h.update(repr((key, mask.shape)).encode())
        h.update(np.packbits(mask).tobytes())
    payload = {key: _point(value).tolist() for key, value in points.items()}
    path = None if stairs is None else np.asarray(stairs, dtype=float).tolist()
    h.update(json.dumps([payload, path], sort_keys=True, allow_nan=False).encode())
    return h.hexdigest()


def compare_view(photo, render, *, projection, partition, view_id=None,
                 alignment_id=None, photo_source_id=None, terrace_fraction_threshold=.20,
                 coverage_tolerance=.03):
    """Score observations under a declared registration, never deriving it.

    photo/render keys: silhouette/terrace/roof/walls 2D masks; openings mapping
    matched IDs to points; stairs ordered start/end points. Optional photo
    'visible' defines a shared evaluation ROI. Omit unknown/occluded modalities,
    rather than treating absence of evidence as empty masks. Terrace occupancy
    is visible raster area relative to visible house, not real surface area.
    Pass photo_source_id for the original image, not its crop, to detect source
    reuse across partitions. IDs are opaque and need not contain file paths.
    """
    if projection not in {"aligned", "proxy", "unknown"}:
        raise ValueError("unknown projection kind")
    if partition not in {"fit", "holdout"}:
        raise ValueError("unknown evidence partition")
    if (not 0 <= terrace_fraction_threshold <= 1 or not 0 <= coverage_tolerance <= 1):
        raise ValueError("thresholds must be between zero and one")
    names = (*MASK_KEYS, "proportions", "terrace_coverage", "roof_wall_continuity",
             "opening_positions", "stair_direction")
    report = {"projection": projection, "partition": partition, "view_id": view_id,
              "alignment_id": alignment_id, "photo_sha256": None,
              "photo_source_id": photo_source_id,
              "configuration": {"terrace_fraction_threshold": terrace_fraction_threshold,
                                "coverage_tolerance": coverage_tolerance},
              "metrics": {key: _unknown("no_comparable_evidence") for key in names}}
    m = report["metrics"]
    if projection == "unknown":
        report["metrics"] = {key: _unknown("projection_not_established") for key in names}
        return report
    refs = {k: _mask(photo[k]) for k in (*MASK_KEYS, "visible") if k in photo}
    mods = {k: _mask(render[k]) for k in MASK_KEYS if k in render}
    shapes = {a.shape for a in (*refs.values(), *mods.values())}
    if len(shapes) > 1:
        report["metrics"] = {key: _unknown("rasters_not_in_same_frame") for key in names}
        return report
    report["photo_sha256"] = _fingerprint(refs, photo.get("openings", {}), photo.get("stairs"))
    vis = refs.pop("visible", True)

    def photograph_point_visible(raw):
        x, y = _point(raw)
        if not shapes:
            return True
        height, width = next(iter(shapes))
        if not (0 <= x < width and 0 <= y < height):
            return False
        return vis is True or bool(vis[int(y), int(x)])
    refs = {k: a & vis for k, a in refs.items()}
    mods = {k: a & vis for k, a in mods.items()}
    # A missing model mask is unmeasured, not model absence. An explicitly
    # empty render mask is a scored absence when the photo has visible pixels.
    for k in MASK_KEYS:
        if k in refs and k in mods and refs[k].any():
            i = _iou(refs[k], mods[k])
            m[k] = _metric(1-i, iou=i, photo_px=int(refs[k].sum()), render_px=int(mods[k].sum()))
    if "silhouette" in refs and refs["silhouette"].any():
        width, height = _bounds(refs["silhouette"])
        normalizer = math.hypot(width, height)
    elif shapes:
        height, width = next(iter(shapes))
        normalizer = math.hypot(width, height)
    else:
        normalizer = None
    if m["silhouette"]["status"] == "scored" and mods["silhouette"].any():
        pw, ph = _bounds(refs["silhouette"])
        rw, rh = _bounds(mods["silhouette"])
        p, r = pw/ph, rw/rh
        m["proportions"] = _metric(abs(math.log(r/p)), photo_width_height=p, render_width_height=r)
    if all(k in refs and k in mods for k in ("terrace", "silhouette")) and (
        refs["silhouette"].any() and mods["silhouette"].any() and refs["terrace"].any()
    ):
        p = float(refs["terrace"].sum()/refs["silhouette"].sum())
        r = float(mods["terrace"].sum()/mods["silhouette"].sum())
        if p > 1 or r > 1 or np.any(refs["terrace"] & ~refs["silhouette"]) or np.any(
            mods["terrace"] & ~mods["silhouette"]
        ):
            m["terrace_coverage"] = _unknown("terrace_outside_declared_silhouette")
        else:
            t = max(coverage_tolerance, p * terrace_fraction_threshold)
            flag = "too_small" if p-r > t else "too_large" if r-p > t else "within_tolerance"
            m["terrace_coverage"] = _metric(abs(p-r), photo_fraction=p, render_fraction=r,
                                           flag=flag, tolerance=t)
    if all(k in refs and k in mods for k in ("roof", "walls")):
        a, b = _interface(refs["roof"], refs["walls"]), _interface(mods["roof"], mods["walls"])
        # No observed junction -> can't decide whether absent or occluded.
        if a.any():
            recall = float((a & _dilate(b)).sum()/a.sum())
            precision = float((b & _dilate(a)).sum()/b.sum()) if b.any() else 0.
            m["roof_wall_continuity"] = _metric(1-(2*recall*precision/(recall+precision)
                                                   if recall+precision else 0),
                photo_contact_recall=recall, render_contact_precision=precision,
                contact_tolerance_px=2, render_contact_px=int(b.sum()))
    expected = {key: value for key, value in photo.get("openings", {}).items()
                if photograph_point_visible(value)}
    if normalizer is not None and expected and "openings" in render:
        found = render["openings"]
        errors = {
            k: min(1., float(np.linalg.norm(_point(found[k]) - _point(v))/normalizer))
            if k in found else 1.
            for k, v in expected.items()
        }
        m["opening_positions"] = _metric(sum(errors.values())/len(errors),
            by_opening=errors, missing_ids=sorted(expected.keys() - found.keys()),
            normalizer_px=normalizer)
    if (photo.get("stairs") is not None and render.get("stairs") is not None
            and all(photograph_point_visible(p) for p in photo["stairs"])):
        a, b = _line(photo["stairs"]), _line(render["stairs"])
        denom = np.linalg.norm(a) * np.linalg.norm(b)
        if denom > 0:
            deg = math.degrees(math.acos(float(np.clip((a @ b)/denom, -1., 1.))))
            m["stair_direction"] = _metric(deg/180., angle_deg=deg,
                                           reversed_direction=deg > 90)
    return report


def compare_candidates(baseline, variant, *, tolerance=1e-6):
    """Accept only a Pareto improvement with an improved aligned holdout.

    Identity ties view, partition, alignment, actual photographic evidence and
    configuration to both candidates. Proxy scores are preserved in view
    reports but do not count as validation. Unknown -> scored is not counted as
    an improvement, while scored -> unknown blocks a comparison.
    """
    def indexed(reports):
        result = {}
        for r in reports:
            key = r["view_id"]
            if not key or key in result:
                return None
            result[key] = r
        return result

    base, new = indexed(baseline), indexed(variant)
    if base is None or new is None or set(base) != set(new):
        return {"decision": "insufficient", "reason": "view_scope_changed"}
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    source_partitions = {}
    for r in base.values():
        for category in ("photo_source_id", "photo_sha256"):
            if identity := r[category]:
                source_partitions.setdefault((category, identity), set()).add(r["partition"])
    if any(len(partitions) > 1 for partitions in source_partitions.values()):
        return {"decision": "insufficient", "reason": "photo_reused_across_partitions"}
    regressions, improvements, unknown, proposed = [], [], [], []
    for key in sorted(base):
        a, b = base[key], new[key]
        fields = ("partition", "projection", "alignment_id", "photo_sha256",
                  "photo_source_id", "configuration")
        if any(a[f] != b[f] for f in fields):
            return {"decision": "insufficient", "reason": "photo_or_alignment_changed", "view_id": key}
        if a["projection"] != "aligned":
            continue
        if not a["alignment_id"] or not a["photo_sha256"]:
            return {"decision": "insufficient", "reason": "missing_alignment_identity", "view_id": key}
        for name, old in a["metrics"].items():
            current = b["metrics"][name]
            if old["status"] != "scored":
                if current["status"] == "scored":
                    proposed.append({"view_id": key, "metric": name})
                continue
            row = {"view_id": key, "metric": name, "partition": a["partition"]}
            if current["status"] != "scored":
                unknown.append(row)
                continue
            change = current["loss"] - old["loss"]
            if abs(change) > tolerance:
                (regressions if change > 0 else improvements).append({**row, "delta_loss": change})
    decision = ("reject" if regressions else "insufficient" if unknown else
                "accept" if any(r["partition"] == "holdout" for r in improvements) else "insufficient")
    return {"decision": decision, "regressions": regressions, "improvements": improvements,
            "lost_metrics": unknown, "newly_measurable": proposed}
