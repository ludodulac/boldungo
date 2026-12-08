"""Public building sections to editable Blender objects. Blender 4.x background."""
import bpy, json, math, sys
from pathlib import Path
from mathutils import Vector, Matrix
folder=Path(sys.argv[sys.argv.index('--')+1]).resolve(); key=sys.argv[sys.argv.index('--')+2]
A=json.loads((folder/f'{key}.json').read_text())
S=10
M={}
C={
 'stone':(.57,.53,.51),'rose':(.56,.36,.33),'glass':(.11,.18,.27),'wood':(.19,.105,.07),
 'mortar':(.74,.67,.59),'dark_stone':(.28,.29,.28),'iron':(.105,.12,.12),
 'grey':(.44,.49,.53),'unknown':(.38,.47,.49),'ground':(.27,.29,.32),'gold':(.52,.39,.19)}
def world(p): return (S*p[0],-S*p[1],S*p[2])
def material(m):
 if m not in M:
  M[m]=bpy.data.materials.new(m);M[m].diffuse_color=(*C[m],1)
 return M[m]
def setup():
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 for c in list(bpy.data.collections): bpy.data.collections.remove(c)
 for l in ['Façade et murs','Baies et retraits','Ouvrages et appuis','Limites inconnues','Appareils et sol']:
  c=bpy.data.collections.new(l);bpy.context.scene.collection.children.link(c)
def mesh(name,v,f,mat,coll,status):
 me=bpy.data.meshes.new(name);me.from_pydata([world(a) for a in v],[],f);me.update()
 obj=bpy.data.objects.new(name,me);bpy.data.collections[coll].objects.link(obj)
 obj.data.materials.append(material(mat));obj['provenance']=status;obj['unit']='relative facade-width'
 return obj
def prism(name,xz,y0,y1,mat='stone',collection='Façade et murs',status='deduced'):
 if y1<=y0: return
 N=len(xz);v=[(x,y,z) for y in [y0,y1] for x,z in xz]
 f=[tuple(reversed(range(N))),tuple(range(N,2*N))]
 f += [(i,(i+1)%N,(i+1)%N+N,i+N) for i in range(N)]
 return mesh(name,v,f,mat,collection,status)
def block(name,x0,x1,y0,y1,z0,z1,mat='stone',coll='Façade et murs',status='deduced'):
 if x1-x0<=1e-6 or y1-y0<=1e-6 or z1-z0<=1e-6:return
 return prism(name,[(x0,z0),(x1,z0),(x1,z1),(x0,z1)],y0,y1,mat,coll,status)
def cyl(name,x,y,z0,z1,r,m,status='deduced'):
 if z1<=z0:return
 n=20
 pts=[(x+r*math.cos(2*math.pi*i/n),y+r*math.sin(2*math.pi*i/n),z) for z in [z0,z1] for i in range(n)]
 return mesh(name,pts,[tuple(reversed(range(n))),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)],m,'Ouvrages et appuis',status)
def frame(i,q,face=0,m='glass',margin=.003):
 x,X,z,Z=q
 t=margin; w=X-x
 if w<2*t: return
 c='Baies et retraits'
 for name,e in [('jambage G',(x-t,x+t,z-t,Z+t)),('jambage D',(X-t,X+t,z-t,Z+t)),
                ('linteau',(x,X,Z-t,Z+t)),('appui',(x-t,X+t,z-t,z+t))]:
  block(f'{i} · {name}',e[0],e[1],face-.015,face+.002,e[2],e[3],'mortar',c,'deduced')
 block(f'{i} · panneau',x,X,face-.023,face-.021,z,Z,m,c,'deduced')
 if m=='glass':
  for dv in (1/3,2/3):block(f'{i} · montant',x+w*dv-.0009,x+w*dv+.0009,face-.020,face-.017,z,Z,'mortar',c,'assumed')
  for dh in (1/4,2/4,3/4):block(f'{i} · traverse',x,X,face-.020,face-.017,z+(Z-z)*dh-.001,z+(Z-z)*dh+.001,'mortar',c,'assumed')
def wall_rects(holes,L,R,H,B=-.012,y0=-.032,y1=0):
 # Horizontal intervals may overlap without duplicating wall material.
 z=sorted(set([B,H]+[max(B,min(H,t)) for q in holes for t in q[2:]]))
 for k,(b,t) in enumerate(zip(z,z[1:])):
  x=L
  for l,r,s,u in sorted(holes):
   if s<(b+t)*.5<u and r>x:
    block(f'Trame {k} · trumeau',x,min(l,R),y0,y1,b,t)
    x=max(x,r)
  block(f'Trame {k} · trumeau terminal',x,R,y0,y1,b,t)
def steps(name,l,r,yfront,z0,z1,count,d,mat='dark_stone'):
 dz=(z1-z0)/count
 for k in range(count):
  off=(count-1-k)*d/count
  block(f'{name} · marche {k+1}',l-off*.29,r+off*.29,yfront-d,yfront+off,z0+k*dz,z0+(k+1)*dz,mat,'Ouvrages et appuis','assumed')
def castle(active,corrected=False):
 h=A['height']
 left,right=-.025,1.025
 z=min(p[2] for p in A['deck_refs'])-(.029 if corrected else .019)
 holes=A['openings']+A['portals']+[A['bay_opening']]
 wall_rects(holes,left,right,h)
 for i,q in enumerate(A['openings']+[A['bay_opening']]):frame(f'Croisée {i+1}',q)
 frame('Porte principale',A['portals'][0],m='wood',margin=.006)
 for lev in [h-.006,h-.012,.16,.315]:
  block('Corniche / bandeau',left,right,-.010,.007,lev,lev+.005,'grey','Façade et murs','deduced')
 block('Soubassement',left,right,-.013,.003,-.012,.013,'grey')
 q0,q1=A['deck_refs']; l=q0[0]-.008;r=q1[0]+.009
 ext=A['deck_depth'] if active else .012
 yt=A['column_depth'] if active else .010
 floor=.013
 steps('Approche du portail',l-.014,r+.014,ext,0,floor,5,.035 if active else .006)
 block('Palier du portail',l-.014,r+.014,-.008,ext,floor-.006,floor,'dark_stone','Ouvrages et appuis')
 block('Dalle du balcon',l,r,-.009,ext+ .005,z-.005,z+.004,'rose','Ouvrages et appuis')
 block('Balcon · main courante',l,r,ext-.002,ext+.002,z+.024,z+.029,'rose','Ouvrages et appuis')
 block('Balcon · soubassement garde-corps',l,r,ext-.003,ext+.003,z+.001,z+.008,'rose','Ouvrages et appuis')
 for k in range(17):
  cyl('Balcon · balustre frontal',l+(r-l)*k/16,ext,z+.006,z+.024,.0019,'mortar','assumed')
 for c in A['column_refs']:
  for y in ([yt,.019] if active else [yt]):
   cyl('Portique · colonne',c[0],y,floor,z-.004,.008,'rose')
   cyl('Chapiteau',c[0],y,z-.009,z-.004,.010,'gold','assumed')
   block('Socle de colonne',c[0]-.011,c[0]+.011,y-.011,y+.011,floor,floor+.008,'rose','Ouvrages et appuis')
 for x in [l,r]:
  block('Balcon · main courante retour',x-.002,x+.002,0,ext,z+.024,z+.029,'rose','Ouvrages et appuis')
  for k in range(1,5):
   cyl('Balcon · balustre du retour',x,ext*k/5,z+.004,z+.024,.0017,'mortar','assumed')
 # Decorative volumes identified but not photogrammetrically recovered.
 c=sum(q[0] for q in A['deck_refs'])/2
 if not corrected:
  block('Couronnement du portail · emprise',c-.045,c+.045,0,.008,.252,.289,'gold','Ouvrages et appuis','assumed')
 # Visible façade missing tower survey, side and rear are deliberately not invented.
 for x in [left,right]:
  block('Tranche de contexte hypothétique',x-.008,x+.008,-.11,-.032,-.012,h,'unknown','Limites inconnues','assumed')
def herz(active,corrected=False):
 h=A['height']; low=-.012
 start=-.048; R=1.09
 opening=A['arches']
 base=-.028
 def curve(t,l,r,s,T):
  return (l+(r-l)*(.5-.5*math.cos(t)),s+(T-s)*math.sin(t))
 for i,(l,r,b,s,T) in enumerate(opening):
  # Solid cheek at each edge, and masonry between round arch and cornice.
  left=start if i==0 else opening[i-1][1]
  block(f'Trumeau {i+1}',left,l,base,0,low,h)
  block(f'Socle sous porche {i+1}',l,r,base,0,low,b)
  for k in range(18):
   p=curve(k*math.pi/18,l,r,s,T);q=curve((k+1)*math.pi/18,l,r,s,T)
   prism(f'Claveau supérieur {i+1}.{k+1}',[p,q,(q[0],h),(p[0],h)],base,0)
  d=A['depths'][i] if active else -.012
  N=4 if i==1 else 2
  for k in range(N):
   # Progressively smaller rings, each further recessed. Depth interval is not a room survey.
   f=(0.008+k*.0035); exp=.022-k*.003
   yy=(.010+k*d/N) if active else (.011-k*.003)
   y0=yy-.005 if not active else (yy + d/N)
   for j in range(18):
    a=j*math.pi/18; e=(j+1)*math.pi/18
    poly=[curve(a,l-exp,r+exp,s,T+exp),
          curve(e,l-exp,r+exp,s,T+exp),
          curve(e,l+f,r-f,s,T-f),
          curve(a,l+f,r-f,s,T-f)]
    prism(f'Archivolte {i+1}.{k+1}.{j+1}',poly,y0,yy,'rose','Baies et retraits')
   for x in [l,r]:
    cyl(f'Colonnette {i+1}.{k+1}',x+np.sign((l+r)*.5-x)*f,yy,b,s,.008-k*.0007,'rose')
  backy=d
  # The rear leaf stays editable separately from unobserved porch interior.
  bulge=min(.046,(T-s)*.4)
  xx=l+.017; XX=r-.017
  poly=[(xx,b),(XX,b)]+[curve(t,xx,XX,s, s+bulge) for t in reversed([j*math.pi/16 for j in range(17)])]
  prism(f'Vantail au fond {i+1}',poly,backy-.003,backy,'glass','Baies et retraits','deduced')
  if corrected:
   # The opening at the wall face is not the shape of the door at the back.
   ql,qr,qb,qt=A['leaf_refs'][i]; qq=(qt-qb)*.14; qtop=min(s+bulge,qt+qq)
   if qtop<=qt: qtop=qt+.008
   span=qr-ql
   # rear wall around both jambs; it never replaces the volume in front of it.
   block(f'Fond · trumeau G {i+1}',l-.015,ql,d-.009,d-.001,b-.008,T+exp,'dark_stone','Baies et retraits','assumed')
   block(f'Fond · trumeau D {i+1}',qr,r+.015,d-.009,d-.001,b-.008,T+exp,'dark_stone','Baies et retraits','assumed')
   block(f'Fond · tympan maçonné {i+1}',ql,qr,d-.010,d-.001,qt,T+exp,'dark_stone','Baies et retraits','deduced')
   # Replace the approximate leaf but keep it independently movable.
   obj=bpy.data.objects.get(f'Vantail au fond {i+1}')
   bpy.data.objects.remove(obj,do_unlink=True)
   block(f'Vantail G {i+1}',ql,(ql+qr)/2-.001,d-.009,d-.002,qb,qt,'glass','Baies et retraits','deduced')
   block(f'Vantail D {i+1}',(ql+qr)/2+.001,qr,d-.009,d-.002,qb,qt,'glass','Baies et retraits','deduced')
   rise=qb-b
   if rise>0:
    count=max(1,min(4,math.ceil(rise/.014)))
    begin=.12*d; end=.83*d
    run=(begin-end)/count
    for j in range(count):
     block(f'Emmarchement intérieur {i+1}.{j+1}', l+.014,r-.014, begin-(j+1)*run,begin-j*run,
           b-.006,b+(j+1)*rise/count,'grey','Baies et retraits','assumed')
    block(f'Palier intérieur {i+1}',l+.014,r-.014,d,end,b-.006,qb,'grey','Baies et retraits','assumed')
   if i==1:
    for j in range(3):
     o=ql+span*(.12+j*.28); p=o+span*.19
     fan=[(o,qt+.009),(p,qt+.009)]+[curve(t,o,p,qt+.025,qtop+.026) for t in reversed([n*math.pi/12 for n in range(13)])]
     prism(f'Tympan · jour {j+1}',fan,d-.004,d+.002,'glass','Baies et retraits','assumed')
  if active:
   for x in [l,r]:
    block(f'Joue intérieure {i+1}',x-.007,x+.007,backy,0,b,s,'dark_stone','Baies et retraits','assumed')
   block(f'Seuil dans la profondeur {i+1}',l,r,backy,.008,b-.007,b,'grey','Baies et retraits','deduced')
  steps(f'Emmarchement {i+1}',l,r,.042 if active else .012,-.004,b,4,.065 if active else .014)
 block('Trumeau terminal',opening[-1][1],R,base,0,low,h)
 block('Bandeau sous haute maçonnerie',start,R,base,.006,h-.011,h-.004,'dark_stone')
 for j,(l,r,b,T) in enumerate(A['upper']):
  for k in range(4):
   xx=l+(r-l)*k/4+.004; XX=l+(r-l)*(k+1)/4-.004
   if XX-xx>0:
    arc=[(xx,b),(XX,b)]+[curve(t,xx,XX,T-.018,T) for t in reversed([n*math.pi/12 for n in range(13)])]
    prism(f'Arcade haute · lecture indicative {j+1}.{k+1}',arc,.001,.005,'dark_stone','Limites inconnues','assumed')
 # Do not carry the roof or the return behind a gate: evidence is frontal.
 block('Tranche latérale inconnue',start-.025,start,-.060,-.004,low,h,'unknown','Limites inconnues','assumed')
def camera(name,C,axes=None,target=None,K=None,reso=(760,507)):
 ca=bpy.data.cameras.new(name); ob=bpy.data.objects.new(name,ca)
 bpy.data.collections['Appareils et sol'].objects.link(ob);ob.location=world(C)
 if axes:
  rr,down,fw=axes
  axis=lambda v:Vector((v[0],-v[1],v[2]))
  ob.rotation_euler=Matrix((axis(rr),-axis(down),-axis(fw))).transposed().to_euler()
 else: ob.rotation_euler=(Vector(world(target))-ob.location).to_track_quat('-Z','Y').to_euler()
 if K:
  w,h=reso;ca.sensor_fit='HORIZONTAL';ca.sensor_width=32;ca.lens=32*K[0][0]/w
  ca.shift_x=(w/2-K[0][2])/w;ca.shift_y=(K[1][2]-h/2)/w
 else: ca.lens=42
 ca.clip_start=.01;ca.clip_end=500
 return ob
import numpy as np
for variant,active in [('flat',False),('joined',True),('refined',True)]:
 setup()
 (castle if key=='entry' else herz)(active,variant=='refined')
 sc=bpy.context.scene;sc.render.engine='BLENDER_WORKBENCH'
 d=sc.display.shading;d.light='STUDIO';d.color_type='MATERIAL';d.show_shadows=True
 d.show_cavity=True; d.cavity_type='BOTH'; d.curvature_ridge_factor=1.1;d.curvature_valley_factor=.8
 d.background_type='WORLD';sc.world.color=(.09,.105,.13)
 sc.render.resolution_x=760;sc.render.resolution_y=507;sc.render.resolution_percentage=100
 sc.render.image_settings.file_format='JPEG'
 # Extended ground indicates variable site datum, not a reconstruction of terrain.
 block('Sol neutre (supposé)',-.4,1.4,-.23,.56,-.027,-.015,'ground','Appareils et sol','assumed')
 def render(cam,slug):
  sc.camera=cam;sc.render.filepath=str(folder/f'{key}-{variant}-{slug}.jpg')
  bpy.ops.render.render(write_still=True)
 hold=next(c for c in A['camera'] if c['id']==4)
 holdcam=camera('EPFL 0004 · réservée',hold['center'],[hold[k] for k in ('right','down','forward')],K=hold['K'])
 render(holdcam,'held')
 ortho=camera('Inspection · perspective',(-.22,1.12,.64),target=(.5,0,.21))
 render(ortho,'oblique')
 if variant=='refined':
  reserve=next(c for c in A['camera'] if c['id']==(3 if key=='entry' else 5))
  cam2=camera('EPFL · seconde caméra de contrôle',reserve['center'],[reserve[k] for k in ('right','down','forward')],K=reserve['K'])
  render(cam2,'check')
  plan=camera('Inspection · plan',(.5,.015,1.58),target=(.5,.015,0))
  plan.data.type='ORTHO';plan.data.ortho_scale=12.4
  render(plan,'plan')
 if active:
  hi=camera('Inspection · plan oblique',(.53,.86,.92),target=(.5,0,.21))
  render(hi,'high')
  sc.camera=ortho
  sc['scene_scope']='surveyed facade, not full building; dimensions relative'
  sc['mesh_count']=sum(o.type=='MESH' for o in sc.objects)
  bpy.ops.wm.save_as_mainfile(filepath=str(folder/f'{key}-{variant}.blend'),compress=True)
