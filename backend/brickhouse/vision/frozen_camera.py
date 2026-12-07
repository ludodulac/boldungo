"""Refine a pinhole camera without granting the optimizer any geometry degrees of freedom."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class CameraPose:
    """OpenCV camera convention, in the coordinates of the supplied frozen scene."""
    center: tuple[float, float, float]
    rotation_rows: tuple[tuple[float, float, float], ...]
    focal_px: float
    image_size: tuple[int, int]

    @property
    def principal(self):
        return tuple(v * .5 for v in self.image_size)

    def project(self, world):
        camera = (np.asarray(world, dtype=float) - self.center) @ np.asarray(self.rotation_rows).T
        den = camera[:, 2]
        guard = np.where(np.abs(den) > 1e-8, den, 1e-8)
        return camera[:, :2] / guard[:, None] * self.focal_px + self.principal, den

    def serializable(self):
        return dict(center=self.center, rotation_rows=self.rotation_rows, focal_px=self.focal_px,
                    principal=self.principal, image_size=self.image_size)


def look_at(eye, target, focal_px, image_size):
    """Match a Blender -Z forward, Y up camera looking toward a target."""
    eye = np.asarray(eye, dtype=float)
    forward = np.asarray(target, dtype=float) - eye
    forward = forward / np.linalg.norm(forward)
    right = np.cross(forward, [0., 0., 1.])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    return CameraPose(tuple(eye), tuple(map(tuple, [right, down, forward])), float(focal_px), tuple(image_size))


def error_summary(camera, xyz, pixels, groups=None):
    """Only direct reprojection error; no hidden calibration or scene fitting."""
    p, depth = camera.project(xyz)
    if np.any(depth <= 0):
        return {"status": "point_behind_camera", "rms_px": None, "median_px": None, "by_group": {}}
    e = np.linalg.norm(p - np.asarray(pixels, dtype=float), axis=1)
    info = {"status": "projected", "rms_px": float(np.sqrt(np.mean(e**2))),
            "median_px": float(np.median(e)), "by_group": {}}
    if groups is not None:
        groups = np.asarray(groups)
        info["by_group"] = {str(g): float(np.median(e[groups == g])) for g in np.unique(groups)}
    return info


def fit_camera_profile(world, pixels, *, groups, image_size, focal_px_options,
                       initial=None, sigma_px=3.0, center_bounds=None, axis_lines=()):
    """Profile focal hypothesis; fit reprojection only on labeled host anchors.

    Each group has equal total contribution before the robust loss. Focal options
    are specified before fitting; selection uses host error only. Optional
    center bounds encode witnessed side-of-building rather than geometry edits.
    Held-out
    features must not be passed into this function.
    Returns ranked (pose, diagnostics) tuples, not an asserted metric calibration.
    OpenCV and SciPy are dependencies of this optional benchmark.
    """
    import cv2 as cv
    from scipy.optimize import least_squares

    xyz, uv = np.asarray(world, dtype=float), np.asarray(pixels, dtype=float)
    gids = np.asarray(groups, dtype=str)
    if (xyz.ndim != 2 or xyz.shape[1] != 3 or len(xyz) < 4
        or uv.shape != (len(xyz), 2) or gids.shape != (len(xyz),)
        or not np.isfinite(xyz).all() or not np.isfinite(uv).all()
        or np.linalg.matrix_rank(xyz - xyz.mean(axis=0)) < 2):
        raise ValueError("Need at least four finite noncollinear 3D/image anchors")
    if len(image_size) != 2 or min(image_size) <= 0 or sigma_px <= 0:
        raise ValueError("Image size and robust error scale must be positive")
    options = tuple(sorted(set(float(f) for f in focal_px_options)))
    if not options or not np.isfinite(options).all() or options[0] <= 0:
        raise ValueError("Focal candidates must be finite and positive")
    counts = {g: int(sum(gids == g)) for g in set(gids)}
    weights = np.array([(len(xyz) / (len(counts) * counts[g]))**.5 for g in gids])
    if center_bounds is None:
        lower, upper = np.full(3, -np.inf), np.full(3, np.inf)
    else:
        lower, upper = map(lambda z: np.asarray(z, dtype=float), center_bounds)
        if lower.shape != (3,) or upper.shape != (3,) or np.any(np.isnan(lower)) or np.any(np.isnan(upper)) or np.any(lower>=upper):
            raise ValueError("Invalid camera center bounds")
    bounds=(np.r_[np.full(3,-np.inf),lower],np.r_[np.full(3,np.inf),upper])
    axes, mids, directions, spans = [], [], [], []
    for axis, segment in axis_lines:
        axis, segment = np.asarray(axis,dtype=float),np.asarray(segment,dtype=float)
        if axis.shape != (3,) or segment.shape != (2,2) or not np.isfinite(axis).all() or not np.isfinite(segment).all():
            raise ValueError("Invalid image segment/world axis witness")
        if np.linalg.norm(axis) == 0 or np.linalg.norm(segment[1]-segment[0]) == 0:
            raise ValueError("Degenerate axis or segment")
        axes.append(axis/np.linalg.norm(axis))
        mids.append(segment.mean(axis=0))
        v = segment[1]-segment[0]
        spans.append(np.linalg.norm(v))
        directions.append(v/np.linalg.norm(v))
    axes = np.asarray(axes).reshape(-1,3)
    mids = np.asarray(mids).reshape(-1,2)
    directions = np.asarray(directions).reshape(-1,2)
    spans = np.asarray(spans)
    cx, cy = np.array(image_size, dtype=float)*.5
    k = lambda f: np.array([[f, 0, cx], [0, f, cy], [0, 0, 1]], dtype=float)
    ranked = []
    for f in options:
        trial = []
        if initial is not None:
            r = np.asarray(initial.rotation_rows)
            trial.append(np.r_[cv.Rodrigues(r)[0].ravel(), initial.center])
        for method in (cv.SOLVEPNP_SQPNP, cv.SOLVEPNP_IPPE):
            try:
                _, rs, ts, _ = cv.solvePnPGeneric(xyz, uv, k(f), None, flags=method)
            except cv.error:
                continue
            trial.extend(np.r_[r.ravel(), -cv.Rodrigues(r)[0].T @ t.ravel()] for r, t in zip(rs, ts, strict=True))
        def evaluate(pose):
            r = cv.Rodrigues(pose[:3])[0]
            cam = (xyz - pose[3:]) @ r.T
            z = cam[:, 2]
            projected = cam[:, :2] / np.maximum(z[:, None], 1e-5) * f + [cx, cy]
            return projected, z, r
        def residual(pose):
            p, z, r = evaluate(pose)
            dirs = axes @ r.T
            vp = dirs[:, :2]*f + ([cx,cy]-mids)*dirs[:,2,None]
            norms = np.linalg.norm(vp,axis=1)
            sins = (vp[:,0]*directions[:,1]-vp[:,1]*directions[:,0])/np.maximum(1.e-9,norms)
            # Convert angular error into an interpretable displacement across each line.
            return np.r_[((p - uv) * weights[:, None]).ravel(), np.maximum(0., .001 - z)*f,
                         .72*np.minimum(spans, 120.)*sins]
        best = None
        for seed in trial:
            if not np.isfinite(seed).all() or np.any(seed[3:] < lower) or np.any(seed[3:] > upper) or np.any(evaluate(seed)[1] <= 0):
                continue
            solved = least_squares(residual, seed, loss="soft_l1", f_scale=sigma_px,
                                   max_nfev=160, xtol=1.e-9, bounds=bounds)
            _, z, r = evaluate(solved.x)
            if np.any(z <= 0) or not np.isfinite(solved.cost):
                continue
            if best is None or solved.cost < best[0]:
                best = (float(solved.cost), CameraPose(tuple(solved.x[3:]), tuple(map(tuple, r)), f, tuple(image_size)))
        if best is None:
            continue
        cost, cam = best
        diagnostics = error_summary(cam, xyz, uv, gids)
        diagnostics["robust_cost"] = cost
        ranked.append((cam, diagnostics))
    return sorted(ranked, key=lambda a: a[1]["robust_cost"])


def image_line_candidates(rgb, *, roi=None, top=8):
    """Automatic finite lines, optionally in a rough subject region.

    Reuses BOLDÜNGO's LSD extractor. Uprights are orientation/length proposals;
    apparent roof edges rank long obliques near the upper band with a brightness
    or chroma contrast consistent with sky above. Not semantic recognition.
    Does not consume any manually identified window/roof/terrace landmarks.
    """
    from .architectural_image_cues import line_segments
    h, w = rgb.shape[:2]
    l, t, r, b = (0., 0., 1., 1.) if roi is None else roi
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1):
        raise ValueError("ROI is a normalized box")
    raw = line_segments(rgb, max_count=240)
    out = {"uprights": [], "apparent_eaves": [], "roi_scope": "whole_image" if roi is None else "rough_subject_box"}
    for i, pair in enumerate(raw):
        m = pair.mean(axis=0)
        if not (l*w <= m[0] <= r*w and t*h <= m[1] <= b*h):
            continue
        a, vs = sorted(pair, key=lambda p: p[0])
        vx, vy = vs - a
        span = float(np.linalg.norm(vs - a))
        if span < 1:
            continue
        value = {"endpoints": np.asarray(pair).tolist(), "pixel_length": span}
        if abs(vx) <= abs(vy)*.28 and span >= .04*h:
            out["uprights"].append((span, i, value))
        if abs(vy) > abs(vx)*1.12 or span < .12*w or m[1] >= (t + .72*(b-t))*h:
            continue
        steps = a + np.linspace(.18, .82, 9)[:, None]*(vs-a)
        n = np.asarray((vy, -vx))/span
        above = np.round(steps + 5.*n).astype(int)
        below = np.round(steps - 5.*n).astype(int)
        if not all(((p[:,0]>=0)&(p[:,0]<w)&(p[:,1]>=0)&(p[:,1]<h)).all() for p in (above,below)):
            continue
        gp = rgb[above[:,1],above[:,0]].astype(float)
        gm = rgb[below[:,1],below[:,0]].astype(float)
        contrast = np.median((gp-gm).mean(axis=1) + .35*((gp[:,2]-gp[:,0])-(gm[:,2]-gm[:,0])))
        if contrast > 4:
            value["above_minus_below"] = float(contrast)
            out["apparent_eaves"].append((span*(1+min(float(contrast),100)/70), i, value))
    for k in ("uprights", "apparent_eaves"):
        out[k] = [v for _, _, v in sorted(out[k], key=lambda x:(-x[0],x[1]))[:top]]
    out["meaning"] = "Automatic image candidates; adjacent buildings, shadows and trim remain competitors"
    return out
