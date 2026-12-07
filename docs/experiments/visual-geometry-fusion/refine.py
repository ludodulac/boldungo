"""Detail-only photo cycle, with matched cameras and unchanged stair/deck roots.
blender -b -t 4 --python refine.py -- BASE.glb OUT CAMERA_JSON r0|r1|r2|r3
"""
import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

source, dest, cameras, cycle = sys.argv[sys.argv.index('--')+1:]
out = Path(dest)
out.mkdir(parents=True, exist_ok=True)
if cycle not in ('r0','r1','r2','r3'):
    raise ValueError('r0, r1, r2 or r3 expected')
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=str(Path(source).resolve()))
sc=bpy.context.scene
before={o.name:o.matrix_world.copy() for o in sc.objects if o.type=='MESH'}

def mat(n,c):
    m=bpy.data.materials.new(n)
    m.diffuse_color=(*c,1)
    return m

def mesh(n,v,f,m):
    me=bpy.data.meshes.new(n)
    me.from_pydata(v,[],f)
    me.update()
    o=bpy.data.objects.new(n,me)
    sc.collection.objects.link(o)
    o.data.materials.append(m)
    return o

def box(n,x0,x1,y0,y1,z0,z1,m):
    v=[(x,y,z) for z in (z0,z1) for x,y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
    return mesh(n,v,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m)

def box_bounds(o):
    p=[o.matrix_world@Vector(t) for t in o.bound_box]
    return [[f(t[i] for t in p) for i in range(3)] for f in (min,max)]

if cycle != 'r0':
    stone=mat('Pierre claire des baies',(.66,.60,.50))
    white=mat('Menuiserie de la porte vitrée',(.82,.83,.80))
    dark=mat('Vitrage bas assombri',(.10,.15,.17))
    end=max(box_bounds(o)[1][0] for o in sc.objects if o.type=='MESH' and o.name=='Pignon rue')
    panes=sorted([o for o in sc.objects if o.type=='MESH' and o.name.startswith('Pignon rue vitrage')],
                 key=lambda o:box_bounds(o)[0][2])
    if len(panes)!=6:
        raise ValueError('Expected six known pignon aperture objects')
    door, small, *windows = panes
    (_, y0, z0), (_, y1, z1)=box_bounds(door)
    for o in [door,small]:
        o.data.materials.clear()
        o.data.materials.append(dark)
    # P1: a distinct two-panel door with a low horizontal split.
    transom=z0+.41*(z1-z0)
    box('P1 porte — traverse horizontale basse',end-.05,end+.006,y0,y1,transom-.035,transom+.035,white)
    mid=(y0+y1)/2
    box('P1 porte — montant central blanc',end-.049,end+.006,mid-.033,mid+.033,z0,z1,white)
    for k,o in enumerate([small]+windows,1):
        (_,a,c),(_,b,_)=box_bounds(o)
        # Separate slightly projected sills, not a rescaling of the openings.
        box(f'P1 baie {k} — appui pierre',end-.016,end+.060,a-.20,b+.20,c-.145,c-.047,stone)

if cycle in ('r2','r3'):
    # P1/P2 confirm a different finish near the sidewalk. Restrict its edit
    # to the lower street elevation, never fill or move the glass grid.
    plinth=mat('Rue — enduit de soubassement différencié',(.58,.58,.54))
    for o in sc.objects:
        if o.type!='MESH' or not (o.name=='Rue montante' or o.name.removeprefix('Rue montante.').isdigit()):
            continue
        lo,hi=box_bounds(o)
        if hi[2]>1.13:
            continue
        o.data.materials.clear()
        o.data.materials.append(plinth)
    # P3's shadow is real but varies with weather: shade the underside only,
    # leaving the deck outline and the support contacts untouched.
    deck=bpy.data.objects['Platelage bois, plaque']
    if deck.data.users>1:
        deck.data=deck.data.copy()
    under=mat('Sous-face du platelage, bois ombré',(.27,.20,.14))
    deck.data.materials.append(under)
    normal_matrix=deck.matrix_world.to_3x3().inverted().transposed()
    for poly in deck.data.polygons:
        if (normal_matrix@poly.normal).normalized().z<-.85:
            poly.material_index=len(deck.data.materials)-1

changed_geometry=[]
if cycle == 'r3':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from facade_geometry import remap
    d=json.loads(Path(__file__).with_name('facade-revision.json').read_text())
    source_knots=d['original_knots']
    target_knots=[x*d['span'] for x in d['photo_normalized_knots']]
    for o in sc.objects:
        if o.type!='MESH' or not o.name.startswith(('Pignon rue','P1 ')):
            continue
        if o.data.users>1:
            o.data=o.data.copy()
        local=o.matrix_world.inverted()
        for v in o.data.vertices:
            w=o.matrix_world@v.co
            w.y=remap(w.y,source_knots,target_knots)
            v.co=local@w
        o.data.update()
        changed_geometry.append(o.name)

after={o.name:o.matrix_world for o in sc.objects if o.type=='MESH'}
assert all(n in after and after[n]==m for n,m in before.items())
added=sorted(after.keys()-before.keys())
if cycle!='r0':
    bpy.ops.export_scene.gltf(filepath=str(out/'BOLDUNGO-maison.glb'),export_format='GLB')
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'BOLDUNGO-maison.blend'))
(out/'objects.json').write_text(json.dumps({'cycle':cycle,'input_sha256':hashlib.sha256(Path(source).read_bytes()).hexdigest(),
     'input_meshes':len(before),'output_meshes':len(after),'added_objects':added,
     'all_input_object_transforms_unchanged':True,'facade_mesh_objects_reprofiled':len(changed_geometry)},ensure_ascii=False,indent=2))

sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading
sh.color_type='MATERIAL';sh.light='STUDIO';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';sc.world.color=(.20,.24,.31)
sc.render.image_settings.file_format='PNG'
camd=bpy.data.cameras.new('Caméra fixe')
cam=bpy.data.objects.new('Caméra fixe',camd)
sc.collection.objects.link(cam);sc.camera=cam;camd.sensor_fit='HORIZONTAL'
for name,p in json.loads(Path(cameras).read_text()).items():
    if 'look' in p:
        pos,t,lens=p['look']
        cam.location=pos;cam.rotation_euler=(Vector(t)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
        w,h=p['image_size'];camd.lens=lens;camd.shift_x=camd.shift_y=0
    else:
        w,h=p['image_size'];mx,my=p['principal']
        cam.matrix_world=(Matrix(p['rotation_rows']).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        cam.location=p['center'];camd.lens=p['focal_px']*camd.sensor_width/w
        camd.shift_x=(w/2-mx)/w;camd.shift_y=(my-h/2)/w
    sc.render.resolution_x=w;sc.render.resolution_y=h;sc.render.resolution_percentage=100
    sc.render.filepath=str(out/(name+'.png'))
    bpy.ops.render.render(write_still=True)
