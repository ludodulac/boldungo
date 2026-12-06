"""Measure distinct architectural model components and sampled joints.

World spans describe the constructed model, never the photographed building by
default. Rendered occupancy is actual depth-tested label coverage, not area
in square metres. Photo evidence may be compared independently per label;
missing masks, occlusion and imprecise registration are explicitly unknown.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from typing import Iterable

import numpy as np

from brickhouse.render_inspection import MeshObject, _digest, _prepare
from .photo_render_comparison import compare_view


@dataclass(frozen=True)
class ContactProbe:
    """Nominal sample points on a proposed interface (not a load check)."""
    id: str
    source: str
    target: str
    samples: tuple[tuple[float, float, float], ...]
    max_gap_m: float = .025


def _groups(groups, *, known_ids=None):
    if any(not isinstance(key, str) or not key.strip() for key in groups):
        raise ValueError("component groups require stable names")
    normalized = {}
    seen = set()
    for key, ids in groups.items():
        if isinstance(ids, str):
            raise ValueError("a component mapping needs a sequence of object IDs")
        ids = tuple(ids)
        if any(not isinstance(i, str) or not i.strip() for i in ids):
            raise ValueError("object IDs must be nonempty strings")
        if len(set(ids)) != len(ids) or set(ids) & seen:
            raise ValueError("component labels must be disjoint")
        if known_ids is not None and set(ids) - known_ids:
            raise ValueError("unknown mesh object ID in component group; use an empty group for absence")
        normalized[key] = ids
        seen.update(ids)
    return normalized


def _validated_render(evidence, expected_scene=None, expected_ids=None):
    frame, labels = evidence
    labels = np.asarray(labels)
    ids = tuple(row.object_id for row in frame.object_pixels)
    if (labels.shape != (frame.height, frame.width) or not np.issubdtype(labels.dtype, np.integer)
            or np.any(labels < 0) or np.any(labels > len(ids)) or len(set(ids)) != len(ids)):
        raise ValueError("invalid rendered label buffer")
    if hashlib.sha256(labels.astype("<i4", copy=False).tobytes()).hexdigest() != frame.labels_sha256:
        raise ValueError("label buffer does not match the frame")
    if ((expected_scene is not None and expected_scene != frame.scene_sha256)
            or (expected_ids is not None and tuple(expected_ids) != ids)):
        raise ValueError("rendered evidence belongs to a different scene")
    return frame, labels, ids


def _label_mask(labels, ids, group):
    return np.isin(labels, tuple(i for i, key in enumerate(ids, 1) if key in group))


def _bounds(mask):
    y, x = np.where(mask)
    return [int(x.min()), int(y.min()), int(x.max()), int(y.max())] if x.size else None


def _view_summary(labels, ids, group, total_visible):
    mask = _label_mask(labels, ids, group)
    count = int(mask.sum())
    return {
        "visible_pixels": count, "bounds_px": _bounds(mask),
        "fraction_of_rendered_silhouette": count / total_visible if total_visible else None,
        "status": "visible" if count else "not_visible_or_absent",
    }


def _triangle_area(triangle):
    delta = triangle[1:] - triangle[0]
    return abs(_cross2(*delta)) * .5


def _cross2(a, b):
    return float(a[0]*b[1] - a[1]*b[0])


def _overlap_area(a, b):
    """Intersection of convex triangles by clipping a against each side of b."""
    if _cross2(b[1] - b[0], b[2] - b[0]) < 0:
        b = b[::-1]
    clipped = list(a)
    for begin, end in zip(b, np.roll(b, -1, axis=0), strict=True):
        if not clipped:
            return 0.
        direction = end - begin
        out = []
        prev = clipped[-1]
        d_prev = _cross2(direction, prev - begin)
        for point in clipped:
            distance = _cross2(direction, point - begin)
            if (distance >= 0) != (d_prev >= 0):
                out.append(prev + (point-prev)*(d_prev/(d_prev-distance)))
            if distance >= 0:
                out.append(point)
            prev, d_prev = point, distance
        clipped = out
    return .5 * abs(sum(_cross2(a, b) for a,b in zip(clipped, clipped[1:]+clipped[:1], strict=True)))


def _upper_patch(triangles, top):
    # A true planar top can be measured. A roof ridge, stair edge, and
    # non-manifold overlapping double faces are deliberately not slabs.
    tol = 1e-8
    selected = triangles[np.all(np.abs(triangles[:, :, 2] - top) <= tol, axis=1), :, :2]
    selected = [tri for tri in selected if _triangle_area(tri) > tol]
    if not selected:
        return None, "no_horizontal_patch_at_top"
    if len(selected) > 128:
        return None, "horizontal_patch_overlap_check_budget"
    boxes = [(tri.min(axis=0), tri.max(axis=0)) for tri in selected]
    for i, tri in enumerate(selected):
        for j, other in enumerate(selected[:i]):
            if np.all(np.minimum(boxes[i][1], boxes[j][1]) -
                      np.maximum(boxes[i][0], boxes[j][0]) > tol) and _overlap_area(tri, other) > tol:
                return None, "overlapping_horizontal_top_triangles"
    return sum(_triangle_area(tri) for tri in selected), None


def _axis(value):
    axis = np.asarray(value, dtype=float)
    if axis.shape != (2,) or not np.isfinite(axis).all():
        raise ValueError("width axis must contain two finite horizontal coordinates")
    n = np.linalg.norm(axis)
    if not 1e-12 < n < np.inf:
        raise ValueError("width axis must have finite nonzero length")
    return axis / n


def _dimensions(triangles, axis, datum):
    fields = ("width_m", "depth_m", "vertical_extent_m", "bottom_z_m", "top_z_m",
              "top_above_datum_m", "highest_horizontal_patch_area_m2")
    if not len(triangles):
        return {**dict.fromkeys(fields), "unknown": dict.fromkeys(fields, "component_not_modeled"),
                "width_axis_xy": list(axis) if axis is not None else None, "vertical_datum_z_m": datum}
    vertices = triangles.reshape(-1, 3)
    bottom, top = float(vertices[:, 2].min()), float(vertices[:, 2].max())
    width = depth = None
    if axis is not None:
        width = float(np.ptp(vertices[:, :2] @ axis))
        depth = float(np.ptp(vertices[:, :2] @ np.asarray([-axis[1], axis[0]])))
    area, reason = _upper_patch(triangles, top)
    unknown = {}
    if axis is None:
        unknown.update(dict.fromkeys(("width_m", "depth_m"), "semantic_width_axis_not_declared"))
    if datum is None:
        unknown["top_above_datum_m"] = "vertical_datum_not_established"
    if reason:
        unknown["highest_horizontal_patch_area_m2"] = reason
    return {"width_m": width, "depth_m": depth, "vertical_extent_m": top-bottom,
            "bottom_z_m": bottom, "top_z_m": top, "top_above_datum_m": None if datum is None else top-datum,
            "highest_horizontal_patch_area_m2": area, "width_axis_xy": list(axis) if axis is not None else None,
            "vertical_datum_z_m": datum, "unknown": unknown}


def _nearest(points, triangles):
    """True closest triangle-surface points, not AABB contact."""
    p = np.asarray(points, dtype=float)[:, None, :]
    a, b, c = np.moveaxis(triangles, 1, 0)
    ab, ac = b - a, c - a
    n = np.cross(ab, ac)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    delta = p - a
    signed = np.sum(delta * n, axis=2, keepdims=True)
    projected = p - signed * n
    # Three same-oriented cross products establish inclusion on the plane.
    inside = np.ones(projected.shape[:2], dtype=bool)
    for start, end in ((a,b), (b,c), (c,a)):
        side = np.sum(np.cross(end - start, projected - start)*n, axis=2)
        inside &= side >= -1e-10
    closest = projected.copy()
    best = np.where(inside, np.square(signed[:,:,0]), np.inf)
    for start, end in ((a,b), (b,c), (c,a)):
        edge = end - start
        t = np.sum((p-start) * edge, axis=2)/np.sum(edge*edge, axis=1)
        candidate = start + np.clip(t, 0, 1)[:,:,None] * edge
        dist2 = np.sum((candidate-p)**2, axis=2)
        improved = dist2 < best
        best[improved] = dist2[improved]
        closest[improved] = candidate[improved]
    i = np.arange(len(points))
    j = np.argmin(best, axis=1)
    return closest[i,j], np.sqrt(best[i,j])


def _contact(probe, by_group):
    if not isinstance(probe, ContactProbe):
        raise ValueError("contacts must be ContactProbe instances")
    if not probe.id or probe.source not in by_group or probe.target not in by_group or probe.source == probe.target:
        raise ValueError("contact requires an ID and distinct source/target groups")
    if not math.isfinite(probe.max_gap_m) or not 0 <= probe.max_gap_m <= 1:
        raise ValueError("contact tolerance must be between zero and one metre")
    samples = np.asarray(probe.samples, dtype=float)
    if samples.shape != (0,) and (samples.ndim != 2 or samples.shape[1] != 3 or len(samples) > 64
                         or not np.isfinite(samples).all() or np.max(np.abs(samples)) > 1e6):
        raise ValueError("contact samples need up to 64 valid world points")
    a,b = by_group[probe.source], by_group[probe.target]
    base = {"id": probe.id,"source": probe.source,"target": probe.target,
            "max_gap_m": probe.max_gap_m, "scope":"sampled_modeled_surfaces_only"}
    if not len(samples) or not len(a) or not len(b):
        return {**base, "status": "unknown", "reason": (
                "nominal_joint_samples_not_established" if not len(samples) else "joint_component_not_modeled")}
    a_near, a_dist = _nearest(samples, a)
    b_near, b_dist = _nearest(samples, b)
    gap = np.linalg.norm(a_near - b_near, axis=1)
    close = np.maximum.reduce([a_dist, b_dist, gap]) <= probe.max_gap_m + 1e-12
    return {**base, "status": "coincident_at_samples" if bool(close.all()) else "mismatch_at_samples",
            "samples": [{"xyz_m": pt.tolist(),"distance_to_source_m":float(da),
                         "distance_to_target_m":float(db),"closest_points_separation_m":float(g),
                         "within_tolerance":bool(ok)}
                        for pt,da,db,g,ok in zip(samples,a_dist,b_dist,gap,close,strict=True)]}


def inspect_components(objects: Iterable[MeshObject], groups, *, renders=(), axes=None, contacts=(),
                       vertical_datums=None):
    """Summarize disjoint semantic groups and explicit contact probes.

    An axis is a horizontal vector along a declared architectural width; the
    perpendicular span is reported as depth. Without one both are unknown.
    A datum is a declared model elevation, not assumed from the global origin.
    Bounds and patch area concern triangles, not usable walking surface.
    """
    scene = _prepare(objects)
    by_name = {obj.object_id:obj for obj in scene}
    groups = _groups(groups, known_ids=set(by_name))
    axes = axes or {}
    vertical_datums = vertical_datums or {}
    if (set(axes) | set(vertical_datums)) - set(groups) or any(
        not math.isfinite(value) for value in vertical_datums.values()
    ):
        raise ValueError("unknown group or invalid model datum")
    scene_sha = _digest(scene)
    views = {}
    for render in renders:
        frame, labels, ids = _validated_render(render, scene_sha, by_name)
        key = frame.camera.view_id
        if key in views:
            raise ValueError("duplicate camera ID in component inspection")
        views[key] = (labels, ids, int(np.count_nonzero(labels)))
    triangles = {
        group: np.asarray([t for i in ids for t in by_name[i].triangles],dtype=float).reshape(-1,3,3)
        for group,ids in groups.items()
    }
    parts = {
        group: {"object_ids": list(ids), "status": "modeled" if ids else "not_modeled",
                "model_dimensions": _dimensions(triangles[group], _axis(axes[group]) if group in axes else None,
                                                vertical_datums.get(group)),
                "views": {key:_view_summary(labels, obj_ids, ids, total)
                          for key,(labels,obj_ids,total) in views.items()}}
        for group,ids in groups.items()
    }
    relations = {}
    for probe in contacts:
        row = _contact(probe, triangles)
        if row["id"] in relations:
            raise ValueError("duplicate contact ID")
        relations[row["id"]] = row
    return {"scene_sha256": scene_sha, "dimension_scope":"model_only", "components":parts, "relations":relations}


def component_view_evidence(photo_masks, render_evidence, groups, *, projection, partition,
                            alignment_id=None, photo_source_id=None, visible=None):
    """Compare visible annotated pixels to each rendered component separately.

    Keep component photo masks disjoint; overlap between a slab envelope and a
    railing is not evidence that both occupy one pixel. An empty/no annotation
    yields unknown, not a reconstruction omission without positive evidence.
    """
    frame, labels, ids = _validated_render(render_evidence)
    groups = _groups(groups, known_ids=set(ids))
    if set(photo_masks)-set(groups):
        raise ValueError("unknown component in photo annotation")
    seen = np.zeros_like(labels, dtype=bool)
    roi = np.asarray(visible) if visible is not None else None
    if roi is not None and (roi.shape != seen.shape or roi.dtype != np.bool_):
        raise ValueError("visible ROI must be a boolean raster matching the frame")
    for value in photo_masks.values():
        mask = np.asarray(value)
        if mask.shape != seen.shape or mask.dtype != np.bool_:
            raise ValueError("component masks must be boolean rasters matching the frame")
        if np.any(seen & mask):
            raise ValueError("component photo masks must be disjoint")
        seen |= mask
    parts = {}
    for group, obj_ids in groups.items():
        observed = {} if group not in photo_masks else {"silhouette": photo_masks[group]}
        if visible is not None:
            observed["visible"] = visible
        rendered = {"silhouette": _label_mask(labels, ids, obj_ids)}
        r = compare_view(observed, rendered, projection=projection, partition=partition,
                         view_id=frame.camera.view_id, alignment_id=alignment_id, photo_source_id=photo_source_id)
        parts[group] = {
            "metric": r["metrics"]["silhouette"],
            "photo_mask_sha256": r["photo_sha256"] if group in photo_masks else None,
            "modeled_object_count": len(obj_ids),
        }
    return {"view_id": frame.camera.view_id, "alignment_id":alignment_id, "photo_source_id":photo_source_id,
            "projection":projection, "partition":partition, "components":parts}
