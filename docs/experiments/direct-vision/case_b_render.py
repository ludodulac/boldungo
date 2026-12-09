"""Reproduce the Jackson views/GLB with Blender. See case_b_jackson.py first."""
from pathlib import Path
import sys
import bpy

root=Path(sys.argv[sys.argv.index("--")+1])
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"whole-house"))
from render_models import render

views=[[-1.10,-3.55,.29],[3.55,-.39,.24],[-3.55,-.77,.16],[.26,3.55,.31]]
for trial in ("before","after"):
    for n in ((6,) if trial=="before" else (6,1,2,3,4,5)):
        phase=root/trial/f"phase-{n}.json"
        render(phase,views if n==6 else [views[0],views[2]])
        if n==6:
            bpy.ops.export_scene.gltf(filepath=str(phase.with_name("house.glb")), export_format="GLB", export_cameras=False)
