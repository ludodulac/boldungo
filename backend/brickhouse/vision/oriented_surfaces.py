"""Finite local surfaces. Orientation, identity and visibility are separate tests."""
from dataclasses import dataclass
import numpy as np

from .hybrid_surfaces import _ransac


@dataclass(frozen=True)
class Plane:
    center: np.ndarray
    normal: np.ndarray

    def residual(self, points):
        return np.abs((np.asarray(points) - self.center) @ self.normal)


def fit_patch(xyz, uv, tolerance, *, cell=5):
    """Fit on alternating image cells, then assess withheld cells, never refit to them."""
    xyz, uv = np.asarray(xyz, float), np.asarray(uv, float)
    if len(xyz) != len(uv) or tolerance <= 0 or cell <= 0:
        raise ValueError("Invalid patch samples or tolerance")
    good = np.isfinite(xyz).all(axis=1) & np.isfinite(uv).all(axis=1)
    xyz, uv = xyz[good], uv[good]
    hold = np.floor(uv / cell).astype(int).sum(axis=1) % 3 == 1
    if np.count_nonzero(hold) < 6 or np.count_nonzero(~hold) < 9:
        return None, {"status": "insufficient_spatial_support"}
    got = _ransac(xyz[~hold], tolerance, np.random.default_rng(42))
    if got is None:
        return None, {"status": "degenerate_plane"}
    center, normal, _, train = got
    fit = Plane(center, normal)
    deviation = fit.residual(xyz[hold])
    return fit, {"status": "fitted", "fit_n": int((~hold).sum()), "held_n": int(hold.sum()),
                 "fit_fraction": float(train.mean()), "held_fraction": float((deviation <= tolerance).mean()),
                 "held_median_in_tolerance_units": float(np.median(deviation) / tolerance)}


def orientation_gap(first, second):
    a, b = np.asarray(first, float), np.asarray(second, float)
    lengths = np.linalg.norm(a) * np.linalg.norm(b)
    if not np.isfinite(lengths) or lengths <= 1e-12:
        raise ValueError("Orientation requires two finite, nonzero vectors")
    return float(np.degrees(np.arccos(np.clip(abs(a @ b) / lengths, 0, 1))))


def unproject(uv, depth, k, rt):
    local = np.linalg.solve(k, np.c_[uv, np.ones(len(uv))].T).T * np.asarray(depth)[:, None]
    return (local - rt[:, 3]) @ rt[:, :3]


def project(points, k, rt):
    camera = np.asarray(points) @ rt[:, :3].T + rt[:, 3]
    screen = camera @ k.T
    z = camera[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        return screen[:, :2] / z[:, None], z


def intersect_pixels(uv, plane, k, rt):
    """One finite forward ray-plane hit per image coordinate; invalid hits become NaN."""
    camera = -rt[:, :3].T @ rt[:, 3]
    rays = np.linalg.solve(k, np.c_[uv, np.ones(len(uv))].T).T @ rt[:, :3]
    den = rays @ plane.normal
    depth = np.full(len(uv), np.nan)
    np.divide((plane.center - camera) @ plane.normal, den, out=depth, where=np.abs(den) > 1e-10)
    depth[depth <= 0] = np.nan
    return camera + rays * depth[:, None], depth


def ray_evidence(predicted, observed, tolerance, observed_valid):
    """An occluder is not visible support. Missing samples are not holes."""
    predicted, observed = np.asarray(predicted), np.asarray(observed)
    valid = (np.asarray(observed_valid, bool) & np.isfinite(predicted) & np.isfinite(observed)
             & (predicted > 0) & (observed > 0))
    residual = observed - predicted
    return {
        "supported": int((valid & (np.abs(residual) <= tolerance)).sum()),
        "potentially_hidden": int((valid & (residual < -tolerance)).sum()),
        "predicted_in_front_of_evidence": int((valid & (residual > tolerance)).sum()),
        "unobserved": int((~valid).sum()),
    }


def compare_planes(a, b, points_on_b, tolerance):
    """Test normal AND offset; a parallel flat wall does not identify a surface."""
    gap = orientation_gap(a.normal, b.normal)
    distance = a.residual(points_on_b)
    return {"angle_deg": gap,
            "reference_offset_in_tolerance_units": float(a.residual(b.center) / tolerance),
            "holdout_median_in_tolerance_units": float(np.median(distance) / tolerance),
            "holdout_supported_fraction": float((distance <= tolerance).mean())}


def inverse_depth_normal(depth, xy, k):
    """Fit affine disparity inside a visible patch, in the chosen camera bracket.

    Unknown additive disparity biases the camera normal. This is diagnostic,
    not an independent metric normal or a way to place a plane in the scene.
    """
    depth, xy = np.asarray(depth, float), np.asarray(xy, float)
    rays = np.linalg.solve(k, np.c_[xy, np.ones(len(xy))].T).T
    good = np.isfinite(depth) & np.isfinite(rays).all(axis=1)
    if good.sum() < 12:
        return None
    rays, depth = rays[good], depth[good]
    if np.linalg.matrix_rank(rays) < 3:
        return None
    coef = np.linalg.lstsq(rays, depth, rcond=None)[0]
    for _ in range(3):
        error = np.abs(rays @ coef - depth)
        mask = error <= np.quantile(error, .75)
        if np.linalg.matrix_rank(rays[mask]) < 3:
            return None
        coef = np.linalg.lstsq(rays[mask], depth[mask], rcond=None)[0]
    return coef / np.linalg.norm(coef) if np.linalg.norm(coef) > 1e-10 else None
