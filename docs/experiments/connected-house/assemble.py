"""Re-render the inherited envelope as named assemblies, with controlled alternatives.
Run: blender -b -t 4 --python assemble.py -- prior.glb cameras.json out base|joint|high|grade5
"""
import bpy
import bmesh
import hashlib
import json
import math
import sys
from pathlib import Path
from mathutils import Matrix, Vector

source, cameras, output, mode=sys.argv[sys.argv.index('--')+1:]
out=Path(output);out.mkdir(parents=True,exist_ok=True)
if mode not in {'base','joint','high','grade5'}:raise ValueError(mode)
here=Path(__file__).resolve().parent
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=str(Path(source).resolve()))
sc=bpy.context.scene

def obj(name):
    return sc.objects[name]

def bounds(o):
    w=[o.matrix_world@Vector(v) for v in o.bound_box]
    return [[f(v[i] for v in w) for i in range(3)] for f in (min,max)]

def ray(o,x,y,start,direction):
    inv=o.matrix_world.inverted()
    hit,p,_,_=o.ray_cast(inv@Vector((x,y,start)),inv.to_3x3()@Vector((0,0,direction)))
    return (o.matrix_world@p).z if hit else None

def material(name,col):
    m=bpy.data.materials.new(name);m.diffuse_color=(*col,1)
    return m

def mesh(name,verts,faces,mat):
    data=bpy.data.meshes.new(name);data.from_pydata(verts,[],faces);data.update()
    bm=bmesh.new();bm.from_mesh(data);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(data);bm.free()
    o=bpy.data.objects.new(name,data);sc.collection.objects.link(o);o.data.materials.append(mat)
    return o

def strip(name,xy_rows,bottom,mat):
    # Two vertices per cross section of a single watertight strip. No duplicate
    # interior walls at changes of longitudinal grade.
    n=len(xy_rows)*2
    top=[p for row in xy_rows for p in row]
    faces=[(0,n,n+1,1)]
    for k in range(0,n-2,2):
        a,b,c,d=k,k+1,k+3,k+2
        faces.extend([(a,d,c,b),(a+n,b+n,c+n,d+n),(a,a+n,d+n,d),(b,c,c+n,b+n)])
    faces.append((n-2,n-1,2*n-1,2*n-2))
    return mesh(name,top+[(x,y,bottom) for x,y,z in top],faces,mat)

def pignon_vertical(o,s,t):
    # Same monotone remap for aperture and its masonry, without moving roof/wall ends.
    sys.path.insert(0,str(here.parent/'visual-geometry-fusion'))
    from facade_geometry import remap
    if o.data.users>1:o.data=o.data.copy()
    inv=o.matrix_world.inverted()
    for v in o.data.vertices:
        w=o.matrix_world@v.co;w.z=remap(w.z,s,t);v.co=inv@w
    o.data.update()

post=obj('Poteau');beam=obj('Poutre sous garde-corps sud');deck=obj('Platelage bois, plaque')
(lo,hi)=bounds(post);px,py=(lo[0]+hi[0])/2,(lo[1]+hi[1])/2
end=bounds(obj('Pointe de pignon.001'))[1][0];depth=bounds(obj('Pointe de pignon.001'))[1][1]
B=ray(beam,px,py,0,1);post_top_before=hi[2]
assert B is not None, "Post chosen point misses beam"
q=bounds(obj('Trottoir au pignon'))[0][1]
cour=obj('Cour')
if mode!='base':
    # Correct a mesh interpenetration, not the location or length inferred for the real post.
    inv=post.matrix_world.inverted()
    if post.data.users>1:post.data=post.data.copy()
    for vt in post.data.vertices:
        w=post.matrix_world@vt.co
        if w.z>=(lo[2]+hi[2])/2:
            w.z=B
            vt.co=inv@w
    post.data.update()
    for o in list(sc.objects):
        if o.name.startswith(('Trottoir au pignon','Trottoir incliné de raccord','Chaussée, profil hypothétique')):
            bpy.data.objects.remove(o,do_unlink=True)
    grade=.05 if mode=='grade5' else .98/end
    baseline=-.07
    corner=end+.80; tail=end+4.30
    sidewalk=material('Trottoir minéral',(.56,.55,.51))
    road=material('Chaussée sombre',(.35,.34,.33))
    zx=lambda x:baseline+grade*max(0.,end-x)-.02*max(0.,x-corner)
    zs=(0,end,corner,tail)
    strip('Trottoir rue — bordure continue',[[(x,depth,zx(x)),(x,depth+.63,zx(x))] for x in zs],-.44,sidewalk)
    strip('Rue — chaussée continue',[[(x,depth+.63,zx(x)-.065),(x,depth+3.95,zx(x)-.065)] for x in zs],-.44,road)
    strip('Parvis — liaison au trottoir rue',[[(end,y,baseline),(corner,y,baseline)] for y in (q,0.,depth)],-.35,sidewalk)
    door=obj('Pignon rue vitrage.005');a,b=bounds(door)
    # P1 shows a light doorstep at the lower glazed double door. The small
    # projection joins the extant side of the door to the forecourt.
    sh=material('Seuil minéral de la porte',(.63,.61,.55))
    strip('Seuil visible de la porte vitrée', [[(x,a[1]-.035,.035),(x,b[1]+.035,.035)]
          for x in (end-.175,end+.19)],baseline,sh)
    a,b=bounds(obj('Jardin vitrage.001'))
    strip('Seuil jardin — liaison dalle et dormant',
          [[(a[0],y,2.80),(b[0],y,2.80)] for y in (-.06,.155)],2.758,sh)
else:
    grade=.98/end

if mode=='high':
    # Photo-only alternative for the top window row, not a floor slab.
    for o in list(sc.objects):
        if o.type=='MESH' and o.name.startswith(('Pignon rue','P1 ')):
            pignon_vertical(o,[-.2,4.14,4.615,6.095,6.95],[-.2,4.14,5.045,6.565,6.95])

bpy.context.view_layer.update()
for o in sc.objects:
    if o.type=='MESH':o.data.update()
bpy.context.view_layer.update()

def witnesses():
    p={},[]
    parts,links=p
    def add(name,role,lo,hi,e='assumed'):
        parts[name]={'id':name,'role':role,'lo':lo,'hi':hi,'evidence':e}
    def geom(id_,name,role,e='inferred'):
        lo,hi=bounds(obj(name));add(id_,role,lo,hi,e);return lo,hi
    def link(a,b,mode,e='inferred'):links.append({'a':a,'b':b,'mode':mode,'evidence':e})
    def patch(name,role,x,y,z,w=.06):
        add(name,role,[x-w,y-w,z-.06],[x+w,y+w,z])
    posts=geom('post','Poteau','post')
    top=ray(post,px,py,3,-1)
    assert top is not None
    local_deckbottom=ray(deck,px,py,2.38,1)
    local_beamtop=ray(beam,px,py,4.,-1)
    assert local_deckbottom is not None and local_beamtop is not None
    add('post_beam','beam',[px-.065,py-.065,B],[px+.065,py+.065,local_beamtop])
    add('deck','deck',[px-.085,py-.085,local_deckbottom],[px+.085,py+.085,bounds(deck)[1][2]])
    patch('court_under_post','ground',px,py,ray(cour,px,py,2,-1))
    link('post','post_beam','supports','observed');link('post','court_under_post','founded_on','assumed')
    link('post_beam','deck','supports','inferred')

    turning=geom('turn','Palier tournant','landing')
    for id_,name,role,side,level in [
       ('low_arrival','Marche basse.006','stair_upper_endpoint',1,turning[1][2]),
       ('high_departure','Marche haute','stair_lower_endpoint',0,turning[1][2]),
       ('high_arrival','Marche haute.008','stair_upper_endpoint',0,bounds(obj('Dalle béton pleine'))[1][2])]:
        a,b=bounds(obj(name))
        # Estimate pre-riser approach from two reconstructed step tops,
        # not from the very landing this endpoint is meant to check.
        z=b[2] if id_!='high_departure' else 2*b[2]-bounds(obj('Marche haute.001'))[1][2]
        add(id_,role,[a[0],a[1],z],[b[0],b[1],z+.02])
        link(id_,'concrete' if id_=='high_arrival' else 'turn','meets_level','inferred')
    geom('concrete','Dalle béton pleine','landing')
    L,H=geom('recess_door','Porte en retrait','door','assumed')
    geom('recess_sill','Seuil porte','floor','assumed');link('recess_door','recess_sill','walkable_threshold','assumed')
    a,b=bounds(obj('Jardin vitrage.001'))
    add('garden_access','door',[a[0],a[1],2.80],b,'inferred')
    if mode!='base':
        geom('garden_sill','Seuil jardin — liaison dalle et dormant','floor','assumed')
        link('garden_access','garden_sill','walkable_threshold','inferred')
    else:
        link('garden_access','concrete','walkable_threshold','inferred')

    a,b=bounds(obj('Pignon rue vitrage.005'))
    add('pignon_door','door',[a[0],a[1],.035],b,'inferred')
    if mode!='base':geom('public_sill','Seuil visible de la porte vitrée','floor','assumed')
    else:geom('public_sill','Trottoir au pignon','floor','assumed')
    link('pignon_door','public_sill','walkable_threshold','inferred')

    # Use local material patches, not the envelope of a roof with a sloping underside.
    x,y=4.,.12
    h=ray(obj('Deux pans et rives'),x,y,4.,1)
    wall=[o for o in sc.objects if o.type=='MESH' and (o.name=='Jardin' or o.name.removeprefix('Jardin.').isdigit())]
    wall=[p for o in wall if (p:=ray(o,x,y,9.,-1)) is not None]
    if h is not None and wall:
        add('roof_eave','roof',[x-.05,y-.05,h],[x+.05,y+.05,h+.20],'inferred')
        patch('wall_top','wall',x,y,max(wall));link('roof_eave','wall_top','borne_by','inferred')

    w0,w1=geom('window_top','Pignon rue vitrage','window','observed')
    add('wall_host_envelope','wall',[end-.24,0,-.2],[end+.02,depth,6.95],'inferred')
    link('window_top','wall_host_envelope','hosted_in','observed')
    add('floor_hypothesis_window','floor',[w0[0]-.05,w0[1]-.1,4.20],[w1[0]+.05,w1[1]+.1,4.30])
    link('window_top','floor_hypothesis_window','serves_level','assumed')
    # No solid edge witness along a sloped parapet, never turn a bounding box
    # into a barrier; the missing-link record is intentional.
    link('sloped_parapet_unknown','turn','guards','observed')
    seam=bounds(obj('Dalle béton pleine'))[1][0]
    seam_checks=[]
    for y in (-.35,-1.10,-1.90,-2.65):
        west=ray(obj('Dalle béton pleine'),seam-.015,y,4.,-1)
        east=ray(deck,seam+.015,y,4.,-1)
        seam_checks.append({'height_delta': None if west is None or east is None else east-west})
    return {'level_join_deck_to_concrete':seam_checks,'parts':list(parts.values()),'links':links,'beam_under':B,'post_top':top,'old_post_top':post_top_before,
            'post_overlap':top-B,'deck_lower':local_deckbottom,'beam_upper':local_beamtop}

audit=witnesses()
audit.update(mode=mode,grade_relative=grade,photo_constraints=mode!='base',source_sha256=hashlib.sha256(Path(source).read_bytes()).hexdigest())
(out/'witnesses.json').write_text(json.dumps(audit,indent=2,ensure_ascii=False)+'\n')

def collection(name):
    c=bpy.data.collections.new(name);sc.collection.children.link(c);return c

if mode in ('joint','high'):
    groups={n:collection(n) for n in ('Maison · murs et ouvertures','Maison · toiture','Accès · escalier et palier','Terrasse · bois et appuis','Terrain · parvis et rue','Contexte · voisinage')}
    for o in list(sc.objects):
        if o.type!='MESH':continue
        n=o.name
        if n.startswith(('Chaussée','Rue —','Trottoir','Cour','Parvis','Rebord')):g='Terrain · parvis et rue'
        elif n.startswith(('Deux pans','Pointe de pignon','Souche','Chapeau')):g='Maison · toiture'
        elif n.startswith(('Platelage','Poteau','Poutre','Contrefiche','Lisse','Barreau')):g='Terrasse · bois et appuis'
        elif n.startswith('Contexte'):g='Contexte · voisinage'
        elif n.startswith(('Pignon rue','P1','Jardin','Rue montante','Retour peu','Descente','Pavé')):g='Maison · murs et ouvertures'
        else:g='Accès · escalier et palier'
        for c in list(o.users_collection):c.objects.unlink(o)
        groups[g].objects.link(o)
    bpy.ops.export_scene.gltf(filepath=str(out/'BOLDUNGO-ensembles.glb'),export_format='GLB',export_extras=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'BOLDUNGO-ensembles.blend'))

sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading;sh.color_type='MATERIAL';sh.light='STUDIO';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';sc.world.color=(.20,.24,.31)
camd=bpy.data.cameras.new('Caméra fixe')
cam=bpy.data.objects.new('Caméra fixe',camd)
sc.collection.objects.link(cam);sc.camera=cam;camd.sensor_fit='HORIZONTAL'
for name,p in json.loads(Path(cameras).read_text()).items():
    if 'look' in p:
        pos,t,lens=p['look'];cam.location=pos;cam.rotation_euler=(Vector(t)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
        w,h=p['image_size'];camd.lens=lens;camd.shift_x=camd.shift_y=0
        camd.type='ORTHO' if p.get('ortho') else 'PERSP'
        camd.ortho_scale=lens
    else:
        w,h=p['image_size'];mx,my=p['principal']
        cam.matrix_world=(Matrix(p['rotation_rows']).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        cam.location=p['center'];camd.lens=p['focal_px']*camd.sensor_width/w
        camd.shift_x=(w/2-mx)/w;camd.shift_y=(my-h/2)/w;camd.type='PERSP'
    sc.render.resolution_x=w;sc.render.resolution_y=h;sc.render.resolution_percentage=100
    sc.render.filepath=str(out/(name+'.png'));bpy.ops.render.render(write_still=True)
