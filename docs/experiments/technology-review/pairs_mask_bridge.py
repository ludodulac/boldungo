"""Cross-check SAM region planarity across independent pair-model point maps.

Local only: align the mask to the same full RGB framing (no crop). Exports
aggregate diagnostics, not points, masks, normals or private identifiers.
"""
import argparse,json
from pathlib import Path
import cv2 as cv
import numpy as np


def fit(points, conf, mask, *, seed=14):
    h,w=conf.shape
    m=cv.resize(mask.astype(np.uint8),(w,h),interpolation=cv.INTER_NEAREST_EXACT)
    # Trim one pixel of boundaries to reduce mixtures introduced by nearest neighbor.
    m=cv.erode(m,np.ones((3,3),np.uint8)).astype(bool)
    uv=np.argwhere(m&np.isfinite(points).all(axis=-1)&(conf>=1.5)&(points[:,:,2]>0))
    fit=(uv//max(6,min(h,w)//10)).sum(axis=1)%2==0
    f,p=uv[fit],uv[~fit]
    if min(len(f),len(p))<60:return {'status':'insufficient','points':int(len(uv))},None
    f,p=(x[np.linspace(0,len(x)-1,min(len(x),2200)).astype(int)] for x in (f,p))
    a,b=points[f[:,0],f[:,1]],points[p[:,0],p[:,1]]
    tol=np.median(a[:,2])*.018
    g=np.random.default_rng(seed)
    best=np.zeros(len(a),bool)
    for _ in range(88):
        m,n,o=a[g.choice(len(a),3,replace=False)]
        norm=np.cross(n-m,o-m)
        c=np.linalg.norm(norm)
        if c<1e-8:continue
        ok=np.abs((a-m)@(norm/c))<=tol
        if sum(ok)>sum(best):best=ok
    if sum(best)<50:return {'status':'no_plane','points':int(len(uv))},None
    ctr=a[best].mean(axis=0)
    _,s,V=np.linalg.svd(a[best]-ctr,full_matrices=False)
    if s[1]/np.sqrt(sum(best))<tol*1.5:return {'status':'narrow','points':int(len(uv))},None
    err=abs((b-ctr)@V[-1])
    fraction=float(np.mean(err<=tol))
    return {'status':'candidate' if fraction>=.7 else 'weak',
            'fit':len(a),'held':len(b),'held_fraction':round(fraction,3)},V[-1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dust',required=True,type=Path)
    p.add_argument('--mast',required=True,type=Path)
    p.add_argument('--sam',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    z=[np.load(a.dust),np.load(a.mast)]
    masks=np.load(a.sam)['masks']
    rows=[]
    for i,mask in enumerate(masks[:5],1):
        outcomes=[fit(n['xyz_a'],n['conf_a'],mask) for n in z]
        row={'rank':i,'dust':outcomes[0][0],'mast':outcomes[1][0]}
        if all(r[0]['status']=='candidate' for r in outcomes):
            camera=[]
            for n,r in zip(z,outcomes):
                R=n['projection_a']
                if R.shape==(3,3):camera.append(R@r[1])
            if len(camera)==2:
                row['unoriented_angle_deg']=round(float(np.degrees(np.arccos(
                    np.clip(abs(np.dot(*camera)),0,1)))),2)
        rows.append(row)
    a.output.write_text(json.dumps({'scope':'deformed image points are not independent sensors; plane and angle are approximate',
                                     'regions':rows},indent=2)+'\n')

if __name__=='__main__':main()
