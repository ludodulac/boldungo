"""One-parameter P3 camera check. Use building vertical, test on three other held landmarks."""
import json, sys
import numpy as np
from brickhouse.vision.frozen_camera import CameraPose, error_summary

def run(data, po):
    c=CameraPose(tuple(po['center']),tuple(map(tuple,po['rotation_rows'])),
                 po['focal_px'],tuple(po['image_size']))
    def bearing(edge):
        a,b=np.array(edge,dtype=float)
        d=b-a
        return float(np.arctan2(-d[0],d[1]))
    end=data['host_end']; xc=data['host_length_ratio']
    s=data['similarity']['scale']
    x0,_,z0=data['similarity']['translation']
    x=lambda a,b,d:(x0+s*a,s*b,z0+s*d)
    # Two points on the same vertical line. Bottom silhouette is partly masked.
    q,_=c.project([(end,0,6.95),(end,0,2.50)])
    ang=bearing([(491,32),(491,180)])-bearing(q)
    C,S=np.cos(ang),np.sin(ang)
    rr=np.array([[C,-S,0],[S,C,0],[0,0,1.]])@np.array(c.rotation_rows)
    alternative=CameraPose(c.center,tuple(map(tuple,rr)),c.focal_px,c.image_size)
    held=[x(4.55,-1.94,1.85),x(4.42,-1.74,1.69),(6.95*xc,0,4.14)]
    uv=[(453,202),(399,213),(444,132)]
    keys=['deck_end','post_top','deck_window']
    a=error_summary(c,held,uv,keys)
    b=error_summary(alternative,held,uv,keys)
    return {'adjustment_deg':float(np.rad2deg(ang)),'before':a,'after':b,
            'scope':'one uncertain vertical only, fixed position/focal/geometry, preserve as candidate unless validated'}
if __name__=='__main__':
    print(json.dumps(run(json.load(open(sys.argv[1])),json.load(open(sys.argv[2]))['p3-essai']),indent=2))
