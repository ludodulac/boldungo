"""Mount an already exported module by similarity transform. Never move it for a camera.
blender -b -t 4 --python integrate.py -- BASE.glb MODULE.glb OUTPUT east|seams [POSES.json]
"""
import bpy
import bmesh
import hashlib
import json
import math
import sys
from pathlib import Path
from mathutils import Matrix, Vector

base, ref, out, mode, *posefile = sys.argv[sys.argv.index('--')+1:]
out = Path(out)
out.mkdir(parents=True,exist_ok=True)
if mode not in {'east','seams'}:
    raise ValueError('Choose the east-corner-only or the entrance+corner registration')
scene=bpy.context.scene
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

old_annex=('Barreau','Basse,','Haute,','Lisse bois','Renfort Y','Terrasse, platelage','Poteau','Poutre',
           'Palier dalle','Jambage','Parapet','Palier tournant','Retour du parapet')
placeholder=('Cour','Mur sud de la maison','Retour ouest de la maison','Fenêtre verticale','Montant fenêtre','Accès haut','Baie depuis terrasse')

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def load(path):
    prev=set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(Path(path).resolve()))
    return set(scene.objects)-prev

host=load(base)
for ob in host.copy():
    if ob.type=='MESH' and ob.name.startswith(old_annex):
        bpy.data.objects.remove(ob,do_unlink=True)
        host.remove(ob)
# Compute the mount from model junctions only, not from projection errors.
z0=-.11
old_l=8.5
s=(2.78-z0)/1.85
door_ref=(.04+.68)/2
door_host=(.79+1.67)/2
corner=4.74
ratio=door_host/old_l
x0=old_l-s*corner if mode=='east' else s*(ratio*corner-door_ref)/(1-ratio)
end=x0+s*corner
cx=end/old_l
if mode=='seams':
    # Change the HOST's span only. The annex remains a similarity of reference.
    for ob in host:
        if ob.type=='MESH':
            ob.matrix_world=Matrix.Diagonal((cx,1,1,1))@ob.matrix_world
scale=Matrix.Diagonal((s,s,s,1))
transform=Matrix.Translation((x0,0,z0))@scale

def mat(n,c):
    m=bpy.data.materials.new(n);m.diffuse_color=(*c,1);m.roughness=.7
    return m
stone=mat('Enduit minéral',(.80,.79,.74))
lime=mat('Enduit plus clair',(.84,.82,.77))
masonry=mat('Maçonnerie',(.62,.62,.56))
rough=mat('Couronnement et marches',(.55,.53,.49))
light=mat('Dormants clairs',(.76,.77,.73))
glass=mat('Verre gris réfléchissant',(.23,.32,.34))
street=mat('Chaussée',(.32,.33,.32))
grout=mat('Soubassement et trottoir',(.53,.51,.47))
wood=mat('Bois',(.56,.39,.24))
darkwood=mat('Ossature bois',(.38,.28,.21))

annex=load(ref)
module_mesh=[]
for ob in annex:
    if ob.type!='MESH': continue
    if ob.name.startswith(placeholder):
        bpy.data.objects.remove(ob,do_unlink=True)
        continue
    ob.matrix_world=transform@ob.matrix_world
    module_mesh.append(ob)
    # Diagnostic face colors were used only for the isolated comparison.
    for slot in ob.material_slots:
        m=slot.material
        if not m: continue
        if m.name.startswith(('Faces vers','Joue interne')): slot.material = stone
        elif m.name.startswith('Bois'): slot.material = wood
        elif m.name.startswith('Marches'): slot.material = rough
        elif m.name.startswith('Fond'): slot.material = masonry

def mesh(n,v,faces,material):
    me=bpy.data.meshes.new(n);me.from_pydata(v,[],faces);me.update()
    bm=bmesh.new();bm.from_mesh(me);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(me);bm.free()
    o=bpy.data.objects.new(n,me);scene.collection.objects.link(o);o.data.materials.append(material)
    return o

def box(n,x0,x1,y0,y1,z0,z1,m):
    v=[(x,y,z) for z in (z0,z1) for x,y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
    return mesh(n,v,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m)

if mode=='seams':
    # In P2 the low bay shows successive little translucent blocks, not
    # a swinging door. Keep position and jamb from the same host aperture.
    for ob in list(host):
        if ob.type=='MESH' and ob.name.startswith('Rue montante montant'):
            z=(ob.matrix_world@Vector(ob.bound_box[0])).z
            if z<2:
                host.remove(ob)
                bpy.data.objects.remove(ob,do_unlink=True)
    for i in range(4):
        for j in range(5):
            x=1.82*cx+i*.19*cx; z=.73+j*.206
            box('Pavé de verre visible côté rue',x,x+.168*cx,7.020,7.036,z,z+.185,glass)
    # Retain normalized end grades from v4; put a continuous curb next to
    # the north wall so the street slant is visible independent of camera tilt.
    for ob in list(host):
        if ob.type=='MESH' and ob.name.startswith(('Pente de rue','Rebord de cour distinct')):
            host.remove(ob)
            bpy.data.objects.remove(ob,do_unlink=True)
    def strip(n,y0,y1,offset,m):
        u=[(x,y,z+offset) for y in (y0,y1) for x,z in [(0,.92),(end,-.06),(end+4.3,-.15)]]
        for a,b,c,d in ((0,1,4,3),(1,2,5,4)):
            outline=[u[i] for i in (a,b,c,d)]
            v=[(x,y,-.44) for x,y,z in outline]+outline
            mesh(n,v,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m)
    strip('Trottoir incliné de raccord, hypothèse',7.15,7.78,.06,grout)
    strip('Chaussée, profil hypothétique conservé',7.78,11.1,-.005,street)

def bbox(objs):
    points=[ob.matrix_world@Vector(c) for ob in objs for c in ob.bound_box]
    return [[min(p[i] for p in points) for i in range(3)],[max(p[i] for p in points) for i in range(3)]]

bpy.context.view_layer.update()
audit={
    'registration':mode, 'input_sha256':{'whole_old':digest(base),'frozen_module':digest(ref)},
    'similarity':{'scale':s,'translation':[x0,0,z0]},'host_end':end,'host_length_ratio':cx,
    'east_corner_gap':0, 'upper_access_center_x_residual':round((x0+s*door_ref)-door_host* (cx if mode=='seams' else 1),5),
    'upper_threshold_height_residual':round((z0+s*1.85)-2.8,5),
    'module_bbox':bbox(module_mesh),'module_mesh_count':len(module_mesh),
    'stairs':{k:sum(o.name.startswith(k) for o in module_mesh) for k in ('Marche basse','Marche haute')},
    'safety_note':'architectural sketch, not a structural or accessibility certification'
}
# Trace two different directions through the actual rendered meshes.
deps=bpy.context.evaluated_depsgraph_get()
def ray(origin,direction):
    o=transform@Vector(origin)
    hit,point,_,_,obj,_=scene.ray_cast(deps,o,Vector(direction),distance=6*s)
    if not hit:return None
    local=transform.inverted()@point
    return {'object': obj.name, 'local_position':[round(i,5) for i in local]}
audit['mouth_center_ray']=ray((-.38,-1.15,.88),(1,0,0))
audit['southern_face_ray']=ray((.55,-2.36,.88),(0,1,0))
audit['drawings_contacts']={}
for label,lhs,rhs in [
    ('upper_parapet_to_landing','Joue haute continue','Bandeau ouest'),
    ('lower_cheek_to_turn','Joue ouest basse','Retour ouest du palier bas'),
    ('post_to_deck','Poteau','Platelage bois'),
    ('upper_approach_to_concrete','Marche haute','Dalle béton pleine')]:
    a=[o for o in module_mesh if o.name.startswith(lhs)]
    b=[o for o in module_mesh if o.name.startswith(rhs)]
    ba,bb=bbox(a),bbox(b)
    gap=max(max(ba[0][i]-bb[1][i],bb[0][i]-ba[1][i],0) for i in range(3))
    audit['drawings_contacts'][label]={'axis_aligned_clearance':round(gap,6),'limit':'bounding boxes, not an engineering connection proof'}

# Export the assembled scene only; section planes are render copies.
bpy.ops.object.select_all(action='DESELECT')
for ob in scene.objects:
    if ob.type=='MESH':ob.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(out/'maison-integree.glb'),export_format='GLB',use_selection=True)

scene.render.engine='BLENDER_WORKBENCH'
sh=scene.display.shading;sh.light='STUDIO';sh.color_type='MATERIAL';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';scene.world.color=(.20,.24,.31)
scene.render.image_settings.file_format='PNG'
cam_data=bpy.data.cameras.new('Vue');cam=bpy.data.objects.new('Vue',cam_data);scene.collection.objects.link(cam);scene.camera=cam
cams={
 'p1':((24.4,7.6,1.42),(end,3.55,3.52),42,(730,1050)),
 'p2':((11.92,10.05,1.70),(5.14,6.86,3.36),39,(730,1050)),
 'p3':((9.10,-17.35,2.38),(2.63,-.50,3.54),39,(1260,670)),
 'p4':((-4.88,-8.84,1.48),(1.63,-.65,3.54),38,(735,1050)),
 'p5':((-9.35,-8.22,1.52),(.01,-1.34,3.77),36,(735,1050)),
 'plan':((2.40,-.4,23),(2.4,-.4,0),17,(1100,840)),
 'section':((1.10,-17,3.25),(1.10,-1.2,3.25),14,(1160,780)),
 'entier':((16,-20,11.0),(2.8,0.65,3.15),49,(1200,820)),
 'oppose':((15,18,8),(3,3,2.9),43,(960,700)),
 'dessous':((7.9,-6.8,1.5),(3.4,-1.1,1.54),37,(960,720))
}
def output(name,res):
    scene.render.resolution_x,scene.render.resolution_y=res
    scene.render.resolution_percentage=100
    scene.render.filepath=str(out/(name+'.png'));bpy.ops.render.render(write_still=True)

for name,(pos,t,lens,res) in cams.items():
    if mode=='east' and name not in {'p3','p5','entier','plan'}:continue
    cut=[]
    if name=='section':
        for ob in list(scene.objects):
            if ob.type!='MESH':continue
            duplicate=ob.copy(); duplicate.data=ob.data.copy()
            scene.collection.objects.link(duplicate);ob.hide_render=True
            bm=bmesh.new();bm.from_mesh(duplicate.data)
            bm.transform(ob.matrix_world)
            ret=bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.0001,
              plane_co=(0,-1.16*s,0),plane_no=(0,-1,0),clear_outer=True)
            edges=[e for e in ret['geom_cut'] if isinstance(e,bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
            if edges:bmesh.ops.holes_fill(bm,edges=edges,sides=0)
            bm.transform(ob.matrix_world.inverted());bm.to_mesh(duplicate.data);bm.free()
            cut.append((ob,duplicate))
    cam.location=pos;cam.rotation_euler=(Vector(t)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
    cam_data.type='ORTHO' if name in ('plan','section') else 'PERSP'
    cam_data.lens=lens;cam_data.ortho_scale=lens
    output(name,res)
    for ob,duplicate in cut:
        ob.hide_render=False;bpy.data.objects.remove(duplicate,do_unlink=True)
if posefile:
    data=json.loads(Path(posefile[0]).read_text())
    for name,p in data.items():
        w,h=p['image_size'];mx,my=p['principal']
        orient=Matrix(p['rotation_rows']).transposed()@Matrix.Diagonal((1,-1,-1))
        cam.matrix_world=orient.to_4x4()
        cam.location=Vector(p['center']) if p.get('space')=='whole' else transform@Vector(p['center'])
        cam_data.type='PERSP';cam_data.sensor_fit='HORIZONTAL';cam_data.lens=p['focal_px']*cam_data.sensor_width/w
        cam_data.shift_x=(w/2-mx)/w;cam_data.shift_y=(my-h/2)/w
        output(name,(w,h))
(out/'integration.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n')
