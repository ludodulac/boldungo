"""Section-sampling bench for LDraw 2429 / 2430, not a certified joint."""
import argparse
import json
from pathlib import Path
import numpy as np
from verify_ldraw import LDrawLibrary


def slices(part, ys, xx, zz, angle=0):
    """Parity ray in an XZ slice of triangle meshes, away from pivot and edges."""
    th=np.deg2rad(angle)
    c,s=np.cos(th),np.sin(th)
    tris=np.array(part.triangles) @ np.array([[c,0,-s],[0,1,0],[s,0,c]])
    for y in ys:
        hit=np.zeros(xx.shape,dtype=bool)
        for t in tris:
            if min(t[:,1])>=y or max(t[:,1])<=y:continue
            pts=[]
            for a,b in zip(t,np.roll(t,-1,axis=0)):
                if (a[1]>y)==(b[1]>y):continue
                pts.append(a+(b-a)*((y-a[1])/(b[1]-a[1])))
            if len(pts)!=2: continue
            (ax,_,az),(bx,_,bz)=pts
            if abs(az-bz)<1.e-10:continue
            hit ^= ((az>zz)!=(bz>zz)) & (xx < ax+(zz-az)*(bx-ax)/(bz-az))
        yield hit


def evaluate(folder):
    lib=LDrawLibrary(folder)
    p,q=(lib.load_part(k+'.dat') for k in ('2429','2430'))
    points=np.arange(-46.83,47,.75)
    xx,zz=np.meshgrid(points,points+.019)
    aperture=xx*xx+zz*zz>14*14
    ys=np.arange(.119,8.,.47)
    frozen=list(slices(p,ys,xx,zz))
    rs={}
    for degrees in (0,-60,-30,30,60,90,120,180):
        pairs=list(zip(frozen,slices(q,ys,xx,zz,degrees)))
        rs[str(degrees)]={'shared_arm_samples':int(sum(np.count_nonzero(a&b&aperture) for a,b in pairs)),
                          'moving_arm_samples':int(sum(np.count_nonzero(b&aperture) for _,b in pairs))}
    if rs['0']['shared_arm_samples']!=0 or rs['-60']['shared_arm_samples']<100:
        raise ValueError(f'hinge positive/negative controls failed: {rs}')
    return {'pivot_ldu':[0,0,0], 'excluded_radius_ldu':14,'slice_count':len(ys),'angles':rs,
            'limit':'Samples report arm intersections away from pivot. The pivot, clinch, clearance during rotation and wall load are not certified. No hinge added to sculpture.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('library',type=Path);p.add_argument('result',type=Path)
    a=p.parse_args()
    res=evaluate(a.library);a.result.write_text(json.dumps(res,indent=2));print(json.dumps(res))
