"""Exploratory post-freeze plumb-line audit on seen photos, not a held-out view."""
import math,sys,json
from pathlib import Path
import numpy as np
from brickhouse.vision.frozen_camera import CameraPose
root=Path(sys.argv[1])
r=json.loads((root/'camera.json').read_text())
obs={'P1':{'corner':-1,'edge':[[206,64],[203,316]],'frac':[.99,.53]},
     'P4':{'corner':1,'edge':[[852,235],[850,479]],'frac':[.94,.39]}}
def deg(a,b):return math.degrees(math.atan2(b[0]-a[0],b[1]-a[1]))
runs={}
for k,m in r['candidates'].items():
    bits={}
    for view,res in m.items():
        p=res['camera'];a=obs[view];sgn=a['corner']; h=r['hypotheses'][k][('left' if sgn==-1 else 'right')+'-cornice']
        points=[[*h[:2],v*h[-1]] for v in a['frac']]
        pose=CameraPose(tuple(p['center']),tuple(map(tuple,p['rotation_rows'])),p['focal_px'],tuple(p['image_size']))
        uv,_=pose.project(points)
        pred=deg(*uv.tolist())
        truth=deg(*a['edge'])
        bits[view]=dict(image_lean_deg=truth,predicted_lean_deg=pred,absolute_difference_deg=abs(pred-truth),
                        image_segment_px=a['edge'],predicted_segment_px=uv.tolist())
    runs[k]=bits
(root/'vertical_audit.json').write_text(json.dumps(runs,indent=2))
for k,vs in runs.items():
 print(k, {p:round(x['absolute_difference_deg'],2) for p,x in vs.items()})
