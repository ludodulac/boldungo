import bpy,sys,json
from mathutils import Vector
source, dest=sys.argv[sys.argv.index('--')+1:]
def load(path):
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=path)
    bpy.context.view_layer.update()
def digest(o):
    return sorted(tuple(round(v,4) for v in o.matrix_world@x.co) for x in o.data.vertices)
load(source)
old={o.name:set(digest(o)) for o in bpy.context.scene.objects if o.type=='MESH' and not o.name.startswith('Pignon rue')}
load(dest)
new={o.name:set(digest(o)) for o in bpy.context.scene.objects if o.type=='MESH'}
assert old.keys() <= new.keys()
diff=[n for n in old if old[n]!=new[n]]
assert not diff,diff
s=bpy.context.scene;deps=bpy.context.evaluated_depsgraph_get()
found={}
for o in sorted(s.objects,key=lambda o:o.name):
    if o.type!='MESH' or not o.name.startswith('Pignon rue vitrage'):
        continue
    w=[o.matrix_world@Vector(p) for p in o.bound_box]
    y0,y1=min(x.y for x in w),max(x.y for x in w)
    z0,z1=min(x.z for x in w),max(x.z for x in w)
    y,z=y0+.25*(y1-y0),z0+.62*(z1-z0)
    ok,_,_,_,hit,_=s.ray_cast(deps,Vector((9,y,z)),Vector((-1,0,0)),distance=2)
    assert ok and hit.name==o.name,(o.name,hit.name if hit else '')
    found[o.name]=[round(y,3),round(z,3)]
print('VERIFIED '+json.dumps({'unchanged_non_pignon_meshes':len(old),'rays_reach_recessed_glass':len(found)}))
