"""Render fixed viewpoints and export editable models."""
import sys
import json
from pathlib import Path
import bpy
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'whole-house'))
from render_models import render

root,cycle,*stages=sys.argv[sys.argv.index('--')+1:]
root=Path(root)
defaults=[[1,4,.4],[-3,2,1.10],[-3,-4,.56],[.15,-4,.16],[3.3,-4,.60],[.0001,-.0001,5.]]
viewpath=root/'views.json'
views=json.loads(viewpath.read_text()) if viewpath.exists() else defaults
for n in map(int,stages):
    p=root/f'cycle-{cycle}'/f'phase-{n}.json'
    render(p,views if n==6 else [views[3],views[4]])
    if n==6:
        bpy.ops.export_scene.gltf(filepath=str(p.with_name('house.glb')),export_format='GLB',export_cameras=False,export_extras=True)
