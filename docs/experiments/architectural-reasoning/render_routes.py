"""Export each candidate using common orthographic directions, fitted framing."""
import importlib.util
import json
from pathlib import Path
import sys
import bpy

p=Path(__file__).resolve().parents[1]/"whole-house"/"render_models.py"
spec=importlib.util.spec_from_file_location("workbench",p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

for name in sys.argv[sys.argv.index("--")+1:]:
    path=Path(name)
    m.render(path,[(-.33,-1,.18),(.47,1,.26),(.00001,-.00001,2.)])
    data=json.loads(path.read_text())
    for work in data.get("assembly_hierarchy",{}).get("works",[]):
        if work["id"].startswith("auto-"):continue
        coll=bpy.data.collections.new(work["id"])
        bpy.context.scene.collection.children.link(coll)
        coll["status"]=work["status"]
        for comp in work["components"]:
            for key in comp["mesh_ids"]:
                obj=bpy.data.objects.get(key)
                if obj:
                    for current in list(obj.users_collection): current.objects.unlink(obj)
                    coll.objects.link(obj)
                    obj["assembly"]=work["id"]
                    obj["component"]=comp["id"]
    bpy.ops.wm.save_as_mainfile(filepath=str(path.with_suffix(".blend")))
    bpy.ops.export_scene.gltf(filepath=str(path.with_suffix(".glb")),export_format="GLB",export_extras=True)
