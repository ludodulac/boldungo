"""Local camera-only P2 experiment. Paving footprint and opening geometry remain frozen."""
import json
import sys
import numpy as np
from scipy.optimize import least_squares
from brickhouse.vision.frozen_camera import CameraPose, look_at, error_summary

def run(end, xc):
    size=(495,1100)
    base=look_at((11.92,10.05,1.70),(5.14,6.86,3.36),39*495/36,size)
    # Coupled features in each opening are one group, not separate validation.
    train=[(3.55*xc,7.15,5.97),(2.42*xc,7.15,5.97),(3.55*xc,7.15,4.47),(2.42*xc,7.15,4.47),
           (end,7.15,-.06),(0,7.15,6.95)]
    uv=[(335,258),(376,291),(338,379),(371,404),(58,883),(436,315)]
    # Only the grid opening, absent from the objective, is used as independent check.
    held=[(2.62*xc,7.15,1.87),(1.77*xc,7.15,1.87),(2.62*xc,7.15,.65),(1.77*xc,7.15,.65)]
    huv=[(358,676),(400,682),(359,759),(398,747)]
    groups=['pavés de verre']*4
    def camera(par,focal):
        x,y,z,yaw,pitch,roll=par
        p=np.array((x,y,z))
        f=np.array([np.cos(yaw)*np.cos(pitch),np.sin(yaw)*np.cos(pitch),np.sin(pitch)])
        a=look_at(p,p+f,focal,size)
        C,S=np.cos(roll),np.sin(roll)
        return CameraPose(tuple(p),tuple(map(tuple, np.array([[C,-S,0],[S,C,0],[0,0,1]])@a.rotation_rows)),float(focal),size)
    def residual(p,f):
        q,depth=camera(p,f).project(train)
        return np.r_[((q-uv)*np.array([.5,.5,.5,.5,.55,.55])[:,None]).ravel(),np.maximum(.05-depth,0)*f]
    solutions=[]
    for f in np.linspace(300,770,20):
        fit=least_squares(residual,(11.92,10.05,1.70,-2.62,.24,0),args=(f,),
                          bounds=([end+.02,7.40,.75,-3.6,-.60,-.12],[end+17,18,3.30,-1.7,.85,.12]),
                          loss='soft_l1',f_scale=3)
        p=camera(fit.x,f)
        if min(p.project(train)[1])>0:
            solutions.append((fit.cost,p))
    p=min(solutions,key=lambda o:o[0])[1]
    return ({'old_held':error_summary(base,held,huv,groups),'new_held':error_summary(p,held,huv,groups),
             'new_training':error_summary(p,train,uv,['upper window']*4+['near foot','far eave']),
             'scope':'P2 illustrative hypothesis, 1 held opening only'},
            {'p2-old':base.serializable(),'p2-new':p.serializable()})

if __name__=='__main__':
    d=json.load(open(sys.argv[1]))
    report,poses=run(d['host_end'],d['host_length_ratio'])
    print(json.dumps(report,indent=2))
    with open(sys.argv[2],'w') as f:json.dump(poses,f)
