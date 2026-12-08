from pathlib import Path
import math,json
import numpy as np
from PIL import Image,ImageDraw,ImageFont
P=Path('out')
def load(label):return json.loads((P/f'{label}.json').read_text())
def project(A,idx,p):
 c=next(x for x in A['camera'] if x['id']==idx)
 q=np.asarray([c[k] for k in ('right','down','forward')])@(np.asarray(p)-c['center'])
 a=np.array(c['K'])@q
 return a[:2]/a[-1]
def controls(A,case,i):
 if case=='entry':
  return [(f'angle de balcon {j+1}',r,[r[0],.012,r[2]]) for j,r in enumerate(A['deck_refs'])]
 return [(f'bas du vantail {j+1}',[(x+X)/2,d,b],[(x+X)/2,-.012,b]) for j,((x,X,b,_),d) in enumerate(zip(A['leaf_refs'],A['depths']))]
if __name__=='__main__':
 for l,ids in [('entry',(4,3)),('herz',(4,5))]:
  A=load(l)
  for i in ids:
   print(l,i,[(n,np.round(project(A,i,f),1).tolist(),np.round(project(A,i,j),1).tolist()) for n,j,f in controls(A,l,i)])
 # Small, visual loci only; not a claim about all surfaces.
 annotations={
  ('entry',4):[(369,181),(599,178)],
  ('entry',3):[(351,195),(534,201)],
  ('herz',4):[(153,390),(494,391),None],
  ('herz',5):[(89,420),(414,417),(666,412)],
 }
 result={}
 for (l,i),truth in annotations.items():
  A=load(l); photo=Image.open(P/f'{l}-photo{i}.jpg'); draw=ImageDraw.Draw(photo)
  ds=[]
  for no,((name,j,f),uv) in enumerate(zip(controls(A,l,i),truth)):
   if uv is None:continue
   j=project(A,i,j); f=project(A,i,f)
   a=float(np.linalg.norm(f-uv));b=float(np.linalg.norm(j-uv))
   draw.line([tuple(f),uv],fill='#fa884e',width=2)
   draw.line([tuple(j),uv],fill='#8de5fa',width=2)
   for v,c in [(f,'#fa884e'),(j,'#8de5fa'),(uv,'#f9f9f9')]:
    x,y=v;draw.ellipse((x-3,y-3,x+3,y+3),outline=c,width=2)
   ds.append({'landmark':name,'flat_px':round(a,2),'joined_px':round(b,2)})
  s={'landmarks':ds,'count':len(ds),'flat_median_px':round(float(np.median([d['flat_px'] for d in ds])),2),
     'joined_median_px':round(float(np.median([d['joined_px'] for d in ds])),2)}
  result[f'{l}{i}']=s
  photo.save(P/f'{l}-control{i}.jpg',quality=92)
 (P/'controls.json').write_text(json.dumps(result,indent=2))
 print(json.dumps(result,indent=2))
