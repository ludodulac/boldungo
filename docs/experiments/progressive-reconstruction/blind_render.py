"""Render each automatic checkpoint as editable BLEND + repeatable raster."""
import importlib.util
import json
from pathlib import Path
import sys

import bpy

P=Path(__file__).resolve().parent.parent/'whole-house'/'render_models.py'
S=importlib.util.spec_from_file_location('whole_house_render',P)
M=importlib.util.module_from_spec(S);S.loader.exec_module(M)
ROOT=Path(sys.argv[sys.argv.index('--')+1])

for i in range(1,7):
 p=ROOT/f'phase-{i}'/'model.json'
 if not p.exists():
  continue
 # Adjacent views are explanatory orthographic views, never matched cameras.
 M.render(p,[(-.3,-1,.18),(.65,-1,.28)] if i==6 else [(-.3,-1,.18)])
 if i==6:
  bpy.ops.export_scene.gltf(filepath=str(p.with_suffix('.glb')),export_format='GLB',export_extras=True)

for p in sorted((ROOT/"alternatives").glob("*/model.json")):
 M.render(p,[(-.3,-1,.18),(.65,-1,.28),(.0001,-.0001,2.)])
