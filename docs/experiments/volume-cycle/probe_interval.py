"""Probe stable unlabeled depth features behind a fitted aperture; never identify a back wall by darkness."""
import argparse, importlib.util, json
from pathlib import Path
import numpy as np


def probe(module, photos, witness):
    ims=[module.image(p) for p in photos]
    anchor=np.array([witness[n] for n in module.LABELS],float)
    _, profiles=module.run(ims,anchor)
    x,y=module.observations(ims)
    # Second descriptor pass enhances the dim area, but does not fit cameras.
    clahe=module.cv.createCLAHE(clipLimit=3.,tileGridSize=(8,8))
    alt=[module.cv.cvtColor(clahe.apply(module.cv.cvtColor(i,module.cv.COLOR_RGB2GRAY)),
                             module.cv.COLOR_GRAY2RGB) for i in ims]
    xa,ya=module.observations(alt)

    # Polygon of the aperture shrunk away from frame edges and pitch-black
    # exterior shadow; using manual regions is not automatic identification.
    polys=[]
    for j in (0,1):
        right,left,foot=anchor[:3,j]
        fake_left_foot=foot+(left-right)
        p=np.array([right,left,fake_left_foot,foot])
        polys.append((p*.8+p.mean(axis=0)*.20).astype(np.float32))
    def pairs(ax,by):
        return np.array([min(module.cv.pointPolygonTest(p,tuple(q),False)
                         for p,q in zip(polys,(a,b),strict=True))>0
                    for a,b in zip(ax,by,strict=True)])
    scans=[(x,y,pairs(x,y)),(xa,ya,pairs(xa,ya))]
    clouds=[[],[]]
    angles=[]
    for report,detail in profiles:
        obj,R,t,K,lengths,side,_,_=detail
        if not report['valid_cheirality']:
            continue
        target=np.mean(obj[:3],axis=0)
        bearings=[target,target+R.T@t]
        a,b=[v/np.linalg.norm(v) for v in bearings]
        angles.append(float(np.rad2deg(np.arccos(np.clip(a@b,-1.,1.)))))
        for (x,y,inside),cloud in zip(scans,clouds,strict=True):
            if not inside.any():
                continue
            pts=module.triangulate(K,R,t,x[inside],y[inside])
            good=(pts[:,2]>0)&((pts@R.T+t)[:,2]>0)
            error=np.maximum(np.linalg.norm(module.project(K,pts)-x[inside],axis=1),
                             np.linalg.norm(module.project(K,pts,R,t)-y[inside],axis=1))
            n=obj[5]-obj[3]
            n/=np.linalg.norm(n)
            if np.dot(n,obj[2])<0:n=-n
            z=(pts-obj[2])@n/lengths[1]
            cloud.append([float(d) if ok else None for d,ok in zip(z,good&(error<2),strict=True)])
    stable=[]
    for cloud in clouds:
        for d in zip(*cloud) if cloud else ():
            vals=[x for x in d if x is not None]
            if len(vals)>=5 and min(vals)>.08:
                stable.append([round(min(vals),3),round(max(vals),3)])

    # Stable depths of unassigned features do not imply a continuous rear plane.
    return {'raw_and_CLAHE_matches_inside':[int(i.sum()) for _,_,i in scans],
            'usable_pose_trials':len(angles),'opening_bearing_angles_range_deg':[round(min(angles),2),round(max(angles),2)] if angles else [],
            'repeat_depth_ranges_relative_to_mouth_height':stable,'objects_identified':0,
            'rear_plane_confirmed':False,'exit_confirmed':False,
            'scope':'two photo trials; matches may be planters, furniture, side wall, deeper door, or reflections'}


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('p4');a.add_argument('p5');a.add_argument('local_witnesses')
    opt=a.parse_args()
    path=Path(__file__).resolve().parents[1]/'multiview-architecture/reconstruct.py'
    spec=importlib.util.spec_from_file_location('pose_pair',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    print(json.dumps(probe(m,(opt.p4,opt.p5),json.loads(Path(opt.local_witnesses).read_text())),indent=2))
