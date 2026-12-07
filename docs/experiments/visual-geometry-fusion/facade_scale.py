"""Experimental scaling from independently rectified wall planes and broad component priors.

Input anchor endpoints are manually read; no survey measurements or previous meshes.
Fractions are projected on a rectangular façade, not lengths in world space.
"""
import cv2 as cv
import numpy as np


def rectified_deltas(corners, observations):
    """Return |du| or |dv| for named coplanar segments after image rectification."""
    quad = np.asarray(corners, np.float32)
    if quad.shape != (4, 2) or not cv.isContourConvex(quad) or abs(cv.contourArea(quad)) < 100:
        raise ValueError("Degenerate or crossed reference plane")
    transform = cv.getPerspectiveTransform(quad, np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32))
    result = {}
    for name, (axis, p, q) in observations.items():
        delta = np.diff(cv.perspectiveTransform(np.array([[p, q]], dtype=np.float64), transform)[0], axis=0)[0]
        if abs(delta[axis]) <= 1e-4 or abs(delta[1-axis]) > abs(delta[axis])*.22:
            raise ValueError(f"{name}: segment not aligned within the reference plane")
        result[name] = float(abs(delta[axis]))
    return result


def estimate(corner_variants, observations, priors):
    """Keep replicas grouped by family; separate same-axis agreement and envelopes."""
    variants = [rectified_deltas(corners, observations) for corners in corner_variants]
    grouped = {}
    for name, (axis, *_) in observations.items():
        family, low, high = priors[name]
        if not 0 < low < high:
            raise ValueError(f"{name}: invalid prior")
        fracs = [d[name] for d in variants]
        grouped.setdefault((axis, family), []).append((low/max(fracs), high/min(fracs)))
    result = {}
    for axis in (0, 1):
        bounds = {f: (min(x[0] for x in v), max(x[1] for x in v))
                  for (a, f), v in grouped.items() if a == axis}
        if not bounds:
            continue
        low, high = max(r[0] for r in bounds.values()), min(r[1] for r in bounds.values())
        result["width" if axis == 0 else "height"] = {
            "family_bounds": bounds,
            "agreement": [low, high] if len(bounds) > 1 and low <= high else None,
            "status": "single_family" if len(bounds) == 1 else ("overlap" if low <= high else "conflict"),
        }
    return result
