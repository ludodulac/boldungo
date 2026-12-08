"""Blender backgrounds for schematic JSON models. Usage: blender -b --python ... -- DIR."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

ROOT = Path(sys.argv[sys.argv.index("--")+1])
PALETTE = {
    "floor": (.37,.42,.45,1), "roof": (.22,.32,.40,1), "gable":(.76,.67,.53,1),
    "wall":(.81,.72,.57,1), "clerestory":(.64,.53,.42,1), "window":(.17,.43,.57,1),
    "door":(.39,.21,.11,1), "dormer":(.68,.48,.33,1), "chimney":(.57,.24,.14,1),
    "pent-roof":(.29,.36,.41,1), "beam":(.42,.34,.21,1), "platform":(.57,.42,.23,1),
    "void":(.16,.18,.22,1), "support":(.48,.47,.40,1), "unknown":(.55,.65,.76,1),
}


def render(p, views):
    spec=json.loads(p.read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    mats={}
    ss=s.display.shading
    ss.light="STUDIO"; ss.color_type="MATERIAL"; ss.show_shadows=False
    ss.show_cavity=True; ss.cavity_type="BOTH"
    ss.background_type="WORLD"
    s.world=bpy.data.worlds.new("Fond"); s.world.color=(0.76,.81,.87)
    for m in spec["meshes"]:
        coords=m["vertices"]
        mesh=bpy.data.meshes.new(m["id"])
        mesh.from_pydata(coords,[],m["faces"]); mesh.update()
        obj=bpy.data.objects.new(m["id"],mesh)
        s.collection.objects.link(obj)
        role, status=m["role"],m["status"]
        obj["role"]=role; obj["provenance"]=status
        key=(role,status,tuple(m.get("color",())))
        if key not in mats:
            mat=bpy.data.materials.new("-".join((role,status)))
            color = PALETTE.get(role,PALETTE["wall"])
            color = (*m["color"],1) if "color" in m else color
            if status in ("unknown","assumed") and role not in ("window","door"):
                color = tuple(.63*a+.37*b for a,b in zip(color,PALETTE["unknown"]))
            mat.diffuse_color=color
            mats[key]=mat
        mesh.materials.append(mats[key])
    camera=bpy.data.cameras.new("Orthographique")
    obj=bpy.data.objects.new("Vue",camera);s.collection.objects.link(obj);s.camera=obj
    camera.type="ORTHO"
    width=spec["spec"]["width"]; depth=spec["spec"]["depth"]
    w=max(width,depth)
    centre=Vector((0,0,(spec["spec"]["height"]+spec["spec"]["roof"].get("rise",0))*.43))
    coords=[Vector(v) for m in spec["meshes"] for v in m["vertices"]]
    s.render.engine="BLENDER_WORKBENCH"
    s.render.resolution_x=850;s.render.resolution_y=635;s.render.resolution_percentage=100
    s.render.image_settings.file_format="PNG"
    s.world.color=(.20,.26,.30)
    s.view_settings.view_transform="Standard"
    for idx,vector in enumerate(views):
        obj.location=centre+Vector(vector).normalized()*w*3.0
        obj.rotation_euler=(centre-obj.location).to_track_quat("-Z","Y").to_euler()
        inv=obj.rotation_euler.to_matrix().transposed()
        local=[inv@(v-centre) for v in coords]
        mid=[(max(v[i] for v in local)+min(v[i] for v in local))/2 for i in (0,1)]
        obj.location+=obj.rotation_euler.to_matrix()@Vector((*mid,0))
        extent=[max(v[i] for v in local)-min(v[i] for v in local) for i in (0,1)]
        camera.ortho_scale=max(extent[0],extent[1]*850/635)*1.17
        s.render.filepath=str(p.with_name(f"{p.stem}-{idx+1}.png"))
        bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(p.with_suffix(".blend")))


if __name__=="__main__":
    for directory in sorted(ROOT.iterdir()):
        if not directory.is_dir(): continue
        camera_file=directory/"cameras.json"
        views=json.loads(camera_file.read_text()) if camera_file.exists() else [[1,-2,1],[-1,2,1]]
        views=views+[[.0001,-.0001,2]]
        for p in sorted(directory.glob("*.json")):
            if "meshes" not in json.loads(p.read_text()):
                continue
            render(p,views)
