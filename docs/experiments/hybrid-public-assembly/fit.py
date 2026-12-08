from pathlib import Path
import cv2,numpy as np
import os
EPFL_ROOT=Path(os.environ.get("BOLDUNGO_EPFL_ROOT","../pose-public/data"))
from stereo import load,make_pair,project
cv2.setNumThreads(2)
PATHS={'entry':'entry/castle_entry_dense/urd','herz':'herz-combined'}
PATCH={
'entry': {0:[[155,90,201,190],[485,156,513,246],[573,332,611,394],[140,319,197,380]],
7:[[166,147,178,205],[576,126,618,207],[585,310,625,388],[168,310,200,399]], 'side':[[35,198,56,210],[71,219,94,233],[35,315,68,335]]},
'herz':{0:[[505,207,535,326],[498,49,549,92],[663,239,678,306],[504,365,539,401]],
2:[[441,200,496,285],[426,300,458,326],[430,72,499,117],[670,99,697,128]],
6:[[155,298,222,352],[502,196,540,374],[416,55,520,113]], 'side':[[169,200,234,286],[180,116,230,179],[7,273,21,353]]}
}
HORIZONTAL={'entry':(0,[(59,395),(634,389)]),'herz':(6,[(148,386),(550,398)])}
def fit(pts,cam):
 if len(pts)<15 or not np.isfinite(pts).all(): raise ValueError('Not enough finite fit support')
 rng=np.random.default_rng(42)
 rngwidth=np.median(np.linalg.norm(pts-cam,axis=1))
 tolerance=.0024*rngwidth
 best=np.zeros(len(pts),bool)
 for ix in rng.integers(len(pts),size=(230,3)):
  a,b,c=pts[ix]
  n=np.cross(b-a,c-a); ln=np.linalg.norm(n)
  if ln<1e-10: continue
  n/=ln
  good=np.abs((pts-a)@n)<tolerance
  if good.sum()>best.sum(): best=good
 if best.sum()<15: raise ValueError('Not enough fit support')
 a=pts[best].mean(0)
 n=np.linalg.svd(pts[best]-a,full_matrices=False)[2][-1]
 if np.dot(cam-a,n)<0:n=-n
 return a,n,best
def ray(ph,xy,p,n):
 _,_,K,R,C,_=ph
 ray=(np.array([*xy,1.])@np.linalg.inv(K).T)@R
 return C+ray*(np.dot(p-C,n)/np.dot(ray,n))
def choose(points,ph,region):
 uv,_=project(ph[-1],points)
 mask=np.zeros(len(points),bool)
 for x,y,X,Y in region: mask|=((uv[:,0]>x)&(uv[:,0]<X)&(uv[:,1]>y)&(uv[:,1]<Y))
 return points[mask]
def gather(label):
 views=load(EPFL_ROOT/PATHS[label],760)
 rr={}
 for i,j in ([(0,1),(7,8)] if label=='entry' else [(2,3),(6,7)]):
  depth=make_pair(views[i],views[j],'guarded',3,192)
  if depth is None: raise ValueError(f'not horizontal {label} {i}')
  for kind,region in [(i,PATCH[label][i])]+([('side',PATCH[label]['side'])] if i==(7 if label=='entry' else 2) else []):
   pts=choose(depth[0],views[i],region)
   print(label,len(depth[0]),kind,len(pts), flush=True)
   idx=np.arange(len(pts)); tr=idx%5!=0
   if len(pts)<32: continue
   p,n,m=fit(pts[tr],views[i][4]); d=np.abs((pts[~tr]-p)@n)
   base=np.linalg.norm(views[i][4]-views[j][4])
   rr[kind]=(p,n,{'source':i,'pair':j,'count':int(len(pts)),'ratio_train':float(m.mean()),'test_median_over_baseline':float(np.median(d)/base)})
 i,j=((0,7) if label=='entry' else (6,2)); p,n,_=rr[i]; f,fn,_=rr[j]
 if np.dot(n,fn)<0: fn=-fn
 angle=float(np.rad2deg(np.arccos(np.clip(n@fn,-1.,1.))))
 shift=max(abs(float((p-f)@n)),abs(float((p-f)@fn)))/min(np.linalg.norm(p-views[i][4]),np.linalg.norm(f-views[j][4]))
 agree= angle<6 and shift<.02 and min(rr[i][2]['ratio_train'],rr[j][2]['ratio_train'])>.65 and max(rr[i][2]['test_median_over_baseline'],rr[j][2]['test_median_over_baseline'])<.1
 rr['decision']=(None,None,{'merged':bool(agree),'angles_deg':angle,'lower_bound_relative_range_separation':float(shift)})
 common=(n+fn)/np.linalg.norm(n+fn) if agree else n
 origin=(p+f)/2 if agree else p
 i_h,(a,b)=HORIZONTAL[label]
 x=ray(views[i_h],b,origin,common)-ray(views[i_h],a,origin,common)
 x/=np.linalg.norm(x)
 z=np.cross(common,x); z/=np.linalg.norm(z)
 if (z@views[0][3][1])>0: z=-z
 E=np.stack((x,common,z),1)
 print(label,[r[2] for r in rr.values()],float(np.rad2deg(np.arccos(np.clip(n@fn,-1.,1.)))), 'angle_side',np.rad2deg(np.arccos(abs(common@rr['side'][1]))) if 'side' in rr else None)
 return views,rr,origin,E
if __name__=='__main__':
 for label in PATHS: gather(label)
