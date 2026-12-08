"""Blender-side conditional affine variants, comparisons, and façade details.

Inputs are scene-relative hypotheses and fixed, provisional camera manifests,
never dimensions from the owner. An invertible affine map preserves contacts
and spaces as sets but not Euclidean lengths. An optional set of observed
façade surface cues remains explicitly separate from the structural envelope.
No photos are read by this tool.
"""
from pathlib import Path
import argparse
import json
import math
import sys

import bpy
from mathutils import Matrix, Vector


def build(base, spec, cameras, out):
    out.mkdir(exist_ok=True, parents=True)
    bpy.ops.wm.open_mainfile(filepath=str(base))
    scene = bpy.context.scene
    factors = spec.get("scale", [1., 1., 1.])
    if len(factors) != 3 or any(not math.isfinite(f) or not .72 <= f <= 1.28 for f in factors):
        raise ValueError("invalid bounded affine scale")
    adjust = Matrix.Diagonal(Vector((*factors,1.)))
    names = [obj.name for obj in scene.objects if obj.type == "MESH"]
    # New primitive surfaces are details, not architecture changed by inferred
    # options; do not make a hole from a patch of black pixels.
    details = []
    features = spec.get("surface_cues", [])
    if features:
        group = bpy.data.collections.new("Indices visibles | enduit et menuiserie")
        scene.collection.children.link(group)
        material = {}
        for cue in features:
            if cue["kind"] not in ("finish_patch","trim","recess_hint"):
                raise ValueError("an unsupported feature cannot create geometry")
            pts=cue["vertices"]
            if len(pts) not in (3,4) or any(len(v)!=3 or any(not math.isfinite(c) for c in v) for v in pts):
                raise ValueError("invalid thin surface")
            rgb=tuple(cue["color"])
            if len(rgb)!=3 or any(not 0<=c<=1 for c in rgb):
                raise ValueError("invalid material color")
            if rgb not in material:
                mat=bpy.data.materials.new(name="Hypothèse d’aspect")
                mat.diffuse_color=(*rgb,1)
                material[rgb]=mat
            mesh=bpy.data.meshes.new(cue["name"])
            mesh.from_pydata(pts,[],[tuple(range(len(pts)))])
            mesh.materials.append(material[rgb])
            obj=bpy.data.objects.new(cue["name"],mesh);group.objects.link(obj)
            obj["functional_role"]=cue["kind"]
            obj["source_view"]=cue["view"]
            obj["provenance"]="lecture directe; profondeur inconnue; surface indicative"
            details.append(obj.name)
    bpy.context.view_layer.update()
    residual = 0.
    # Matrix assignment discards shear on rotated sections in Blender. Apply
    # the affine map to each mesh in its own local frame instead.
    for k in [*names,*details]:
        obj=scene.objects[k]
        mat=obj.matrix_world.copy()
        local_map=mat.inverted() @ adjust @ mat
        expected=[adjust @ mat @ v.co for v in obj.data.vertices]
        if obj.data.users > 1:
            obj.data=obj.data.copy()
        obj.data.transform(local_map)
        residual=max(residual,max(((mat@v.co-goal).length for v,goal in
                                   zip(obj.data.vertices,expected)),default=0.))
    bpy.context.view_layer.update()
    if residual>2e-5:
        raise ValueError(f"affine transform lost mesh contacts: {residual}")
    scene["provenance"]="Hypothèse de proportion relative, données non métriques"
    scene["photo_pose"]="Samplings comparables, projective calibration not validated"
    scene["revision"]=spec["name"]
    cam=scene.camera
    for name,p in cameras.items():
        if name not in spec.get("renders",[]):
            continue
        w,h=p["image_size"];mx,my=p["principal"]
        cam.matrix_world=(Matrix(p["rotation_rows"]).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        cam.location=p["center"];cam.data.type="PERSP";cam.data.lens=p["focal_px"]*cam.data.sensor_width/w
        cam.data.shift_x=(w/2-mx)/w;cam.data.shift_y=(my-h/2)/w
        cam.data.clip_end=1000
        scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100
        scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/(name+".png"))
        bpy.ops.render.render(write_still=True)
    cam.location=(14,-16,10)
    cam.rotation_euler=(Vector((3,1,2.1))-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type="ORTHO";cam.data.ortho_scale=19.5;cam.data.shift_x=cam.data.shift_y=0
    scene.render.resolution_x=1250;scene.render.resolution_y=890
    scene.render.filepath=str(out/"entier.png")
    bpy.ops.render.render(write_still=True)
    scene.render.filepath="//BOLDUNGO-rendu.png"
    bpy.ops.export_scene.gltf(filepath=str(out/"BOLDUNGO.glb"),export_format="GLB",export_extras=True)
    bpy.ops.wm.obj_export(filepath=str(out/"BOLDUNGO.obj"),export_materials=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"BOLDUNGO.blend"))
    (out/"transformation.json").write_text(json.dumps({"relative_xyz_scale":factors,"mesh_names_preserved":len(names),
        "affine_mapping_max_residual":residual,"surface_cues":details,
        "scope":"shared positive transform preserves contacts; metric values and camera pose remain provisional"},ensure_ascii=False,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for x in ("base","spec","cameras","out"):
        p.add_argument(x,type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    build(a.base,json.loads(a.spec.read_text()),json.loads(a.cameras.read_text()),a.out)
