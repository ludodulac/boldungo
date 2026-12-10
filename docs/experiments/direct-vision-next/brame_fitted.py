"""Render exact geometry and poses used in the camera diagnostics."""
import json,sys
from pathlib import Path
import bpy
from mathutils import Matrix

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'whole-house'))
from render_models import render

root=Path(sys.argv[sys.argv.index('--')+1])
data=json.loads((root/'brame-camera-results.json').read_text())
for name,views in data['candidates'].items():
    model=root/('proportion-'+name)/'phase-6.json'
    render(model,[])
    s=bpy.context.scene
    o=s.camera
    o.data.type='PERSP'
    o.data.sensor_fit='HORIZONTAL'
    for view,result in views.items():
        p=result.get('camera')
        if not p: continue
        w,h=p['image_size']
        o.matrix_world=(Matrix(p['rotation_rows']).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        o.location=p['center']
        o.data.lens=p['focal_px']*o.data.sensor_width/w
        s.render.resolution_x=w;s.render.resolution_y=h
        s.render.filepath=str(model.with_name('fitted-'+view+'.png'))
        bpy.ops.render.render(write_still=True)
