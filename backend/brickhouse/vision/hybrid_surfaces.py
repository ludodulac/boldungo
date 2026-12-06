"""Planar architectural hypotheses from a single coherent relative point group.

Spatially held cells challenge planes but are not independent photographs.
Polygons are observed extents approximated by a convex envelope, not solids.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np


def _span(a):
    return np.ptp(np.quantile(a, [.025, .975], axis=0), axis=0)


def _partition(xyz, uv, ids):
    if uv is None:
        _, _, axes = np.linalg.svd(xyz - np.median(xyz, axis=0), full_matrices=False)
        xy = xyz @ axes[:2].T
        lo, hi = np.quantile(xy, [.01, .99], axis=0)
        uv = np.divide(xy - lo, hi - lo, out=np.zeros_like(xy), where=hi > lo)
    ij = np.clip(np.floor(uv * 9).astype(int), 0, 8)
    reserve = (ij[:, 0] + 2 * ij[:, 1]) % 3 == 1
    return reserve, ij[:, 0] + 9 * ij[:, 1] + 81 * ids


def _plane(points):
    center = np.mean(points, axis=0)
    _, singular, basis = np.linalg.svd(points - center, full_matrices=False)
    if singular[1] <= 1e-10 * max(singular[0], 1e-12):
        return None
    normal = basis[2]
    if normal[np.argmax(abs(normal))] < 0:
        normal = -normal
    return center, normal, basis[:2]


def _ransac(points, eps, rng):
    n = len(points)
    pts = points[rng.choice(n, min(n, 2400), replace=False)] if n > 2400 else points
    triplets = rng.integers(len(pts), size=(240, 3))
    a, b, c = np.transpose(pts[triplets], (1, 0, 2))
    crosses = np.cross(b - a, c - a)
    norm = np.linalg.norm(crosses, axis=1)
    good = norm > eps**2
    if not np.any(good):
        return None
    normals = crosses[good] / norm[good, None]
    offsets = np.sum(a[good] * normals, axis=1)
    errors = abs(pts @ normals.T - offsets)
    winner = int(np.argmax(np.count_nonzero(errors <= eps, axis=0)))
    mask = abs(points @ normals[winner] - offsets[winner]) <= eps
    for _ in range(2):
        if np.count_nonzero(mask) < 3:
            return None
        fit = _plane(points[mask])
        if fit is None:
            return None
        center, normal, basis = fit
        mask = abs((points - center) @ normal) <= eps
    return center, normal, basis, mask


def _hull(points):
    """Andrew's convex hull, deterministic, no extra runtime dependency."""
    xy = sorted({tuple(p) for p in points})
    if len(xy) < 3:
        return np.asarray(xy)

    def half(seq):
        chain = []
        for point in seq:
            while len(chain) >= 2:
                p, q = chain[-2:]
                area = (q[0] - p[0]) * (point[1] - p[1]) - (q[1] - p[1]) * (point[0] - p[0])
                if area > 0:
                    break
                chain.pop()
            chain.append(point)
        return chain

    return np.asarray(half(xy)[:-1] + half(reversed(xy))[:-1])


def _distance_to_edges(points, ring):
    segment = np.roll(ring, -1, axis=0) - ring
    delta = points[:, None] - ring[None]
    length = np.sum(segment**2, axis=1)
    fraction = np.clip(np.sum(delta * segment, axis=2) / np.maximum(length, 1e-45), 0., 1.)
    return float(np.min(np.linalg.norm(delta - fraction[:, :, None] * segment, axis=2)))


def _inside_hull(xy, hull, tolerance):
    # Avoid a dense N x polygon-size allocation for many photos.
    inside = np.ones(len(xy), dtype=bool)
    for p, q in zip(hull, np.roll(hull, -1, axis=0), strict=True):
        edge = q - p
        d = xy - p
        inside &= edge[0] * d[:, 1] - edge[1] * d[:, 0] >= -tolerance * np.linalg.norm(edge)
    return inside


def _role(region, normal, up, span, center, subject_height, scale):
    if up is None or region == "unclassified":
        return "plane_unclassified"
    axis = abs(float(np.dot(normal, up)))
    height = float(center @ up)
    if axis < .28:
        return "wall_candidate" if region == "subject" and min(span) > .075 * scale else "upright_plane_unclassified"
    if axis > .95:
        if region == "context" and subject_height is not None and height < subject_height[0] + .07 * scale:
            return "ground_candidate"
        if region == "subject" and subject_height is not None and height > subject_height[0] + .12 * scale:
            return "elevated_plane_candidate"
        return "near_horizontal_plane_unclassified"
    if region == "subject" and subject_height is not None and height > np.mean(subject_height):
        return "sloped_plane_candidate"
    return "inclined_plane_unclassified"


def _projection_overlap(a, b, normal, eps):
    """Separating-axis check on convex patches projected onto the first plane."""
    edge = a[1] - a[0]
    axis = edge / np.linalg.norm(edge)
    basis = np.stack((axis, np.cross(normal, axis)))
    p, q = (a - a[0]) @ basis.T, (b - a[0]) @ basis.T
    for polygon in (p, q):
        for vec in np.roll(polygon, -1, axis=0) - polygon:
            norm = np.linalg.norm(vec)
            if norm <= 1e-12:
                continue
            n = np.array([vec[1], -vec[0]]) / norm
            rp, rq = p @ n, q @ n
            if max(float(rp.min()), float(rq.min())) > min(float(rp.max()), float(rq.max())) + eps:
                return False
    return True


def _relations(raw, eps):
    """Compare support-envelope boundaries, never establish physical contact."""
    for a, b in combinations(raw, 2):
        ca, na, va = a
        cb, nb, vb = b
        cosine = abs(float(na @ nb))
        # Sample edge interiors as well as vertices; distance is only a
        # witness bound and cannot prove a continuous seam along both planes.
        samples_a = np.concatenate([va, (np.roll(va, -1, axis=0) + va) * .5])
        samples_b = np.concatenate([vb, (np.roll(vb, -1, axis=0) + vb) * .5])
        gap = min(_distance_to_edges(samples_a, vb), _distance_to_edges(samples_b, va))
        offset_gap = abs(float((ca - cb) @ na))
        overlap = None
        if cosine > .985:
            overlap = _projection_overlap(va, vb, na, eps)
            if offset_gap <= 2 * eps:
                label = "compatible_coplanar_patches" if overlap or gap <= 3 * eps else "separated_coplanar_patches"
            else:
                label = "parallel_offsets_distinct_or_conflicting" if overlap else "parallel_disjoint_patches"
        elif gap <= 3 * eps:
            label = "possible_boundary_junction"
        else:
            label = "junction_unresolved"
        yield label, cosine, gap, overlap


def extract_surfaces(xyz, *, uv=None, up=None, subject_mask=None, view_ids=None, max_planes=8, seed=13):
    """Fit robust planar envelopes in an already-coherent local frame.

    UV is optional Nx2 normalized raster coordinates; view_ids report
    contributing photos, not independent metric evidence. False elements of
    subject_mask remain context and are assessed separately, not discarded.
    Supply a justified up hint to consider geometric roles. Otherwise
    surfaces remain unclassified. Units are the caller's original scale.
    """
    xyz = np.asarray(xyz, dtype=float)
    if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
        raise ValueError("xyz must be finite Nx3")
    n = len(xyz)
    if uv is not None:
        uv = np.asarray(uv, dtype=float)
        if uv.shape != (n, 2) or not np.isfinite(uv).all() or np.any((uv < 0) | (uv > 1)):
            raise ValueError("uv must be normalized Nx2")
    if up is not None:
        up = np.asarray(up, dtype=float)
        if up.shape != (3,) or not np.isfinite(up).all() or np.linalg.norm(up) <= 1e-12:
            raise ValueError("up must be a nonzero finite three-vector")
        up = up / np.linalg.norm(up)
    if view_ids is not None:
        labels = np.asarray(view_ids)
        if labels.shape != (n,):
            raise ValueError("view_ids must identify each point")
        _, encoded = np.unique(labels, return_inverse=True)
    else:
        encoded = np.zeros(n, dtype=int)
    if subject_mask is not None:
        subject_mask = np.asarray(subject_mask, dtype=bool)
        if subject_mask.shape != (n,):
            raise ValueError("subject_mask must identify each point")
    if not isinstance(max_planes, int) or not 1 <= max_planes <= 16:
        raise ValueError("max_planes must be between 1 and 16")

    result = {
        "surfaces": [], "relations": [], "metric_validated": False,
        "unit": "arbitrary_local_frame",
        "scope": "provisional convex patch envelopes; fit on separate spatial cells, not independent photographs",
        "up_used": up is not None, "subject_mask_used": subject_mask is not None,
        "unknown": ["material", "openings", "supports", "stairs", "hidden_extent", "watertight_structure"],
        "input_points": n,
    }
    if n < 36:
        return result

    # Subject span sets the normalized error threshold when available:
    # distant context outliers cannot broaden tolerance inside house.
    focus = xyz[subject_mask] if subject_mask is not None and np.count_nonzero(subject_mask) >= 36 else xyz
    scale = float(np.linalg.norm(_span(focus)))
    if scale < 1e-10:
        return result
    eps = .012 * scale
    result.update(tolerance_local_units=eps, local_span_units=scale)
    reserve, cells = _partition(xyz, uv, encoded)
    groups = ([("unclassified", np.ones(n, dtype=bool))] if subject_mask is None
              else [("subject", subject_mask), ("context", ~subject_mask)])
    height = np.quantile(focus @ up, [.05, .95]) if up is not None and subject_mask is not None else None
    rng = np.random.default_rng(seed)
    raw = []
    for region, selected in groups:
        # Keep a share for context if it is actually represented in input.
        has_context = subject_mask is not None and np.count_nonzero(~subject_mask) >= 36
        limit = ((max_planes + 1) // 2 if region == "subject" and has_context else max_planes)
        active_fit = np.flatnonzero(selected & ~reserve)
        active_hold = np.flatnonzero(selected & reserve)
        minimum = max(18, int(.045 * len(active_fit)))
        attempted = 0
        kept = 0
        while len(active_fit) >= minimum and len(raw) < max_planes and kept < limit and attempted < max_planes + 4:
            attempted += 1
            shape = _ransac(xyz[active_fit], eps, rng)
            if shape is None:
                break
            center, normal, basis, fit_ok = shape
            fit_ix = active_fit[fit_ok]
            active_fit = active_fit[~fit_ok]
            if len(fit_ix) < minimum:
                break
            planar = (xyz[fit_ix] - center) @ basis.T
            dims = _span(planar)
            if min(dims) <= 2.5 * eps:
                continue
            lo, hi = np.quantile(planar, [.015, .985], axis=0)
            interior = planar[np.all((planar >= lo) & (planar <= hi), axis=1)]
            if len(interior) > 4000:
                interior = interior[rng.choice(len(interior), 4000, replace=False)]
            hull = _hull(interior)
            if len(hull) < 3:
                continue

            hold = xyz[active_hold] - center
            height_err = abs(hold @ normal)
            in_hull = _inside_hull(hold @ basis.T, hull, eps)
            hold_ok = (height_err <= eps) & in_hull
            hold_ix = active_hold[hold_ok]
            occupied_fit = len(np.unique(cells[fit_ix] % 81))
            occupied_hold = len(np.unique(cells[hold_ix] % 81))
            status = ("supported_relative_plane" if len(hold_ix) >= 10 and occupied_hold >= 3 and occupied_fit >= 4
                      else "provisional_weak_reserve")
            if status == "supported_relative_plane":
                active_hold = active_hold[~hold_ok]
            verts = hull @ basis + center
            identifier = f"plane-{len(raw)+1:02d}"
            role = _role(region, normal, up, dims, center, height, scale)
            alternatives = {
                "wall_candidate": ["facade", "parapet", "masonry_side", "neighbor_leakage"],
                "ground_candidate": ["terrain", "road_surface", "paving"],
                "elevated_plane_candidate": ["deck", "landing", "roof_plane"],
                "sloped_plane_candidate": ["roof", "ramp", "occlusion_artifact"],
                "upright_plane_unclassified": ["post_face", "jamb", "thin_vertical_patch", "background"],
            }
            result["surfaces"].append({
                "id": identifier, "role": role, "unresolved_role_alternatives": alternatives.get(role, []),
                "region": region, "status": status, "normal": normal.tolist(),
                "offset": float(normal @ center), "center": center.tolist(), "vertices": verts.tolist(),
                "fit_points": len(fit_ix), "reserve_points": len(hold_ix),
                "fit_cells": occupied_fit, "reserve_cells": occupied_hold,
                "reserve_views": len(np.unique(encoded[hold_ix])) if view_ids is not None else None,
                "fit_median_distance": float(np.median(abs((xyz[fit_ix] - center) @ normal))),
                "reserve_median_inlier_distance": float(np.median(height_err[hold_ok])) if len(hold_ix) else None,
                "extent_provisional": True,
            })
            raw.append((center, normal, verts))
            kept += 1
    for (a, b), (label, cosine, gap, overlap) in zip(
            combinations(result["surfaces"], 2), _relations(raw, eps), strict=True):
        names = {a["role"], b["role"]}
        inquiry = None
        trusted = all(x["status"] == "supported_relative_plane" for x in (a, b))
        if trusted and label == "possible_boundary_junction":
            if a["role"] == b["role"] == "wall_candidate" and cosine < .28:
                inquiry = "wall_corner_candidate"
            elif names == {"ground_candidate", "wall_candidate"}:
                inquiry = "grade_to_wall_junction_candidate"
            elif names == {"elevated_plane_candidate", "wall_candidate"}:
                inquiry = "elevated_plane_to_wall_junction_candidate"
        if trusted and label == "parallel_offsets_distinct_or_conflicting":
            if a["role"] == b["role"] == "wall_candidate":
                inquiry = "test_duplicate_depth_or_parallel_facades"
            elif names == {"ground_candidate", "elevated_plane_candidate"}:
                inquiry = "test_distinct_levels_not_common_ground"
        result["relations"].append({
            "first": a["id"], "second": b["id"], "status": label,
            "architectural_inquiry": inquiry, "absolute_normal_cosine": cosine,
            "sampled_boundary_gap": gap, "overlap_if_parallel": overlap, "geometry_only": True,
        })
    return result
