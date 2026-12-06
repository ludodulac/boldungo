"""Deterministic architectural render evidence; not photographic certification.

Coordinates are world-space metres, Z up. Canonical views share one immutable
triangle revision; the depth/label pass measures visibility independently of
RGB colours. No API credentials, network or GPU are needed.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import struct
from typing import Iterable
import zlib

import numpy as np

Point = tuple[float, float, float]
Triangle = tuple[Point, Point, Point]
RGB = tuple[int, int, int]
RENDERER_VERSION = "boldungo.ortho-label-depth.v1"
_BACKGROUND: RGB = (245, 246, 248)


@dataclass(frozen=True)
class MeshObject:
    object_id: str
    triangles: tuple[Triangle, ...]
    rgb: RGB = (110, 125, 140)


@dataclass(frozen=True)
class Camera:
    view_id: str
    eye: Point
    target: Point
    span: float
    up: Point = (0, 0, 1)
    focal_px: float | None = None  # optional pinhole camera; span stays orthographic otherwise


@dataclass(frozen=True)
class ObjectPixels:
    object_id: str
    projected_pixels: int
    visible_pixels: int
    bounds_px: tuple[int, int, int, int] | None
    depth_m: tuple[float, float] | None


@dataclass(frozen=True)
class RenderedView:
    camera: Camera
    scene_sha256: str
    image_png: bytes
    object_pixels: tuple[ObjectPixels, ...]
    width: int
    height: int
    labels_sha256: str
    renderer: str = RENDERER_VERSION

    @property
    def image_sha256(self) -> str:
        return hashlib.sha256(self.image_png).hexdigest()


def _prepare(objects: Iterable[MeshObject]) -> tuple[MeshObject, ...]:
    prepared = []
    ids = set()
    count = 0
    for obj in objects:
        if not isinstance(obj.object_id, str) or not obj.object_id.strip() or obj.object_id in ids:
            raise ValueError("mesh IDs must be unique non-empty strings")
        ids.add(obj.object_id)
        if len(obj.rgb) != 3 or any(type(c) is not int or not 0 <= c <= 255 for c in obj.rgb):
            raise ValueError("RGB channels must be integers between 0 and 255")
        a = np.asarray(obj.triangles, dtype=float)
        if a.ndim != 3 or a.shape[1:] != (3, 3) or not len(a) or not np.isfinite(a).all():
            raise ValueError("mesh objects need finite three-dimensional triangles")
        count += len(a)
        if count > 20_000 or len(prepared) >= 1_024:
            raise ValueError("architecture render budget exceeded")
        if np.max(np.abs(a)) > 1e6:
            raise ValueError("geometry exceeds supported metre bounds")
        if np.any(np.linalg.norm(np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]), axis=1) < 1e-12):
            raise ValueError(f"degenerate 3D triangle: {obj.object_id}")
        triangles = tuple(tuple(tuple(float(x) if x else 0.0 for x in p) for p in t) for t in a)
        prepared.append(MeshObject(obj.object_id, triangles, tuple(obj.rgb)))
    return tuple(sorted(prepared, key=lambda a: a.object_id))


def _digest(objects: tuple[MeshObject, ...]) -> str:
    payload = [(o.object_id, o.triangles, o.rgb) for o in objects]
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def scene_sha256(objects: Iterable[MeshObject]) -> str:
    """Order-independent object identity, sensitive to vertices and materials."""
    return _digest(_prepare(objects))


def _camera_basis(camera: Camera):
    eye, target, up = (np.asarray(point, dtype=float) for point in (camera.eye, camera.target, camera.up))
    if (any(p.shape != (3,) or not np.isfinite(p).all() for p in (eye, target, up))
        or not math.isfinite(camera.span) or not 1e-6 <= camera.span <= 1e6):
        raise ValueError("camera needs finite vectors and a bounded positive span")
    if camera.focal_px is not None and (not math.isfinite(camera.focal_px) or not 1<=camera.focal_px<=1e5):
        raise ValueError("Pinhole focal length must be positive and bounded.")
    forward = target - eye
    n = np.linalg.norm(forward)
    up_n = np.linalg.norm(up)
    if n < 1e-9 or up_n < 1e-9:
        raise ValueError("camera vectors are degenerate")
    forward /= n
    right = np.cross(forward, up / up_n)
    n = np.linalg.norm(right)
    if n < 1e-9:
        raise ValueError("camera up vector is parallel to view")
    right /= n
    return eye, target, forward, right, np.cross(right, forward)


def _screen_triangle(triangle, basis, span, width, height, focal_px=None):
    eye, target, forward, right, up = basis
    points = np.asarray(triangle)
    facing = (points - eye) @ forward
    # Sutherland–Hodgman clips edges crossing the near plane; behind-camera
    # geometry is not silently projected as if it were in front.
    near = 1e-6
    clipped = []
    for i, current in enumerate(points):
        previous = points[i - 1]
        z0, z1 = facing[i - 1], facing[i]
        if (z0 >= near) != (z1 >= near):
            clipped.append(previous + (current - previous) * ((near - z0) / (z1 - z0)))
        if z1 >= near:
            clipped.append(current)
    if len(clipped) < 3:
        return
    points = np.asarray(clipped)
    scale = height / span
    depth = (points - eye) @ forward
    if focal_px is None:
        projected = np.column_stack((((points - target) @ right) * scale + width / 2,
                                    -((points - target) @ up) * scale + height / 2, depth))
    else:
        projected = np.column_stack((((points-eye) @ right) * focal_px / depth + width/2,
                                    -((points-eye) @ up) * focal_px / depth + height/2, depth))
    for i in range(1, len(projected) - 1):
        yield projected[[0, i, i + 1]]


def _samples(triangle, width, height, *, perspective=False):
    a, b, c = triangle
    x0 = max(0, math.floor(min(a[0], b[0], c[0])))
    x1 = min(width, math.ceil(max(a[0], b[0], c[0])))
    y0 = max(0, math.floor(min(a[1], b[1], c[1])))
    y1 = min(height, math.ceil(max(a[1], b[1], c[1])))
    det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
    if abs(det) < 1e-10 or x1 <= x0 or y1 <= y0:
        return None
    x = np.arange(x0, x1)[None, :] + .5 - a[0]
    y = np.arange(y0, y1)[:, None] + .5 - a[1]
    u = (x * (c[1] - a[1]) - y * (c[0] - a[0])) / det
    v = (y * (b[0] - a[0]) - x * (b[1] - a[1])) / det
    inside = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
    if perspective:
        inverse_z = (1-u-v)/a[2] + u/b[2] + v/c[2]
        z = np.divide(1.,inverse_z,out=np.full_like(inverse_z,np.inf),where=inverse_z>0)
    else:
        z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
    return np.s_[y0:y1, x0:x1], inside, z


def _png(image: np.ndarray) -> bytes:
    def chunk(name: bytes, content: bytes) -> bytes:
        return struct.pack(">I", len(content)) + name + content + struct.pack(">I", zlib.crc32(name + content))
    h, w, _ = image.shape
    rows = b"".join(b"\x00" + row.tobytes() for row in image)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, level=6)) + chunk(b"IEND", b""))


def _render(objects, camera, digest, width, height, *, include_pixels=False):
    basis = _camera_basis(camera)
    labels = np.zeros((height, width), dtype=np.int32)
    depth = np.full((height, width), np.inf)
    counts = []
    silhouette = np.zeros((height, width), dtype=bool)
    lit = None if camera.focal_px is None else np.full((height,width,3),_BACKGROUND,dtype=np.uint8)
    light=np.asarray((-.65,-.4,.75))
    light/=np.linalg.norm(light)
    for index, obj in enumerate(objects, 1):
        silhouette.fill(False)
        for t in obj.triangles:
            if lit is not None:
                normal=np.cross(np.asarray(t[1])-t[0],np.asarray(t[2])-t[0])
                shade=.52+.48*abs(normal@light)/np.linalg.norm(normal)
                color=np.asarray(obj.rgb)*shade
            for projected in _screen_triangle(t, basis, camera.span, width, height, camera.focal_px):
                sample = _samples(projected, width, height, perspective=camera.focal_px is not None)
                if sample is None:
                    continue
                region, inside, z = sample
                silhouette[region] |= inside
                # Stable object-ID ordering breaks ties on shared surfaces.
                depths = depth[region]
                write = inside & (z < depths - 1e-9)
                depths[write] = z[write]
                labels[region][write] = index
                if lit is not None:
                    lit[region][write]=color
        counts.append(int(silhouette.sum()))
    palette = np.asarray([_BACKGROUND, *(o.rgb for o in objects)], dtype=np.uint8)
    metrics = []
    for index, (obj, projected_count) in enumerate(zip(objects, counts), 1):
        yy, xx = np.where(labels == index)
        bounds = None
        distances = None
        if len(xx):
            bounds = (int(xx.min()), int(yy.min()), int(xx.max()), int(yy.max()))
            z = depth[yy, xx]
            distances = (float(z.min()), float(z.max()))
        metrics.append(ObjectPixels(obj.object_id, projected_count, len(xx), bounds, distances))
    mask_hash = hashlib.sha256(labels.astype("<i4", copy=False).tobytes()).hexdigest()
    rgb = palette[labels] if lit is None else lit
    rendered = RenderedView(camera, digest, _png(rgb), tuple(metrics), width, height, mask_hash)
    return (rendered, rgb, labels) if include_pixels else rendered


def render_views(objects: Iterable[MeshObject], cameras: Iterable[Camera], *,
                 width: int = 480, height: int = 360) -> tuple[RenderedView, ...]:
    """Render fixed geometric views, not independent house candidates."""
    if not all(type(v) is int and 16 <= v <= 1024 for v in (width, height)):
        raise ValueError("resolution must be between 16 and 1024 pixels per axis")
    views = tuple(cameras)
    if not 1 <= len(views) <= 16 or len({c.view_id for c in views}) != len(views):
        raise ValueError("provide 1–16 distinct camera identifiers")
    if any(not isinstance(c.view_id, str) or not c.view_id.strip() for c in views):
        raise ValueError("camera IDs must be non-empty strings")
    prepared = _prepare(objects)
    digest = _digest(prepared)
    return tuple(_render(prepared, cam, digest, width, height) for cam in views)


def inspect_views(objects: Iterable[MeshObject], cameras: Iterable[Camera],
                  views: Iterable[RenderedView], *, width: int = 480, height: int = 360) -> dict:
    """Compare stored images against the scene and independently measured visibility.

    An image from a different camera/scene never passes even when it happens to
    look identical. Missing visible geometry is reported separately from modal
    object overlap/physical analysis and is not evidence that a feature is absent.
    """
    refs = render_views(objects, cameras, width=width, height=height)
    candidates = {}
    issues = []
    def fail(code, **kwargs):
        issues.append({"code": code, **kwargs})
    for view in views:
        key = view.camera.view_id
        if key in candidates:
            fail("DUPLICATE_RENDER", view_id=key)
        candidates[key] = view
    expected_ids = {ref.camera.view_id for ref in refs}
    for key in sorted(set(candidates) - expected_ids):
        fail("UNEXPECTED_VIEW", view_id=key)
    for ref in refs:
        key = ref.camera.view_id
        candidate = candidates.get(key)
        if candidate is None:
            fail("MISSING_VIEW", view_id=key)
            continue
        if candidate.scene_sha256 != ref.scene_sha256:
            fail("SCENE_REVISION_MISMATCH", view_id=key)
        if (candidate.camera, candidate.width, candidate.height, candidate.renderer) != (
            ref.camera, ref.width, ref.height, ref.renderer
        ):
            fail("CAMERA_OR_RENDERER_MISMATCH", view_id=key)
        if candidate.image_sha256 != ref.image_sha256:
            fail("RGB_RENDER_MISMATCH", view_id=key)
        if candidate.labels_sha256 != ref.labels_sha256 or candidate.object_pixels != ref.object_pixels:
            fail("GEOMETRY_BUFFER_MISMATCH", view_id=key)
        if not any(item.visible_pixels for item in ref.object_pixels):
            fail("EMPTY_VIEW", view_id=key)
    unseen = [
        item.object_id for item in refs[0].object_pixels
        if not any(any(m.object_id == item.object_id and m.visible_pixels for m in r.object_pixels) for r in refs)
    ]
    return {"render_consistent": not issues, "scene_sha256": refs[0].scene_sha256,
            "issues": issues, "not_visible_in_any_view": unseen,
            "view_count": len(refs), "photo_comparison": "not_performed",
            "structural_certification": False}


def _read_input(path):
    from pathlib import Path
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if raw.get("schema_version") != "boldungo.mesh-review.v1":
        raise ValueError("expected boldungo.mesh-review.v1")
    objects = tuple(MeshObject(obj["object_id"], obj["triangles"], obj.get("rgb", (110, 125, 140)))
                    for obj in raw["objects"])
    cameras = tuple(Camera(c["view_id"], tuple(c["eye"]), tuple(c["target"]),
                           c["span"], tuple(c.get("up", (0, 0, 1))), c.get("focal_px")) for c in raw["cameras"])
    return objects, cameras, raw.get("width", 480), raw.get("height", 360)


def _write_bundle(path, views):
    from dataclasses import asdict
    from pathlib import Path
    output = Path(path)
    output.mkdir(parents=True, exist_ok=False)
    metadata = []
    for index, view in enumerate(views, 1):
        # View IDs are untrusted metadata, never file paths.
        filepath = f"view-{index:02}.png"
        (output / filepath).write_bytes(view.image_png)
        metadata.append({
            "file": filepath,
            "camera": asdict(view.camera),
            "scene_sha256": view.scene_sha256,
            "image_sha256": view.image_sha256,
            "labels_sha256": view.labels_sha256,
            "renderer": view.renderer,
            "width": view.width,
            "height": view.height,
            "object_pixels": [asdict(item) for item in view.object_pixels],
        })
    (output / "manifest.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _read_bundle(path):
    from pathlib import Path
    output = Path(path)
    raw = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not 1 <= len(raw) <= 16:
        raise ValueError("invalid render manifest length")
    entries = []
    for index, item in enumerate(raw, 1):
        filename = f"view-{index:02}.png"
        if item.get("file") != filename:
            raise ValueError("invalid render filename")
        image_path = output / filename
        if image_path.stat().st_size > 4_000_000:
            raise ValueError("render image exceeds size budget")
        data = item["camera"]
        camera = Camera(data["view_id"], tuple(data["eye"]), tuple(data["target"]),
                        data["span"], tuple(data["up"]), data.get("focal_px"))
        metrics = tuple(ObjectPixels(m["object_id"], m["projected_pixels"], m["visible_pixels"],
                                    tuple(m["bounds_px"]) if m["bounds_px"] is not None else None,
                                    tuple(m["depth_m"]) if m["depth_m"] is not None else None)
                        for m in item["object_pixels"])
        entry = RenderedView(camera, item["scene_sha256"], image_path.read_bytes(), metrics,
                             item["width"], item["height"], item["labels_sha256"], item["renderer"])
        if item["image_sha256"] != entry.image_sha256:
            raise ValueError(f"{filename} does not match the recorded image hash")
        entries.append(entry)
    return tuple(entries)


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene_json", help="boldungo.mesh-review.v1 scene and camera JSON")
    parser.add_argument("bundle_dir", help="new output directory, or existing bundle with --verify")
    parser.add_argument("--verify", action="store_true", help="inspect existing renders without overwriting them")
    args = parser.parse_args(argv)
    try:
        objects, cameras, width, height = _read_input(args.scene_json)
        if not args.verify:
            _write_bundle(args.bundle_dir, render_views(objects, cameras, width=width, height=height))
        report = inspect_views(objects, cameras, _read_bundle(args.bundle_dir), width=width, height=height)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"render_consistent": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["render_consistent"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
