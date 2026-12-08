"""Read-only mesh ID/depth inspection of a saved or in-memory Blender scene.

blender -b model.blend --python-exit-code 1 \
    --python inspect_blender.py -- witness.json review.json
"""
import importlib.util
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

# Blender bundles its Python; loading only this dependency-free module keeps
# the host packaging (pydantic, other vision adapters) out of Blender.
_core = Path(__file__).resolve().parents[4] / "backend/brickhouse/vision/functional_inspection.py"
_core_spec = importlib.util.spec_from_file_location("_boldungo_inspection_core", _core)
if _core_spec is None or _core_spec.loader is None:
    raise ImportError(f"Could not locate inspection engine at {_core}")
_core_module = importlib.util.module_from_spec(_core_spec)
_core_spec.loader.exec_module(_core_module)
inspect_scene = _core_module.inspect_scene


def trace_scene(objects=None):
    """Return a finite ray tracer for actual transformed evaluated meshes."""
    graph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = bpy.context.scene.objects
    meshes = []
    for obj in objects:
        if obj.type != "MESH" or obj.hide_render:
            continue
        ev = obj.evaluated_get(graph)
        if not ev.data.polygons:
            continue
        M = ev.matrix_world.copy()
        inv = M.inverted()
        bvh = BVHTree.FromObject(obj, graph)
        name = str(obj.get("inspection_id", obj.name))
        meshes.append((name, str(obj.get("functional_role", obj.get("role", "unclassified"))), M, inv, bvh))

    def trace(start, end):
        a,b = Vector(start),Vector(end)
        for name, role, M, inv, bvh in meshes:
            local_a, local_b = inv@a, inv@b
            vec = local_b - local_a
            if vec.length <= 1e-10:
                continue
            co, normal, _, _ = bvh.ray_cast(local_a, vec.normalized(), vec.length)
            if co is not None:
                distance = (M@co-a).length
                if distance <= (b-a).length + 1e-7:
                    c=vec.normalized().dot(normal)
                    crossing="exit" if c>1e-6 else "enter" if c<-1e-6 else "tangent"
                    yield {"object": name, "role": role, "distance": min(distance, (b-a).length),
                           "crossing": crossing}
    return trace


def materialize_rays(spec):
    """Expand normalized photo pixels into finite world ray intervals.

    Cameras use CV world-to-camera rotations and center from cameras.py.
    Approximate pose may yield only a conditional comparison. The near
    and far distances are explicit; the ray is never an infinite claim.
    """
    checks=[]
    for check in spec.get("checks", []):
        rays = []
        for sample in check.get("rays", []):
            if "camera" not in sample:
                rays.append(sample)
                continue
            c=spec["cameras"][sample["camera"]]
            w,h=c["image_size"]
            u,v=sample["uv"]
            if not (0 <= u <= 1 and 0 <= v <= 1):
                raise ValueError("outside photo")
            cx,cy=c["principal"]
            f=c["focal_px"]
            r=Matrix(c["rotation_rows"]).transposed()
            origin=Vector(c["center"])
            direction=(r @ Vector(((w*u-cx)/f,(h*v-cy)/f,1))).normalized()
            near,far=sample["range"]
            if not 0 <= near < far:
                raise ValueError("invalid view range")
            rays.append({**sample,"start": list(origin+near*direction),"end": list(origin+far*direction)})
        checks.append({**check,"rays":rays})
    return {"checks":checks}


def check_meshes(spec, objects=None):
    return inspect_scene(materialize_rays(spec), trace_scene(objects))


if __name__ == "__main__":
    src,dest = map(Path,sys.argv[sys.argv.index("--")+1:])
    report=check_meshes(json.loads(src.read_text()))
    dest.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
