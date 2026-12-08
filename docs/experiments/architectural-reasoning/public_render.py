"""Export editable public examples, in three explanatory (not calibrated) views."""
import importlib.util
import json
from pathlib import Path
import sys
import bpy

P=Path(__file__).resolve().parents[1]/"whole-house"/"render_models.py"
S=importlib.util.spec_from_file_location("public_blender_render",P)
M=importlib.util.module_from_spec(S);S.loader.exec_module(M)
for name in sys.argv[sys.argv.index("--")+1:]:
    p=Path(name)
    if p.is_dir():
        candidates=sorted(p.glob("*/model.json"))
    else:
        candidates=[p]
    for candidate in candidates:
        wall="venturi/" in str(candidate)
        views=([(-.11,-1.,.04),(-1.1,1.1,.20),(.46,-.72,1.1)] if wall else
               [(-.39,-1.4,.11),(-.6,1.4,.18),(-.48,.77,1.4)])
        if "phase-" in str(candidate) and "phase-6" not in str(candidate):
            views=views[:1]
        M.render(candidate,views)
        layout=json.loads(candidate.read_text()).get("hierarchy",{})
        scene=bpy.context.scene
        occupied=set()
        for work in layout.get("works",()):
            if work["id"].startswith("auto-"):
                continue
            group=bpy.data.collections.new(work["id"])
            scene.collection.children.link(group)
            for part in work["components"]:
                mesh_ids=[key for key in part["mesh_ids"] if key not in occupied]
                if not mesh_ids or not any(bpy.data.objects.get(key) for key in mesh_ids):
                    continue
                subdivision=bpy.data.collections.new(part["id"])
                group.children.link(subdivision)
                for key in mesh_ids:
                    obj=bpy.data.objects.get(key)
                    if obj is None:
                        continue
                    occupied.add(key)
                    for c in list(obj.users_collection):
                        c.objects.unlink(obj)
                    subdivision.objects.link(obj)
                    obj["assembly"]=work["id"]
                    obj["component"]=part["id"]
            group["evidence_status"]=work["status"]
            group["form"]=work["form"]
        if layout:
            bpy.ops.wm.save_as_mainfile(filepath=str(candidate.with_suffix(".blend")))
        bpy.ops.export_scene.gltf(filepath=str(candidate.with_suffix(".glb")),export_format="GLB",export_extras=True)
