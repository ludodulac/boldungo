"""Audit the immutable reference itself via an eight-direction orbit.
blender -b -t 4 --python orbit.py -- frozen.glb destination
"""
import bpy
import math
import sys
from pathlib import Path
from mathutils import Vector

src, dest=sys.argv[sys.argv.index('--')+1:]
out=Path(dest); out.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=str(Path(src).resolve()))
sc=bpy.context.scene
# Keep the local façade in place. Its occlusions are meaningful.
sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading
sh.color_type='MATERIAL';sh.light='STUDIO';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';sc.world.color=(.20,.24,.31)
sc.render.image_settings.file_format='PNG'
camd=bpy.data.cameras.new('Audit rotation');cam=bpy.data.objects.new('Audit rotation',camd)
sc.collection.objects.link(cam);sc.camera=cam;camd.lens=29
center=Vector((.85,-.9,1.75))
sc.render.resolution_x=780;sc.render.resolution_y=550;sc.render.resolution_percentage=100
for i in range(8):
    a=math.radians(45*i+22.5)
    cam.location=center+Vector((9.5*math.cos(a),9.5*math.sin(a),3.24))
    cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
    sc.render.filepath=str(out/f'orbit-{i}.png');bpy.ops.render.render(write_still=True)
