"""Run with blender -b model.blend --python verify_blend.py."""
import bpy,bmesh,json,math
from collections import Counter
objects=[o for o in bpy.context.scene.objects if o.type=='MESH']
p=Counter()
for o in objects:
 assert all(math.isfinite(a) for v in o.data.vertices for a in v.co), o.name
 bm=bmesh.new();bm.from_mesh(o.data)
 assert all(e.is_manifold for e in bm.edges),o.name
 assert bm.calc_volume()>1e-8,o.name
 bm.free()
 p[o['provenance']]+=1
print(json.dumps({'objects':len(objects),'provenance':p},ensure_ascii=False))
