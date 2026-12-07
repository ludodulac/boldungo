"""Fit P1/P3 against a frozen assembled scene, not its annex geometry.
PYTHONPATH=backend python body_pose.py integration.json local_photos out
"""
import cv2 as cv
import json
import math
from scipy.optimize import least_squares
import numpy as np
from pathlib import Path
import sys
from brickhouse.vision.frozen_camera import CameraPose,error_summary,fit_camera_profile,look_at

audit,img,out=map(Path,sys.argv[1:]); out.mkdir(parents=True,exist_ok=True)
data=json.loads(audit.read_text())
end=data['host_end']; xc=data['host_length_ratio']
s=data['similarity']['scale']; x0,_,z0=data['similarity']['translation']
xx=lambda x,y,z:(x0+x*s,y*s,z0+z*s)
h1=6.95
def facewindow(x,a,b,c,d):
    return [(x,a,d),(x,b,d),(x,a,c),(x,b,c)]
def gardenwindow(a,b,c,d):
    return [(a*xc,-.02,d),(b*xc,-.02,d),(a*xc,-.02,c),(b*xc,-.02,c)]
p1name=['window_left_top']*4+['window_right_top']*4+['roof']*3
p1xyz=facewindow(end,1.05,2.36,4.59,6.12)+facewindow(end,4.55,5.9,4.59,6.12)+[(end+.2*xc,-.2,h1),(end+.2*xc,3.575,7.78),(end+.2*xc,7.35,h1)]
p1uv=[(104,393),(166,391),(98,471),(162,467),(308,381),(375,374),(305,462),(371,453),
      (16,377),(228,312),(468,340)]
p1split=facewindow(end,1.05,2.32,2.60,3.98)+facewindow(end,4.48,6.03,.04,1.94)
p1unknown=[(94,516),(158,515),(89,586),(152,588),(293,663),(376,655),(292,765),(371,763)]
p3name=['window_top']*4+['roof']*2+['right_corner_at_ground']
p3xyz=gardenwindow(.65,1.79,4.52,6.20)+[(0,0,6.95),(end,0,6.95),(end,0,-.11)]
p3uv=[(264,52),(297,51),(260,105),(294,103),(247,39),(492,26),(477,291)]
p3split=[xx(4.55,-1.94,1.85),xx(4.42,-1.74,1.69), (6.95*xc,0,4.14)]
p3unknown=[(453,202),(399,213),(444,132)]
configured=[
 ('p1','01-original.jpg',((24.4,7.6,1.42),(end,3.55,3.52),42),p1name,p1xyz,p1uv,p1split,p1unknown,
  ['mid_window']*4+['door_low']*4,lambda cam:cam.center[0]>end),
 ('p3','p3.jpg',((9.10,-17.35,2.38),(2.63,-.50,3.54),39),p3name,p3xyz,p3uv,p3split,p3unknown,
  ['deck_end','post_top','deck_window'],lambda cam:cam.center[1]<0),
]
def bounded_camera(world, uv, groups, base, lo_center, hi_center):
    """Ground-accessible, approximately upright handheld camera profile.
    Bounds concern camera plausibility only; neither scene nor held anchors move.
    """
    world,uv=np.array(world),np.array(uv)
    groups=np.array(groups)
    count={g:int(sum(groups==g)) for g in set(groups)}
    weight=np.sqrt(np.array([1/count[g] for g in groups]))
    forward=np.array(base.rotation_rows[2])
    yaw=math.atan2(forward[1],forward[0]); pitch=math.asin(forward[2])
    lo=np.array([*lo_center,yaw-1.10,-.68,-.10]); hi=np.array([*hi_center,yaw+1.10,.68,.10])
    seed=np.clip(np.array([*base.center,yaw,pitch,0.]),lo+1e-5,hi-1e-5)
    def camera(par,focal):
        c=par[:3];a,b,r=par[3:]
        direction=np.array([math.cos(b)*math.cos(a),math.cos(b)*math.sin(a),math.sin(b)])
        looked=look_at(c,c+direction,focal,base.image_size)
        R=np.array([[math.cos(r),-math.sin(r),0],[math.sin(r),math.cos(r),0],[0,0,1.]])
        return CameraPose(tuple(c),tuple(map(tuple,R@np.array(looked.rotation_rows))),focal,base.image_size)
    def residual(par,focal):
        p,z=camera(par,focal).project(world)
        return np.r_[((p-uv)*weight[:,None]).ravel(),np.maximum(.05-z,0)*focal]
    solutions=[]
    for f in np.linspace(.60*base.image_size[0],2.65*base.image_size[0],16):
        res=least_squares(residual,seed,args=(f,),bounds=(lo,hi),loss='soft_l1',f_scale=3,
                          max_nfev=330)
        p=camera(res.x,f)
        if np.min(p.project(world)[1])>0:
            solutions.append((res.cost,p))
    if not solutions:raise ValueError('No feasible ground camera')
    return min(solutions,key=lambda o:o[0])[1]

report={}; poses={}
for key,f,prior,groups,world,uv,held,held_uv,held_group,side in configured:
    im=cv.imread(str(img/f)); h,w=im.shape[:2]
    base=look_at(*prior[:2],w*prior[2]/36,(w,h))
    profile=fit_camera_profile(world,uv,groups=groups,image_size=(w,h),focal_px_options=np.linspace(.52*w,2.5*w,17),initial=base)
    accepted_side=[(p,sc) for p,sc in profile if side(p)]
    if not accepted_side:
        report[key]={'status':'no_camera_visible_side'}
        continue
    candidate,diag=accepted_side[0]
    b=error_summary(base,held,held_uv,held_group)
    free_held=error_summary(candidate,held,held_uv,held_group)
    low,high=(([end+4,-10,.6],[end+60,14,2.65]) if key=='p1' else
              ([-8,-52,.60],[end+.45,-5,2.80]))
    constrained=bounded_camera(world,uv,groups,base,low,high)
    ground_train=error_summary(constrained,world,uv,groups)
    n=error_summary(constrained,held,held_uv,held_group)
    improved=n['rms_px'] is not None and b['rms_px'] is not None and n['rms_px'] < b['rms_px']
    worse={g:round(n['by_group'][g]-v,3) for g,v in b['by_group'].items()
           if g in n['by_group'] and n['by_group'][g]>v+max(8,w*.014)}
    promotes=bool(improved and not worse)
    report[key]={'size':[w,h],'training_base':error_summary(base,world,uv,groups),
        'training_fit':diag,'held_base':b,'held_free':free_held,'held_fit':n,'training_ground':ground_train,
        'ground_center_bounds':[low,high], 'ground_center':constrained.center,'passes_anchor_gate':promotes,'worse_group_over_tolerance':worse,
        'candidate_visible_side_options':len(accepted_side),'focal_px_free':candidate.focal_px,'focal_px_ground':constrained.focal_px,
        'fit_attempt_scope':'camera only; blocked scene geometry; rough manual identity'}
    for label,cam in [('avant',base),('libre',candidate),('essai',constrained)]:
        poses[f'{key}-{label}']={**cam.serializable(),'space':'whole'}
        overlay=im.copy()
        for coords,keypoints,color in [(world,uv,(255,195,50)),(held,held_uv,(60,236,215))]:
            z,_=cam.project(coords)
            for predicted,truth in zip(z,keypoints,strict=True):
                x,y=tuple(np.round(predicted).astype(int))
                cv.circle(overlay,truth,4,color,-1,cv.LINE_AA)
                cv.line(overlay,(x,y),truth,color,1,cv.LINE_AA)
                cv.drawMarker(overlay,(x,y),color,cv.MARKER_CROSS,8,1,cv.LINE_AA)
        cv.imwrite(str(out/f'{key}-{label}.jpg'),overlay)
for n,d in [('body-report',report),('body-poses',poses)]:
    (out/(n+'.json')).write_text(json.dumps(d,indent=2)+'\n')
print(json.dumps(report,indent=2))
