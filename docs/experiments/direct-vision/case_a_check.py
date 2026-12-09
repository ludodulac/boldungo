import json
import sys
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
p=Path(sys.argv[sys.argv.index('--')+1])
m=json.loads(p.read_text())
objs={o['id']:o for o in m['meshes']}
def bvh(keys):
 v=[];f=[]
 for key in keys:
  o=objs[key]; n=len(v); v.extend(o['vertices']); f.extend([[n+i for i in q] for q in o['faces']])
 return BVHTree.FromPolygons(v,f)
whole=bvh(objs)
clear=[]
for x in [-.7,0,.7]:
 for z in [.81,1.30,1.80]:
  clear.append(whole.ray_cast(Vector((x,-9.6,z)),Vector((0,1,0)),2.04)[0] is None)
assert all(clear)
roof=bvh(['west-main-slope','east-main-slope'])
stack=objs['masonry-chimney']['vertices']
low=min(v[2] for v in stack); high=max(v[2] for v in stack)
contacts=[roof.ray_cast(Vector((x,y,high)),Vector((0,0,-1)),high-low)[0] is not None
          for x in [2.16,2.4,2.61] for y in [-3.02,-2.70,-2.37]]
assert all(contacts)
def count(prefix): return len([k for k in objs if k.startswith(prefix)])
assert count('dormer-light-')==5 and count('porch-step-')==3
print(f'Porch room, nominal: {sum(clear)}/9 horizontal rays reach main facade unobstructed. Roof stack penetration: {sum(contacts)}/9 vertical rays intersect roof inside planned stack. Three modeled stair objects; not a measurement of riser count. Geometry only; independent photos never used for ray placement.')
