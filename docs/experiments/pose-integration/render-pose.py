"""Render one GLB without changing any mesh, under saved OpenCV poses.
blender -b -t 4 --python render-pose.py -- scene.glb poses.json out
"""
import bpy
import json
import sys
from pathlib import Path
from mathutils import Matrix

src,poses,dest=sys.argv[sys.argv.index('--')+1:]
out=Path(dest);out.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=str(Path(src).resolve()))
sc=bpy.context.scene
sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading
sh.color_type='MATERIAL';sh.light='STUDIO';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';sc.world.color=(.20,.24,.31)
sc.render.image_settings.file_format='PNG'
camd=bpy.data.cameras.new('Caméra ajustée');cam=bpy.data.objects.new('Caméra ajustée',camd)
sc.collection.objects.link(cam);sc.camera=cam;camd.sensor_fit='HORIZONTAL'
for name,p in json.loads(Path(poses).read_text()).items():
    w,h=p['image_size'];mx,my=p['principal']
    cam.matrix_world=(Matrix(p['rotation_rows']).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
    cam.location=p['center']
    camd.lens=p['focal_px']*camd.sensor_width/w
    camd.shift_x=(w/2-mx)/w;camd.shift_y=(my-h/2)/w
    sc.render.resolution_x=w;sc.render.resolution_y=h;sc.render.resolution_percentage=100
    sc.render.filepath=str(out/(name+'.png'));bpy.ops.render.render(write_still=True)
