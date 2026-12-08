"""Semantic, editable public sections; image marks were selected on the training views only."""
import json
from pathlib import Path
import cv2,numpy as np
from fit import PATHS,gather,ray,project,make_pair
def rects():
 # Each opening is bottom left, bottom right, top-equivalent left point on the visible cut line.
 # In partially cropped upper levels, an assumed shared upper alignment is used.
 return {
 'entry':[(0,[[(56,389),(110,390),(64,299)],[(225,389),(267,388),(230,306)],[(536,385),(559,386),(534,319)],[(633,385),(658,385),(631,320)],[(73,202),(122,205),(81,120)],[(229,225),(273,227),(235,148)],[(528,255),(552,257),(524,191)],[(626,271),(649,274),(625,214)],[(81,51),(123,53),(83,3)],[(234,83),(273,94),(238,12)],[(526,145),(548,152),(525,88)],[(617,171),(643,175),(617,122)]]),
          (7,[[(121,406),(143,406),(124,340)],[(215,403),(243,403),(220,330)],[(509,402),(560,401),(509,311)],[(701,404),(751,401),(696,301)],[(129,285),(153,287),(130,222)],[(221,276),(249,279),(225,198)],[(515,226),(564,220),(514,138)],[(677,205),(729,198),(676,119)],[(134,191),(155,189),(134,143)],[(220,157),(248,153),(220,88)],[(502,86),(550,73),(501,14)],[(652,25),(710,12),(651,-52)]])],
 'herz':[]}
def derive(label,outdir):
 views,rr,o,E=gather(label)
 n=E[:,1]
 def U(i,px,off=0): return (ray(views[i],px,o+off*n,n)-o)@E
 def de(i,xy,ref): return list(map(float,U(i,xy,ref)))
 if label=='entry':
  mate={(0,1),(7,8)}; boxrefs={7:{"deck":[[360,267,416,276],[451,260,478,271]],"column":[[448,321,455,401],[345,330,355,399]]}}
  start,crown=0,7
  p0=U(7,(105,426)); p1=U(0,(671,410))
  z0=np.median([U(0,(171,435))[2], U(0,(557,413))[2],U(7,(136,431))[2]])
  z1=np.median([U(7,(331,46))[2], U(0,(494,18))[2], U(0,(626,76))[2]])
  # Depth estimated from marked samples only. Provisional alternative is zero-depth flat façade.
  ground_extra=.025*(p1[0]-p0[0])
 else:
  mate={(2,3),(6,7)}; boxrefs={2:{"left_door":[[207,215,288,329]]},6:{"center_door":[[315,274,381,372]],"right_door":[[587,315,620,382]]}}
  start,crown=6,0
  p0=U(0,(244,420)); p1=U(6,(696,391))
  z0=np.median([U(0,(483,420))[2],U(6,(352,449))[2],U(6,(561,432))[2]])
  z1=np.median([U(6,(605,38))[2],U(0,(663,34))[2]])
  ground_extra=.015*(p1[0]-p0[0])
 width=p1[0]-p0[0]
 if width<=0 or z1<=z0: raise ValueError(f'not a facade {label}')
 D={}
 for i,j in sorted(mate):
  v=make_pair(views[i],views[j],'guarded',3,192)
  px,_=project(views[i][-1],v[0])
  for key,boxes in boxrefs.get(i,{}).items():
   m=np.zeros(len(v[0]),bool)
   for x,y,X,Y in boxes: m|=((px[:,0]>=x)&(px[:,0]<=X)&(px[:,1]>=y)&(px[:,1]<=Y))
   pr=(v[0][m]-o)@n/width
   if len(pr)>5: D[key]={'n':len(pr),'q25_q50_q75':list(np.quantile(pr,[.25,.5,.75]))}
 print(label,'walls',list(p0),list(p1),z0,z1,'depth',D)
 # dimensions in facade-width units, front wall at y=0, positive outward, z=0 ground.
 T=lambda value: [(value[0]-p0[0])/width,value[1]/width,(value[2]-z0)/width]
 uv=lambda i,xy,y=0:T(U(i,xy,y*width))
 A={}
 def box(i,pts):
  v=np.array([uv(i,p) for p in pts])
  return [v[0,0],v[1,0],float(np.median(v[:2,2])),v[2,2]]
 A['height']=(z1-z0)/width
 A['detE']=float(np.linalg.det(E))
 A['width']=width
 A['depth_candidates']=D
 A['models']={}
 A['primary_planes']={str(k):v[2] for k,v in rr.items()}
 plane_pair=[v[1] for v in rr.values() if v[2].get('count',0)>100 and v[2]['ratio_train']>.65]
 A['angle_primary_deg']=float(np.degrees(np.arccos(np.clip(plane_pair[0]@plane_pair[-1],-1,1))))
 near=lambda k,default,lo,hi: float(np.clip(D[k]['q25_q50_q75'][1] if k in D else default,lo,hi))
 if label=='entry':
  # The wider view sees the right side, the diametrically opposed view the left side.
  left_arm=[]
  for i,rs in rects()[label]:
   for src in rs:
    b=box(i,src)
    if (i==7 and (b[0]+b[1])/2<.41) or (i==0 and (b[0]+b[1])/2>.58):
     left_arm.append(b)
  # Also keep the two windows immediately next to the central bay.
  for src in [[(219,386),(268,387),(230,308)],[(442,386),(474,388),(441,314)],[(229,226),(276,227),(232,151)],[(432,244),(470,250),(432,171)],[(235,83),(275,95),(237,6)],[(433,128),(467,138),(433,59)]]:
   left_arm.append(box(0,src))
  A['openings']=left_arm
  A['portals']=[box(0,[(344,408),(419,405),(347,304)])]
  # Close-ups of the two ends of the FRONT balcony rail. Side returns are different landmarks.
  pairs=[[(345,221.5),(331,242.5)],[(450,232.5),(440.5,224.5)]]
  P0,P7=views[0][-1],views[7][-1]
  L=np.array(pairs)
  joint4=cv2.triangulatePoints(P0,P7,L[:,0,:].T,L[:,1,:].T).T
  js=joint4[:,:3]/joint4[:,3:4]
  reproj=[float(np.linalg.norm(project(P,js)[0]-L[:,i,:],axis=1).max()) for i,P in enumerate([P0,P7])]
  if max(reproj)>3: raise ValueError(f'Balcony corner pair inconsistent {reproj}')
  A['deck_refs']=[T((p-o)@E) for p in js]
  A['corner_training_max_px']=max(reproj)
  A['deck_depth']=float(np.median(np.asarray(A['deck_refs'])[:,1]))
  A['column_depth']=A['deck_depth']-.007
  A['column_refs']=[uv(7,p,A['column_depth']) for p in [(337,426),(446,425)]]
  A['bay_opening']=box(0,[(341,225),(381,224),(340,175)])
  A['terrace_columns']=4
  A['variants']={'flat':0.,'joined':1.}
  A['return_x']=1.
  A['roof_overhang']=.014
  A['crest_ref']=uv(7,(416,123))
 else:
  # Lower corners, spring point, and apex of three visible portal stones.
  A['arches']=[]
  for i,l,r,s,t in [(2,(169,421),(419,407),(158,158),(287,41)),
                   (6,(229,398),(478,398),(228,248),(365,129)),
                   (6,(556,406),(716,411),(550,278),(631,203))]:
   # Project roots and arch landmarks onto the facade plane, not the recessed leaves.
   l,r,s,t=map(lambda p:uv(i,p),(l,r,s,t))
   A['arches'].append([l[0],r[0],float(np.mean([l[2],r[2]])),s[2],t[2]])
  A['depths']=[near('left_door',-.041,-.17,-.018),near('center_door',-.018,-.10,-.014),near('right_door',-.034,-.17,-.015)]
  A['leaf_refs']=[]
  for i,d,p in zip([2,6,6],A['depths'],[[(196,355),(300,353),(197,194)],[(298,395),(400,395),(299,263)],[(580,388),(641,393),(577,310)]]):
   a,b,c=[uv(i,point,d) for point in p]
   A['leaf_refs'].append([a[0],b[0],(a[2]+b[2])/2,c[2]])
  A['upper']= [box(6,[(572,110),(671,121),(574,51)]),box(6,[(27,59),(137,68),(28,5)])]
  A['variants']={'flat':0.,'joined':1.}
 A['camera']= []
 for i,(_,img,K,R,C,P) in enumerate(views):
  if i not in (0,2,3,4,5,6,7):continue
  Cn=T((C-o)@E); w=img.shape[1]; h=img.shape[0]
  A['camera'].append({'id':i,'center':Cn,'right':list(R[0]@E),'down':list(R[1]@E),'forward':list(R[2]@E),
                      'K':K.tolist(),'res':[w,h]})
 A['support_plane_merged']=rr['decision'][2]['merged']
 A['extent_upper_untested']=True
 outdir.mkdir(parents=True,exist_ok=True)
 (outdir/f'{label}.json').write_text(json.dumps(A,indent=2))
 for i in [0,2,3,4,5,6,7]:
  cv2.imwrite(str(outdir/f'{label}-photo{i}.jpg'),views[i][1])
if __name__=='__main__':
 for label in PATHS: derive(label,Path('out'))
