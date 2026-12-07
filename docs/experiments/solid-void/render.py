"""Render normalized stair-and-mouth alternatives independently of the house scene.
blender -b -t 4 --python render.py -- variants.json output
"""
import bpy
import bmesh
import json
import sys
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

src,out=sys.argv[sys.argv.index('--')+1:]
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


projections={}
S=data['scene']; X,Y,H=S['block']; mid=S['middleLevel']; ground=S['yardLevel']
for name,v in data['variants'].items():
    projections[name]={}
    shift=v.get('shiftX',0.)
    Y=v.get('outerY',S['block'][1]); j0,j1=v.get('mouthLateral',(.26,1.26))
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    depth=v['depth']
    axis=v['axis']
    box('Sol de cour',-5,6,0,5,-.20,ground,soil)
    box('Maison simplifiée',-2.8,4.6,-.22,0,-.11,4.85,host)
    box('Étage de contexte',-.34,.38,-.010,.018,2.06,3.05,glass)
    box('Fenêtre de contexte',-.25,.30,-.010,.018,3.46,4.48,glass)
    box('Platelage côté terrasse',X,4.6,0,Y,1.68,H,wood)
    for i in range(13):
        px=X+.06+.225*i
        box('Barreau',px,px+.045,Y-.05,Y+.005,H,H+.7,wood)
    box('Lisse',X,4.6,Y-.07,Y+.025,H+.67,H+.75,wood)
    box('Poteau de contexte',3.65,3.80,1.18,1.33,0,1.70,wood)
    box('Dalle du palier',0,X,0,Y,H-.23,H,white)
    box('Parapet haut jardin',0,X,Y-.12,Y,H,H+.72,white)
    box('Parapet haut côté volée',0,.12,(.62 if v['wallAttached'] else 1.05),Y,H,H+.72,white)
    if depth==0:
        box('Contre-épreuve : bouche bouchée',0,X,0,Y,0,H-.23,white)
    elif axis==0:
        # Mouth lies in x=0; enter parallel to the façade, toward +x.
        box('Plein au côté maison',0,X,0,j0,0,H-.23,white)
        box('Jambage et retour extérieur pleins',0,X,j1,Y,0,H-.23,white)
        if depth<X:
            box('Plan d’arrêt hypothétique',depth,X,j0,j1,0,H-.23,inside)
    else:
        # Mouth lies in y=Y; enter toward the façade and -y.
        box('Joue gauche du palier',0,.26,0,Y,0,H-.23,white)
        box('Joue droite du palier',1.26,X,0,Y,0,H-.23,white)
        box('Plan d’arrêt hypothétique',.26,1.26,0,Y-depth,0,H-.23,inside)

    x0,x1=S['upperRun']; x0+=shift-.27
    y0=.00 if v['wallAttached'] else .34
    y1=y0+.62
    for i in range(8):
        xa=x0+(x1-x0)*i/8; xb=x0+(x1-x0)*(i+1)/8
        box('Marche haute',xa,xb,y0,y1,-.005,mid+(H-mid)*(i+1)/8,masonry)
    ramp_wall('Maçonnerie continue haute', (x0,y1),(x1,y1),(x1,y1+.12),(x0,y1+.12),mid+.61,H+.70,white)
    if y0:
        ramp_wall('Joue arrière décollée',(x0,y0-.10),(x1,y0-.10),(x1,y0),(x0,y0),mid+.61,H+.70,white)
    a,b=S['lowerRunY']
    wx0,wx1=-2.53+shift,-1.91+shift
    for i in range(6):
        ya=a-(a-b)*(i+1)/6; yb=a-(a-b)*i/6
        box('Marche basse',wx0,wx1,ya,yb,-.004,mid*(i+1)/6,masonry)
    ramp_wall('Joue basse gauche au sol',(wx0-.13,a),(wx0-.13,b),(wx0,b),(wx0,a),.61,mid+.61,gray)
    ramp_wall('Joue basse droite au sol',(wx1,a),(wx1,b),(wx1+.13,b),(wx1+.13,a),.61,mid+.61,white)
    box('Palier tournant',wx0-.01,wx1+.12,y0,1.58,-.005,mid,masonry)
    box('Joue tournante extérieure',wx1,wx1+.13,y1,1.58,-.004,mid+.61,white)
    box('Joue tournante liée au mur',wx0-.13,wx0,y0,1.58,-.005,mid+.61,gray)

    # Author in portal-local x/y coordinates. Reflect to the 3D world so
    # photos oriented from the garden put the stair left and the wood right.
    for obj in scene.objects:
        if obj.type=='MESH': obj.scale.y=-1
    camd=bpy.data.cameras.new('Vue');cam=bpy.data.objects.new('Vue',camd)
    scene.collection.objects.link(cam);scene.camera=cam
    fixed={
      'p3':((2.3,8.0,1.72),(.28,.65,1.92),40,'PERSP'),
      'p4':((-4.55,3.7,1.52),(-.17,.82,1.52),42,'PERSP'),
      'p5':((-5.1,4.8,1.45),(-.23,1.10,1.54),40,'PERSP'),
      'plan':((-.19,1.32,10),(-.19,1.32,0),5.6,'ORTHO'),
      'coupe':((.13,8,1.25),(.13,0,1.25),5.65,'ORTHO')}
    if name=='I_outboard':
        fixed['p5-large']=((-6.15,5.75,1.47),(-.28,1.15,1.43),37,'PERSP')
        fixed['sol']=((-4.28,2.1,1.02),(.20,1.11,1.12),41,'PERSP')
    for view,(p,t,lens,kind) in fixed.items():
        cut=[]
        if view=='coupe':
            # Fixed y=.87 section for all variants; export no false box walls.
            for ob in list(scene.objects):
                if ob.type!='MESH': continue
                dup=ob.copy();dup.data=ob.data.copy();scene.collection.objects.link(dup);ob.hide_render=True
                bm=bmesh.new();bm.from_mesh(dup.data)
                rep=bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                    dist=.00001,plane_co=(0,.87,0),plane_no=(0,1,0),clear_outer=True)
                edges=[e for e in rep['geom_cut'] if isinstance(e,bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
                dup.data.materials.append(cutmat)
                if edges:
                    for f in bmesh.ops.holes_fill(bm,edges=edges,sides=0)['faces']:f.material_index=1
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
        if view in ('p3','p4','p5') and depth:
            bpy.context.view_layer.update()
            # Same-height ordered anchors, no pose fitted to the photographs.
            z=H-.23
            corner=world_to_camera_view(scene,cam,Vector((0,-Y,z)))
            jaw=world_to_camera_view(scene,cam,Vector((0,-j1,z) if axis==0 else (1.26,-Y,z)))
            projections[name][view]={'right_jamb_x':round(jaw.x,5),'outside_corner_x':round(corner.x,5),
                'jamb_minus_corner_widths':round(jaw.x-corner.x,5)}
        scene.render.filepath=str(out/(name+'-'+view+'.png'))
        bpy.ops.render.render(write_still=True)
        for ob,dup in cut:
            ob.hide_render=False;bpy.data.objects.remove(dup,do_unlink=True)

(out/'projections.json').write_text(json.dumps(projections,indent=2)+'\n')
