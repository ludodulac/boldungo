"""Render already frozen phases from independently fitted test cameras."""
import json,sys
from pathlib import Path
import bpy
from mathutils import Matrix

root=Path(sys.argv[sys.argv.index('--')+1])
res=json.loads((root/'camera.json').read_text())
for variant,k in [('initial','first-mass-wide-deck'),('revised','revised-compact-deck')]:
    bpy.ops.wm.open_mainfile(filepath=str(root/variant/'phase-6.blend'))
    sc=bpy.context.scene
    o=sc.camera
    for v,row in res['candidates'][k].items():
        if 'camera' not in row:
            continue
        p=row['camera']
        r=Matrix(p['rotation_rows']).transposed()@Matrix.Diagonal((1,-1,-1))
        o.matrix_world=r.to_4x4()
        o.location=p['center'];o.data.type='PERSP';o.data.sensor_fit='HORIZONTAL'
        o.data.shift_x=o.data.shift_y=0
        sc.render.resolution_x,sc.render.resolution_y=p['image_size']
        o.data.lens=p['focal_px']*o.data.sensor_width/sc.render.resolution_x
        sc.render.filepath=str(root/variant/f'{v}-pose.png')
        bpy.ops.render.render(write_still=True)
