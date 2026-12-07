"""Run: blender -b -t 4 --python render.py -- SCENE.json OUT cycle.
No imports from previous reconstructions. Normalized units, exterior only.
"""
import json, math, sys
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

scene_path,out,cycle = sys.argv[sys.argv.index('--')+1:]
out=Path(out)
out.mkdir(parents=True,exist_ok=True)
s=json.loads(Path(scene_path).read_text())
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
def mat(n,c):
    m=bpy.data.materials.new(n);m.diffuse_color=(*c,1);return m
white=mat('Enduit clair',(.77,.78,.74)); side=mat('Enduit rue',(.67,.69,.66)); base=mat('Soubassement',(.54,.51,.47))
wood=mat('Bois garde-corps',(.58,.42,.26)); beam=mat('Platelage / structure',(.33,.29,.23)); roof=mat('Couverture sombre',(.16,.18,.20))
glass=mat('Vitrage',(.19,.26,.30)); frame=mat('Encadrements',(.59,.53,.44)); light=mat('Menuiseries claires',(.79,.80,.77))
masonry=mat('Maçonnerie',(.67,.68,.64)); gray=mat('Joue extérieure',(.52,.54,.51)); steps=mat('Marches',(.49,.49,.45))
earth=mat('Cour',(.50,.48,.43)); street=mat('Rue',(.36,.38,.40)); context=mat('Contexte distinct',(.4,.40,.37))
def mesh(n,v,f,m):
    me=bpy.data.meshes.new(n);me.from_pydata(v,[],f);me.update()
    bm=bmesh.new();bm.from_mesh(me);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(me);bm.free()
    ob=bpy.data.objects.new(n,me);bpy.context.collection.objects.link(ob)
    ob.data.materials.append(m);return ob
def prism(n,p,l,h,m):
    k=len(p);return mesh(n,[(x,y,z) for z in (l,h) for x,y in p],[tuple(reversed(range(k))),tuple(range(k,k*2))]+[(i,(i+1)%k,(i+1)%k+k,i+k) for i in range(k)],m)
def box(n,x0,x1,y0,y1,z0,z1,m):
    return prism(n,[(x0,y0),(x1,y0),(x1,y1),(x0,y1)],z0,z1,m)
def bar(n,a,b,w,m):
    a,b=Vector(a),Vector(b)
    bpy.ops.mesh.primitive_cube_add(size=1,location=(a+b)/2)
    ob=bpy.context.object;ob.name=n;ob.dimensions=(w,w,(b-a).length);ob.rotation_euler=(b-a).to_track_quat('Z','Y').to_euler()
    ob.data.materials.append(m);return ob
L,D,E,R=(s['body'][k] for k in ('length','depth','eave','rise'))
# Segment the wall around actual open bays. Dark inset glazing sits behind the facing.
def wall(n,U,H,ap,m,coords):
    xs=sorted({0,U,*[i for a,b,*_ in ap for i in (a,b)]});zs=sorted({-.2,H,*[i for a,b,c,d,*_ in ap for i in (c,d)]})
    def tile(name,a,b,c,d,dep0,dep1,ma):
        v=[coords(u,t,z) for t in (dep0,dep1) for u,z in ((a,c),(b,c),(b,d),(a,d))]
        mesh(name,v,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],ma)
    for a,b in zip(xs,xs[1:]):
        for c,d in zip(zs,zs[1:]):
            if any(x<(a+b)/2<y and z<(c+d)/2<t for x,y,z,t,*_ in ap): continue
            tile(n,a,b,c,d,0,.24,base if d<=.52 else m)
    for a,b,c,d,f in ap:
        tile(n+' vitrage',a+.025,b-.025,c+.025,d-.025,.135,.16,glass)
        q=.085
        for A,B,C,D_ in [(a-q,b+q,c-q,c+.028),(a-q,b+q,d-.035,d+q),(a-q,a+.028,c,d),(b-.028,b+q,c,d)]:
            tile(n+' encadrement',A,B,C,D_,-.028,.02,f)
        tile(n+' montant',(a+b)/2-.035,(a+b)/2+.035,c,d,.06,.105,f)
p1=[(1.05,2.36,4.59,6.12,frame),(4.55,5.9,4.59,6.12,frame),(1.05,2.32,2.60,3.98,frame),(4.58,5.88,2.60,3.98,frame),(1.23,1.98,.49,1.53,frame),(4.48,6.03,.04,1.94,light)]
p3=[(.65,1.79,4.52,6.20,light),(.79,1.67,2.8,4.14,light),(5.27,6.95,2.8,4.14,frame)]
p2=[(2.42,3.55,4.47,5.97,light),(1.77,2.62,.65,1.87,frame)]
wall('Pignon rue',D,E,p1,white,lambda u,t,z:(L-t,u,z))
wall('Jardin',L,E,p3,white,lambda u,t,z:(u,t,z))
wall('Rue montante',L,E,p2,side,lambda u,t,z:(u,D-t,z))
wall('Retour peu documenté',D,E,[],side,lambda u,t,z:(t,u,z))
for x in (0,L):
    q=.18 if x==0 else -.18
    mesh('Pointe de pignon',[(x,0,E),(x,D,E),(x,D/2,E+R),(x+q,0,E),(x+q,D,E),(x+q,D/2,E+R)],[(0,1,2),(5,4,3),(0,3,4,1),(1,4,5,2),(0,2,5,3)],white)
rt=.2; r=[(-rt,-rt,E),(L+rt,-rt,E),(L+rt,D/2,E+R+rt),(-rt,D/2,E+R+rt),(-rt,D+rt,E),(L+rt,D+rt,E)]
mesh('Deux pans et rives',r+[(x,y,z-.13) for x,y,z in r],[(0,1,2,3),(3,2,5,4),(9,8,7,6),(10,11,8,9),(0,6,7,1),(1,7,8,2),(2,8,11,5),(5,11,10,4),(4,10,9,3),(3,9,6,0)],roof)
bar('Descente rue',(L+.07,D+.055,.02),(L+.07,D+.055,E),.11,roof)
bar('Descente jardin',(.09,-.07,3.15),(.09,-.07,E),.095,light)
# Non-sampled neighboring geometry: explicitly stylized context, not part of the house.
box('Contexte mitoyen schématique',-4.9,0,.09,D-.4,-.17,E-.72,context)
if cycle in ('v3','v4'):
    # Adjacent background modeled at coarse scale; one tentative visible flue.
    prism('Souche visible côté jardin — attribution provisoire',[(7.35,.8),(7.98,.8),(7.98,1.42),(7.35,1.42)],E+.06,E+1.12,gray)
    box('Chapeau de souche',7.29,8.04,.74,1.48,E+1.07,E+1.17,gray)
    box('Parvis au pignon',L,L+8,-.4,D,-.31,-.105,earth)
    box('Rebord de cour distinct',-2.7,-1.31,-2.83,-2.44,-.11,.41,context)

box('Cour',-6,13,-8,0,-.44,-.11,earth)
box('Trottoir au pignon',L,L+.85,-.8,D,-.26,-.07,earth)
mesh('Pente de rue – hypothèse',[(0,D,.92),(L,D,-.06),(L+5,D,-.14),(L+5,D+4,-.22),(0,D+4,.85)],[(0,1,4),(1,2,3,4)],street)
t=s['deck']; P=[tuple(p) for p in t['polygon']];H=t['height']
if cycle=='v4': P=[P[0],P[1],(7.05,-2.62),(8.22,-1.62),P[4]]
if cycle=='v1': P=[P[0],P[1],(8.22,-2.62),P[4]]
prism('Terrasse, platelage en bois',P,H-.29,H,beam)
for a,b in zip(P[1:-1],P[2:]):
    for z in (H+.10,H+.94):bar('Lisse bois',(a[0],a[1],z),(b[0],b[1],z),.105,wood)
    n=math.ceil(math.dist(a,b)/.19)
    for j in range(n+1):
        m=j/n; x=a[0]+m*(b[0]-a[0]);y=a[1]+m*(b[1]-a[1])
        bar('Barreau',(x,y,H+.03),(x,y,H+.94),.065,wood)
px,py=t['post'] if cycle!='v1' else (4.72,-2.42)
bar('Poteau', (px,py,-.11),(px,py,H-.24),.20,beam)
bar('Poutre', (1.19,py,H-.29),(7.20,py,H-.29),.23,beam)
for dx in (-.87,.73):bar('Renfort Y',(px,py,H-1.10),(px+dx,py,H-.32),.14,beam)
J=s['stair']; Q=J['portal_y']; a,b=J['portal_x']; opening=J['portal_width']
# Portal stays open at mouth, models no through route or rear door.
box('Palier dalle',a,b,Q,0,H-.34,H,masonry)
box('Jambage côté terrasse',b-.25,b,Q,-.06,-.11,H-.29,masonry)
box('Jambage côté escalier',a,a+.22,Q,-.08,-.11,H-.32,masonry)
box('Parapet haut continu',a,b,Q,Q+.15,H,H+1.00,masonry)
box('Parapet retour terrasse',b-.13,b,Q,Q+.38,H,H+1.00,masonry)
assert b-a-.47 >= opening
def flight(n,A,B,w,z0,z1,count,left,right,full):
    dx,dy=B[0]-A[0],B[1]-A[1]; norm=math.hypot(dx,dy); nx,ny=-dy/norm,dx/norm
    def uv(t,o):return (A[0]+dx*t+nx*o,A[1]+dy*t+ny*o)
    for k in range(count):
        d=k/count; f=(k+1)/count
        prism(n+' marche',[uv(d,-w/2),uv(f,-w/2),uv(f,w/2),uv(d,w/2)],-.105,z0+(z1-z0)*f,steps)
    for sign,material in ((-1,right),(1,left)):
        if material is None:continue
        p=[uv(0,sign*w/2),uv(1,sign*w/2),uv(1,sign*(w/2+.16)),uv(0,sign*(w/2+.16))]
        bot=[-.11]*4 if full else [z0-.18,z1-.18,z1-.18,z0-.18]
        top=[z0+.88,z1+.88,z1+.88,z0+.88]
        mesh(n+' joue',[(*q,z) for q,z in zip(p,bot)]+[(*q,z) for q,z in zip(p,top)],[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],material)
X=J['turn_x']; h=J['landing_level']; west=-2.94
if cycle=='v1':
    flight('Basse, orientation provisoire',(X,-5.22),(X,-2.57),.97,.0,h,6,masonry,gray,True)
    box('Palier de changement',west,X+.58,-2.57,-1.45,-.11,h,masonry)
    flight('Haute',(X,-1.96),(a,-1.96),.96,h,H,8,white,masonry,True)
elif cycle in ('v3','v4'):
    # Restore a turned/oblique L rather than the visually blocking side-by-side U.
    low_a,low_b=((-2.94,-4.75),(-3.06,-2.81)) if cycle=='v4' else ((-1.51,-4.88),(-2.34,-2.90))
    shift=-.73 if cycle=='v4' else 0
    flight('Basse, joue grise au sol',low_a,low_b,.95,.0,h,6,gray,masonry,True)
    prism('Palier tournant plein',[(x+shift,y) for x,y in [(-2.97,-3.18),(-1.83,-3.13),(-1.78,-1.39),(-2.92,-1.39)]],-.11,h,masonry)
    flight('Haute, baies côté maison',(-2.29+shift,-1.92),(a,-1.91),.96,h,H,8,white,masonry,True)
    box('Parapet au virage extérieur',-2.96+shift,-2.79+shift,-2.87,-1.31,h,h+.86,gray)
    box('Retour du parapet vers le linteau',a-.045,a+.105,Q,-2.37,H,H+.90,masonry)
else:
    # V2: return in side-by-side lanes. The central joining solid is single
    # (not duplicate coplanar faces); keep the access in front of the portal.
    low_y=-3.70 if cycle=='v2' else -3.28
    high_y=-2.22 if cycle=='v2' else -1.98
    foot=-.17 if cycle=='v2' else -.70
    flight('Basse, retour plausible',(foot,low_y),(X,low_y),.98,.0,h,7,gray,None,True)
    flight('Haute, prolonge le palier',(X,high_y),(a,high_y),.95,h,H,8,None,masonry,True)
    box('Palier tournant',west,X,min(low_y,high_y)-.50,max(low_y,high_y)+.49,-.11,h,masonry)
    flight('Voile médian raccordé',(foot,low_y+.48),(X,low_y+.48),.17,.01,h,1,None,masonry,True)
    # Conceal the median support underneath actual stair edges; it has no opening.
    box('Retour du parapet',west,west+.17,low_y-.64,high_y+.52,h,h+.88,masonry)
# Preset viewpoints fixed across cycles, separate from the construction.
cams_initial={
 'p1':((20.8,2.5,1.8),(L,3.55,3.53),46,(730,1050)),
 'p2':((15.8,9.45,1.9),(5.3,6.78,3.43),44,(730,1050)),
 'p3':((-3.05,-17.35,2.90),(2.70,-.30,3.68),47,(1260,670)),
 'p4':((-7.70,-7.35,1.49),(1.85,-.65,3.36),39,(735,1050)),
 'p5':((-9.35,-7.45,1.58),(.41,-1.42,3.33),40,(735,1050)),
 'plan':((2.8,-1.3,23),(2.8,-1.3,0),17,(1100,840)),
 'section':((-1.5,-17,4.0),(-1.5,-1.2,4.0),10,(1160,780)),
 'entier':((16,-20,11.0),(2.8,0.65,3.15),49,(1200,820)),
}
cams_fixed={
 'p1':((24.4,8.35,1.42),(L,3.55,3.52),36,(730,1050)),
 'p2':((11.92,10.05,1.70),(5.14,6.86,3.36),39,(730,1050)),
 'p3':((10.28,-17.35,2.38),(2.63,-.50,3.73),44,(1260,670)),
 'p4':((-4.88,-8.84,1.48),(1.63,-.65,3.54),38,(735,1050)),
 'p5':((-9.35,-8.22,1.52),(.01,-1.34,3.77),36,(735,1050)),
 'plan':((2.40,-.4,23),(2.4,-.4,0),17,(1100,840)),
 'section':((-1.0,-17,3.6),(-1.0,-1.2,3.6),10,(1160,780)),
 'entier':((16,-20,11.0),(2.8,0.65,3.15),49,(1200,820)),
}
cams=cams_initial.copy() if cycle=='v1' else cams_fixed.copy()
if cycle in ('v3','v4'):
    cams.update({
      'p1':((24.4,7.6,1.42),(L,3.55,3.52),42,(730,1050)),
      'p2':((11.92,10.05,1.70),(5.14,6.86,3.36),39,(730,1050)),
      'p3':((8.85,-17.35,2.38),(2.63,-.50,3.73),46,(1260,670)),
      'p4':((-4.88,-8.84,1.48),(1.63,-.65,3.54),38,(735,1050)),
      'p5':((-9.35,-8.22,1.52),(.01,-1.34,3.77),36,(735,1050))
    })
if cycle=='v4':
    cams['p3']=((9.10,-17.35,2.38),(2.63,-.50,3.54),39,(1260,670))
scene=bpy.context.scene
scene.render.engine='BLENDER_WORKBENCH'
sh=scene.display.shading;sh.light='STUDIO';sh.color_type='MATERIAL';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';scene.world.color=(.20,.24,.31)
scene.render.image_settings.file_format='PNG'
cam_data=bpy.data.cameras.new('Vue');cam=bpy.data.objects.new('Vue',cam_data);bpy.context.collection.objects.link(cam);scene.camera=cam
for name,(pos,target,scale,res) in cams.items():
    cut=[]
    if name=='section' and cycle in ('v3','v4'):
        # Longitudinal section y=-2.39. Cut the render copy only; the glTF
        # and all other images use the uncut reference scene.
        for ob in list(scene.objects):
            if ob.type!='MESH': continue
            dup=ob.copy();dup.data=ob.data.copy();bpy.context.collection.objects.link(dup);ob.hide_render=True
            bm=bmesh.new();bm.from_mesh(dup.data)
            inv=dup.matrix_world.inverted()
            plane_co=inv@Vector((0,-2.39,0))
            plane_no=dup.matrix_world.to_3x3().transposed()@Vector((0,1,0))
            ret=bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.0001,plane_co=plane_co,plane_no=plane_no,clear_inner=True)
            edges=[e for e in ret['geom_cut'] if isinstance(e,bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
            if edges: bmesh.ops.holes_fill(bm,edges=edges,sides=0)
            bm.to_mesh(dup.data);bm.free();cut.append((ob,dup))
    cam.location=pos;cam.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
    cam_data.type='ORTHO' if name in ('plan','section') else 'PERSP'
    cam_data.lens=scale;cam_data.ortho_scale=scale
    scene.render.resolution_x,scene.render.resolution_y=res;scene.render.resolution_percentage=100
    scene.render.filepath=str(out/(name+'.png'));bpy.ops.render.render(write_still=True)
    for ob,dup in cut:
        ob.hide_render=False;bpy.data.objects.remove(dup,do_unlink=True)
bpy.ops.object.select_all(action='DESELECT')
for ob in scene.objects:
    if ob.type=='MESH': ob.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(out/'maison.glb'),export_format='GLB',use_selection=True)
