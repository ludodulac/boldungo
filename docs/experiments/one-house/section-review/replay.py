"""Repaint exact editable JSON scenes, render matched views, export Blender + GLB."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import bpy
from mathutils import Vector

script=Path(__file__).resolve()
sys.path.insert(0,str(script.parents[2]/'whole-house'))
from render_models import render

# Manually composed camera witnesses, not calibrated metrics. Focal length is
# given in output pixels. Same cameras for frozen and assisted revisions.
VIEWS={
    'G08':((-17.,23.,3.55),(-7.0,2.1,1.10),615,528,422),
    'G01':((-.32,-13.6,1.18),(-.58,-3.40,1.64),545,528,422),
    'G12':((10.15,-7.62,1.08),(3.2,-4.25,1.74),552,528,660),
    'G10':((19.,-.20,1.51),(10.,-1.90,1.46),615,528,660),
}

def view(scene,o,name,fn):
    center,aim,fp,w,h=VIEWS[name]
    o.location=center;o.rotation_euler=(Vector(aim)-o.location).to_track_quat('-Z','Y').to_euler()
    o.data.type='PERSP';o.data.sensor_fit='HORIZONTAL';o.data.lens=fp*o.data.sensor_width/w
    scene.render.resolution_x=w*2;scene.render.resolution_y=h*2
    scene.render.filepath=str(fn)
    bpy.ops.render.render(write_still=True)

def main(root):
    viewfile=root/'framing.json'
    if viewfile.exists(): VIEWS['G08']=json.loads(viewfile.read_text())['view']
    for name in ('frozen','assisted'):
        base=root/name
        for n in (range(1,7) if name=='assisted' else [6]):
            p=base/f'phase-{n}.json'
            render(p,[[.68,-2.,.40],[.001,-.002,4.0]] if n==6 else [])
        s=bpy.context.scene
        o=s.camera
        s.display.shading.show_shadows=False
        s.display.shading.show_cavity=True
        s.world.color=(.64,.69,.73)
        for id in VIEWS:
            view(s,o,id,base/f'{id}.png')
        if name=='assisted':
            bpy.ops.export_scene.gltf(filepath=str(base/'Bliesgau.glb'),export_format='GLB',export_cameras=False,export_extras=True)

if __name__=='__main__':main(Path(sys.argv[sys.argv.index('--')+1]))
