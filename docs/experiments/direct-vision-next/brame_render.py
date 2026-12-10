"""Render Brame study, optionally inspecting early stages before final export."""
import sys
from pathlib import Path
import bpy
p=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(p/'whole-house'))
from render_models import render

root=Path(sys.argv[sys.argv.index('--')+1])
trial=sys.argv[sys.argv.index('--')+2]
phases=[int(i) for i in sys.argv[sys.argv.index('--')+3:]]
views=[[-.36,-4,.09],[.10,-4,.11],[-4,.20,.14],[-.20,4,.37],[-3.4,-1.7,.27],[.01,-.01,5]]
for n in phases:
    m=root/trial/f'phase-{n}.json'
    render(m,views if n==6 else [views[1],views[2]])
    if n==6:
        bpy.ops.export_scene.gltf(filepath=str(m.with_name('house.glb')),export_format='GLB',export_cameras=False,export_extras=True)
