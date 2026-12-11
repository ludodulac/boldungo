"""One shared photo framing, with marked feature groups held out from view composition."""
import json
from pathlib import Path
import sys
import numpy as np
from scipy.optimize import least_squares
from assisted import X,Y,RIDGE,RIDGE_Z,UP

def camera_matrix(position,aim):
    direction=np.subtract(aim,position)
    direction/=np.linalg.norm(direction)
    horizontal=np.cross(direction,(0,0,1.))
    horizontal/=np.linalg.norm(horizontal)
    return np.stack((horizontal,np.cross(horizontal,direction),direction))

def frame(points,values):
    x,y,z,a,b,c,f=values
    q=(np.array(points)-[x,y,z])@camera_matrix((x,y,z),(a,b,c)).T
    return q[:,:2]*(f/q[:,2:]) * [1,-1] + [264,211]

def solve():
    # The designer model guides alignment; this is not a camera validation.
    north_y=Y(379)
    north_edge=Y(355)
    top=RIDGE_Z-.22*abs(north_y-RIDGE)-.12
    eave=RIDGE_Z-.22*abs(north_edge-RIDGE)
    correspondences={
       'left_column':([(X(487),north_y,UP),(X(487),north_y,top)],[(196,237),(196,160)]),
       'right_column':([(X(332),north_y,UP),(X(332),north_y,top)],[(269,241),(269,153)]),
       'roof_before_held':([(X(300),north_edge,eave),(X(300),RIDGE,RIDGE_Z)],[(277,139),(360,119)]),
    }
    fit=[v for k,v in correspondences.items() if k!='roof_before_held']
    # Ridge group is untouched by optimization. Use separated return
    # through the other depth plane rather than forcing held measurements.
    fit.append(([(X(626),Y(372),UP),(X(626),Y(372),2.06)],[(137,230),(135,158)]))
    xyz=np.concatenate([p[0] for p in fit]);pixels=np.concatenate([p[1] for p in fit])
    limits=([-43,13,1.1,-13,-4,.3,390],[-13,39,4.0,-6,4,3.8,1000])
    guess=[-22,23,2.1,-9,1.5,2.1,640]
    r=least_squares(lambda p:(frame(xyz,p)-pixels).ravel(),guess,
                    bounds=limits,max_nfev=250,loss='soft_l1',f_scale=3.)
    pose=r.x.tolist(); test=correspondences['roof_before_held']
    fit_rms=float(np.linalg.norm(frame(xyz,pose)-pixels)/len(xyz)**.5)
    held_errors=np.linalg.norm(frame(test[0],pose)-test[1],axis=1).tolist()
    return dict(view=[pose[:3],pose[3:6],pose[6],528,422],fit_rms_px=fit_rms,
                held_roof_error_px=held_errors,status='framing only',
                fit_plane='carport frontage nearly coplanar')

if __name__=='__main__':Path(sys.argv[1]).write_text(json.dumps(solve(),indent=2)+'\n')
