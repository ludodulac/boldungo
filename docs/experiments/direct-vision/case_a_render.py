"""Orthographic viewpoints are deliberately approximate; independent cameras are scored elsewhere."""
import sys
import importlib.util
from pathlib import Path
src=Path(__file__).parent.parent/'whole-house'/'render_models.py'
spec=importlib.util.spec_from_file_location('renderer',src)
module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
root=module.ROOT
dirs=sorted(root.glob('cycle-*/phase-*'))
for path in dirs:
    if path.parts[-2] in ('cycle-1','cycle-2') and path.name!='phase-06': continue
    views=[[.99,-1.1,.035],[.015,-1,.020],[-.015,1,.022],[-1,-.015,.035],[1.6,1,.08]]
    if path.name!='phase-06': views=views[1:4]
    else: views+=[[.001,-.002,1]]
    module.render(path/'model.json',views)
    if path.name=='phase-06':
        import bpy
        bpy.ops.export_scene.gltf(filepath=str(path/'model.glb'),export_format='GLB',export_cameras=False)
