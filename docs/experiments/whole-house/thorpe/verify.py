"""Reopen the four editable BLENDs, verify that local geometry replay preserves unrelated pieces."""
import bpy
import hashlib,json
from mathutils import Vector
from pathlib import Path
out={}
names=["recessed-porch-open-carport","continuous-box-shallow-canopy","recessed-porch-filled-wing","hybrid-semantic-facade-check"]
for i,name in enumerate(names):
 f=Path("editables-v2")/name/"editable.blend"
 bpy.ops.wm.open_mainfile(filepath=str(f.resolve()))
 scene=bpy.context.scene
 sig={}
 for o in scene.objects:
  if o.type=="MESH":
   data=([[round(c,7) for c in (o.matrix_world @ v.co)] for v in o.data.vertices],[list(p.vertices) for p in o.data.polygons])
   sig[o.name]=hashlib.sha256(json.dumps(data).encode()).hexdigest()
 rays={}
 dg=bpy.context.evaluated_depsgraph_get()
 for label,starts,ends in [("porch",[(x,-6.8,z) for x in (1,2.1,3.8) for z in (.6,1.05,1.68)],[(x,-3.15,z) for x in (1,2.1,3.8) for z in (.6,1.05,1.68)]),
                 ("carport",[(5.5,y,z) for y in (7.72,8.35,10.05) for z in (.6,1.1,1.85)],[(-1.5,y,z) for y in (7.72,8.35,10.05) for z in (.6,1.1,1.85)])]:
  values=[]
  for start,end in zip(starts,ends,strict=True):
   a,b=Vector(start),Vector(end);dv=b-a
   hit,*rest=scene.ray_cast(dg,a,dv.normalized(),distance=dv.length)
   values.append({"clear":not hit,"hit":rest[3].name if hit else None})
  rays[label]={"clear":sum(v["clear"] for v in values),"total":len(values),"values":values}
 out[name]=dict(mesh_count=len(sig),rays=rays)
 if i==0:baseline=sig
 if i==3:
  out[name]["identical_objects"]=sorted(n for n,v in sig.items() if baseline.get(n)==v)
  out[name]["changed_objects"]=sorted(n for n in set(sig)|set(baseline) if baseline.get(n)!=sig.get(n))
  assert len(sig)==len(baseline)
  assert len(out[name]["changed_objects"])==9
assert out[names[0]]["rays"]["porch"]["clear"]==9 and out[names[0]]["rays"]["carport"]["clear"]==9
assert out[names[1]]["rays"]["porch"]["clear"]<=3
assert out[names[2]]["rays"]["carport"]["clear"]==0
assert out[names[3]]["rays"]==out[names[0]]["rays"]
Path("verified-meshes.json").write_text(json.dumps(out,indent=2))
