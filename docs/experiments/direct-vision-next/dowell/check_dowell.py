"""Reopen actual Blender deliveries, check modeled void and tread contacts."""
import bpy, json,sys
from pathlib import Path
from mathutils import Vector

def capture(p):
    bpy.ops.wm.open_mainfile(filepath=str(p))
    scene=bpy.context.scene
    objs=[o for o in scene.objects if o.type=='MESH']
    assert len({o.name for o in objs})==len(objs)
    assert not any(i.packed_file for i in bpy.data.images)
    graph=bpy.context.evaluated_depsgraph_get()
    def ray(src,dst):
        diff=Vector(dst)-Vector(src)
        hit,loc,normal,index,o,_=scene.ray_cast(graph,Vector(src),diff.normalized(),distance=diff.length)
        return (o.name,list(loc)) if hit else (None,None)
    a=None
    for o in objs:
        if o.name=='socle-principal':a=max(abs(v.co.y) for v in o.data.vertices)
    assert a
    dep=1.36 if p.parent.name=='revised' else 1.75
    xlo=2.94 if p.parent.name=='revised' else 2.67
    hits={}
    for sgn in (-1,1):
        for z in (1.66,4.52):
            hits[f'arched_window_{sgn}_{z}']=ray((sgn*xlo+.09,-a-2.2,z),(sgn*xlo+.09,-a+.30,z))[0]
    for x in (-.43,0,.43):
        for z in (1.01,1.66,2.52):
            hits[f'entry_{x}_{z}']=ray((x,-a-dep-.35,z),(x,-a+.35,z))[0]
    support=[]
    for o in objs:
        if o.name.startswith('giron-sur-cote'):
            verts=[v.co for v in o.data.vertices]
            x=sum(v.x for v in verts)/len(verts)
            y=sum(v.y for v in verts)/len(verts)
            z=max(v.z for v in verts)
            name,pt=ray((x,y,z+.08),(x,y,z-.06))
            support.append(dict(step=o.name,verified_hit=name==o.name,top=pt[-1] if pt else None,center_y=y))
    return dict(meshes=len(objs),triptych_void_cues=hits,step_top_checks=support,
                packed_images=0,modeled_only=True)

root=Path(sys.argv[sys.argv.index('--')+1]); rs={}
for r in ('initial','revised'):
    rs[r]=capture(root/r/'phase-6.blend')
assert all(v.startswith('fenetre-') for k,v in rs['revised']['triptych_void_cues'].items() if k.startswith('arched_window_')),rs
assert all(v.startswith('porte-principale') for k,v in rs['revised']['triptych_void_cues'].items() if k.startswith('entry_')),rs
assert len(rs['revised']['step_top_checks'])==3 and all(s['verified_hit'] for s in rs['revised']['step_top_checks'])
s=rs['revised']['step_top_checks']
assert all(b['top']>a['top'] and b['center_y']<a['center_y'] for a,b in zip(s,s[1:]))
(root/'checks.json').write_text(json.dumps(rs,indent=2))
print(json.dumps(rs))
