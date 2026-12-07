"""Render one authored structure with fixed cameras and physical section.
blender -b -t 4 --python render.py -- hypothesis.json out [glb]
Local coordinates: +x east, +y south before reflection into Blender.
"""
import bpy
import bmesh
import json
import sys
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

src,out,*options=sys.argv[sys.argv.index('--')+1:]
out=Path(out).resolve()
out.mkdir(parents=True,exist_ok=True)
data=json.loads(Path(src).read_text())
scene=bpy.context.scene
scene.render.engine='BLENDER_WORKBENCH'
scene.render.image_settings.file_format='PNG'
sh=scene.display.shading
sh.light='STUDIO'
sh.studiolight_rotate_z=0.8
sh.color_type='MATERIAL'
sh.show_cavity=True
sh.cavity_type='BOTH'
sh.show_shadows=False
sh.background_type='WORLD'
scene.world.color=(.20,.24,.31)


def mat(n, rgb):
    m=bpy.data.materials.new(n)
    m.diffuse_color=(*rgb,1)
    return m


white=mat('Enduit',(.84,.80,.71))
masonry=mat('Marches',(.62,.60,.54))
gray=mat('Joue basse extérieure',(.63,.63,.60))
host=mat('Maison — contexte seul',(.77,.78,.72))
soil=mat('Cour',(.50,.48,.42))
wood=mat('Bois — contexte seul',(.52,.38,.26))
glass=mat('Vitrage',(.26,.32,.35))
inside=mat('Fond hypothétique',(.40,.39,.35))
cutmat=mat('Matériau traversé par la coupe',(.77,.43,.20))
def mesh(n,v,f,ma):
    me=bpy.data.meshes.new(n)
    me.from_pydata(v,[],f)
    bm=bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    ob=bpy.data.objects.new(n,me)
    scene.collection.objects.link(ob)
    me.materials.append(ma)
    return ob


def solids(n,xy,bottom,top,ma):
    return mesh(n,[(*p,z) for zs in (bottom,top) for p,z in zip(xy,zs,strict=True)],
                [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],ma)


def box(n,x0,x1,y0,y1,z0,z1,ma):
    return solids(n,[(x0,y0),(x1,y0),(x1,y1),(x0,y1)],[z0]*4,[z1]*4,ma)


def ramp_wall(n,a,b,c,d, z0,z1,ma):
    return solids(n,[a,b,c,d],[-.04]*4,[z0,z1,z1,z0],ma)


import math

green=mat('Faces vers le sud (croquis)',(.32,.68,.60))
pink=mat('Faces vers l’ouest (croquis)',(.71,.34,.49))
orange=mat('Joue interne de la volée basse',(.85,.51,.28))
frame=mat('Dormant',(.30,.29,.26))
black=mat('Porte vue en retrait ou zone non résolue',(.055,.075,.085))
wood.diffuse_color=(.54,.34,.20,1)
if data.get("palette","natural")!="sketch":
    green=pink=white
    orange=gray

def beam(n,a,b,w,ma=wood):
    v=Vector(b)-Vector(a)
    cx,cy,cz=(Vector(a)+Vector(b))*.5
    ob=box(n,-w*.5,w*.5,-w*.5,w*.5,-v.length*.5,v.length*.5,ma)
    ob.location=(cx,cy,cz)
    ob.rotation_euler=v.to_track_quat('Z','Y').to_euler()
    return ob

def segment(n,a,b,z0,z1,t,ma):
    x,y=a; u,v=b; L=math.hypot(u-x,v-y)
    dx,dy=(v-y)*t/(2*L),-(u-x)*t/(2*L)
    return solids(n,[(x+dx,y+dy),(u+dx,v+dy),(u-dx,v-dy),(x-dx,y-dy)],[z0]*4,[z1]*4,ma)

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
v=data['geometry']
X,y,H=1.55,1.94,1.85
j0,j1=v.get('mouth_y',[.70,1.70])
mw,tail=v.get('host_end',4.74),v.get('deck_inset',0)
mid=.81
outer=v.get('foot_y',3.13)
left,right=-2.77,-2.07
gap=v.get('wall_gap',0)
upper_start=-2.71
concrete_top=H+.65
box('Cour',-4.2,5.5,-.35,4.7,-.11,-.006,soil)
box('Mur sud de la maison',-2.95,mw,-.34,0,0,4.82,green)
box('Retour ouest de la maison',-3.19,-2.95,-1.3,0,0,4.82,pink)
for n,x0,x1,z0,z1 in (
  ('Fenêtre verticale',-.85,-.16,3.43,4.50),
  ('Accès haut',.04,.68,1.86,3.05),
  ('Baie depuis terrasse',3.36,4.17,1.86,2.52)):
    box(n,x0,x1,-.005,.014,z0,z1,black)
    if n=='Fenêtre verticale':
        box('Montant fenêtre',.5*(x0+x1)-.019,.5*(x0+x1)+.019,.015,.04,z0,z1,masonry)
box('Dalle béton pleine',0,X,0,y,H-.24,H,green)
box('Soubassement près de la maison',0,X,0,j0,0,H-.24,white)
box('Jambage extérieur',0,X,j1,y,0,H-.24,green)
# Build the corner with non-overlapping outer faces.
box('Parapet béton jardin',.12,X,y-.13,y,H,concrete_top,green)
box('Bandeau ouest, face visible',-.015,0,.68,y,H-.24,concrete_top,pink)
box('Corps du parapet ouest',0,.12,.68,y,H,concrete_top,pink)
depth=v.get('back_x')
if depth is not None:
    if v.get('rear_door'):
        a,b=j0+.22,j1-.16; z=.04; top=1.33
        box('Mur de fond gauche du dormant',depth,X,j0,a,0,H-.24,inside)
        box('Mur de fond droit du dormant',depth,X,b,j1,0,H-.24,inside)
        box('Mur de fond au-dessus de la porte',depth,X,a,b,top,H-.24,inside)
        box('Porte en retrait',depth+.045,depth+.07,a,b,z,top,black)
        box('Fermeture de fond derrière la porte',depth+.08,X,a,b,0,top,inside)
        box('Seuil porte',depth-.09,depth+.05,a,b,0,z,frame)
        for t in (a,b): box('Dormant latéral',depth-.024,depth+.044,t-.022,t+.022,z,top,frame)
    else:
        box('Limite d’illustration (profondeur non mesurée)',depth,X,j0,j1,0,H-.24,inside)

# Lower flight northwards; upper flight turns east against the south wall.
lo=v['lower_steps']; hi=v['upper_steps']
for i in range(lo):
    ya=outer-(outer-1.42)*(i+1)/lo; yb=outer-(outer-1.42)*i/lo
    box('Marche basse',left,right,ya,yb,-.006,mid*(i+1)/lo,masonry)
ramp_wall('Joue ouest basse jusqu’au sol',(left-.13,outer),(left-.13,1.42),(left,1.42),(left,outer),.59,mid+.59,pink)
ramp_wall('Joue est basse et couronnement',(right,outer),(right,1.42),(right+.13,1.42),(right+.13,outer),.57,mid+.63,orange)
box('Palier tournant',left-.002,right+.10,gap,1.42,0,mid,masonry)
box('Retour ouest du palier bas',left-.13,left,gap,1.42,0,mid+.59,pink)
upper_end=v.get('stair_end',0)
u_width=.71
for i in range(hi):
    xa=upper_start+(upper_end-upper_start)*i/hi
    xb=upper_start+(upper_end-upper_start)*(i+1)/hi
    box('Marche haute',xa,xb,gap,gap+u_width,0,mid+(H-mid)*(i+1)/hi,masonry)
ramp_wall('Joue haute continue jusqu’au sol',(upper_start,gap+u_width),(upper_end,gap+u_width),
          (upper_end,gap+u_width+.12),(upper_start,gap+u_width+.12),mid+.62,concrete_top,green)
box('Retour maçonné au tournant',right,right+.13,gap+u_width+.12,1.42,0,mid+.63,green)

# Generic quadrilateral. Offset is on the free end, not a cut-out fifth edge.
# Source of these parameters is the per-hypothesis JSON; geometry is not proof.
xy=[(X,0),(mw,0),(mw-tail,y),(X,y)]
solids('Platelage bois, plaque',xy,[H-.16]*4,[H]*4,wood)
for a,b in ((xy[2],xy[3]),(xy[1],xy[2])):
    segment('Lisse haute',a,b,H+.69,H+.75,.075,wood)
    count=math.ceil(math.dist(a,b)/.17)
    for i in range(count+1):
        p=tuple(x+(u-x)*i/count for x,u in zip(a,b))
        box('Barreau',p[0]-.018,p[0]+.018,p[1]-.018,p[1]+.018,H,H+.7,wood)
px,py=v['post']
box('Poteau',px-.08,px+.08,py-.08,py+.08,0,H-.16,wood)
if v.get('braced',True):
    beam('Contrefiche du Y, vers le béton',(px,py,H-.77),(px-.43,py,H-.18),.09)
    if v.get('return_brace'):
        # Hypothesis only: a brace at an end post can reach the return
        # rather than terminate a few centimeters away on the same rail.
        def at_east(d):
            return mw-tail*d/y-.08
        y_back=max(.26,py-.76)
        beam('Contrefiche du Y, vers le retour',(px,py,H-.77),(at_east(y_back),y_back,H-.18),.09)
        segment('Poutre du retour',(at_east(.18),.18),(at_east(y-.10),y-.10),H-.21,H-.145,.14,wood)
    else:
        beam('Contrefiche du Y, vers l’extérieur',(px,py,H-.77),(min(px+.34,mw-tail-.02),py,H-.18),.09)
segment('Poutre sous garde-corps sud',(X,py),(mw-tail,py),H-.21,H-.145,.14,wood)
# Transform coordinates of oriented struts as well as axis-aligned volumes.
for o in scene.objects:
    if o.type=='MESH':
        o.location.y=-o.location.y
        o.rotation_euler.x=-o.rotation_euler.x
        o.rotation_euler.z=-o.rotation_euler.z
        o.scale.y=-1
if options and options[0]=='glb':
    bpy.ops.export_scene.gltf(filepath=str(out/'reference.glb'),export_yup=True)
camd=bpy.data.cameras.new('Vue');cam=bpy.data.objects.new('Vue',camd)
scene.collection.objects.link(cam);scene.camera=cam
fixed={
  'p3':((8.45,12.7,2.40),(1.0,.76,2.25),43,'PERSP'),
  'croquis':((-3.05,7.5,3.1),(-.20,1.06,1.63),35,'PERSP'),
  'p4':((-5.7,4.1,1.77),(-.04,.92,1.76),30,'PERSP'),
  'p5':((-8.04,7.95,2.04),(-.06,.98,1.64),39,'PERSP'),
  'plan':((.82,1.44,12),(.82,1.44,0),9.2,'ORTHO'),
  'coupe':((.62,10,1.64),(.62,0,1.64),8.6,'ORTHO'),
  'coupe-axiale':((-6,1.28,1.53),(2,1.28,1.53),4.3,'ORTHO'),
  'dessous':((4.7,6.6,1.16),(2.3,1.02,1.31),39,'PERSP')}
marker={}
for view,(p,t,lens,kind) in fixed.items():
    cut=[]
    if view.startswith('coupe'):
        # Section at y=1.03 in authoring space, through the mouth and recessed door.
        for ob in list(scene.objects):
            if ob.type!='MESH': continue
            dup=ob.copy();dup.data=ob.data.copy();scene.collection.objects.link(dup);ob.hide_render=True
            bm=bmesh.new();bm.from_mesh(dup.data)
            # Work in world space so the cutting plane doesn't move with struts.
            bm.transform(ob.matrix_world)
            rep=bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                dist=.00001,
                plane_co=(0,-1.03,0) if view=='coupe' else (.52,0,0),
                plane_no=(0,-1,0) if view=='coupe' else (-1,0,0),clear_outer=True)
            edges=[e for e in rep['geom_cut'] if isinstance(e,bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
            dup.data.materials.append(cutmat)
            if edges:
                for f in bmesh.ops.holes_fill(bm,edges=edges,sides=0)['faces']:f.material_index=1
            bm.transform(ob.matrix_world.inverted())
            bm.to_mesh(dup.data);bm.free()
            cut.append((ob,dup))
    p=(p[0],-p[1],p[2]); t=(t[0],-t[1],t[2])
    cam.location=p
    cam.rotation_euler=(Vector(t)-Vector(p)).to_track_quat('-Z','Y').to_euler()
    camd.type=kind
    camd.lens=lens
    camd.ortho_scale=lens
    scene.render.resolution_x=1020
    scene.render.resolution_y=720
    scene.render.resolution_percentage=100
    bpy.context.view_layer.update()
    points={'jamb':(0,-j1,H-.24),'corner':(0,-y,H-.24),
            'deck_start':(X,-y,H), 'deck_corner':(mw-tail,-y,H),'deck_host':(mw,0,H),'post':(px,-py,H-.16)}
    marker[view]={key:[round(z,6) for z in world_to_camera_view(scene,cam,Vector(p))[:2]] for key,p in points.items()}
    scene.render.filepath=str(out/(view+'.png'))
    bpy.ops.render.render(write_still=True)
    for ob,dup in cut:
        ob.hide_render=False;bpy.data.objects.remove(dup,do_unlink=True)
(out/'projection.json').write_text(json.dumps(marker,indent=2)+'\n')
