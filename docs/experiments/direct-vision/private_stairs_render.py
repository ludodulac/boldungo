"""Render refitted candidate scenes locally; private measurements/images stay outside Git."""
import argparse
import json
from pathlib import Path
import sys
import bpy
from mathutils import Matrix, Vector


def replay(base, choice, report, stretch, out):
    bpy.ops.wm.open_mainfile(filepath=str(base))
    scene=bpy.context.scene
    rescale=Matrix.Diagonal((*stretch,1.))
    for ob in scene.objects:
        if ob.type=="MESH":
            ob.matrix_world=rescale @ ob.matrix_world
    cam=scene.camera
    out.mkdir(parents=True,exist_ok=True)
    for view, trial in report["candidates"][choice].items():
        if "camera" not in trial:
            continue
        p=trial["camera"]
        w,h=p["image_size"]
        cam.matrix_world=(Matrix(p["rotation_rows"]).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        cam.location=p["center"]
        cam.data.type="PERSP";cam.data.lens=p["focal_px"]*cam.data.sensor_width/w
        cam.data.shift_x=cam.data.shift_y=0
        scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100
        scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/(view+".png"))
        bpy.ops.render.render(write_still=True)
    for name,position,target,scale,res in [
        ("ensemble",(14,-16,10),(3,1,2.1),19.5,(900,650)),
        ("marches",(-4.3,-4.75,2.1),(-1.28,-1.23,.86),5.0,(860,660)),
    ]:
        cam.location=position
        cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.data.type="ORTHO";cam.data.ortho_scale=scale
        scene.render.resolution_x,scene.render.resolution_y=res
        scene.render.filepath=str(out/(name+".png"))
        bpy.ops.render.render(write_still=True)
    scene["evaluation"]="Geometry hypothesis; no owner's measurements were used to fit this scene."
    scene.render.filepath="//BOLDUNGO-rendu.png"
    bpy.ops.export_scene.gltf(filepath=str(out/"BOLDUNGO.glb"),export_format="GLB",export_extras=True)
    bpy.ops.wm.obj_export(filepath=str(out/"BOLDUNGO.obj"),export_materials=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"BOLDUNGO.blend"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path);p.add_argument("choice");p.add_argument("report",type=Path)
    p.add_argument("sx",type=float);p.add_argument("sy",type=float);p.add_argument("sz",type=float)
    p.add_argument("out",type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    replay(a.base,a.choice,json.loads(a.report.read_text()),[a.sx,a.sy,a.sz],a.out)
