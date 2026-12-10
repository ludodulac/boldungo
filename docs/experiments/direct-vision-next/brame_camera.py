"""Refit cameras to three geometry hypotheses, without using reserved features."""
import json,sys
from copy import deepcopy
from brickhouse.vision.building_mass import write_obj
from pathlib import Path
from brame import phase
from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses

model = phase('reviewed',6)
m={o['id']:o['vertices'] for o in model['meshes']}
def boxcorners(ident,axes,reverse=False):
    p=m[ident]
    d={i:(min(t[i] for t in p),max(t[i] for t in p)) for i in range(3)}
    defs=[]
    for h,v in [(0,1),(1,1),(0,0),(1,0)]:
        q=[sum(d[i])/2 for i in range(3)]
        q[axes[0]]=d[axes[0]][1-h if reverse else h]
        q[axes[1]]=d[axes[1]][v]
        defs.append(q)
    return defs
xyz={}
def window(id,mesh,axes,reverse=False):
    for i,pt in enumerate(boxcorners(mesh,axes,reverse)):
        xyz[f'{id}{i}']=pt
window('front-A','host-entry-window-0',(0,2))
window('front-B','host-entry-window-1',(0,2))
window('side-A','side-work-second-window-1',(1,2),True)
window('side-B','side-work-first-window-1',(1,2),True)
xyz['front-apex']=max(m['front-gable'],key=lambda x:x[2])
xyz['front-right-eave']=max(m['front-gable'],key=lambda x:x[0])
xyz['front-fan-right']=max(m['front-fanlight'],key=lambda x:x[0])
for j in [3,6]:
    vs=m[f'porch-post-{j}']
    xyz[f'front-post-{j}']=[sum(v[i] for v in vs)/len(vs) for i in range(2)]+[max(v[2] for v in vs)]
xyz['near-main-front-edge']=m['main-roof--1'][0]
xyz['near-chimney-1']=list(m['brick-stack-cap-0'][4])
xyz['near-chimney-2']=list(m['brick-stack-cap-1'][4])
for j in range(2):
    xyz[f'near-wing-peak-{j}']=max(m[f'side-work-gable-{j}'],key=lambda x:x[2])

def view(fit_groups,reserves):
    fit,hold,groups={},{},{}
    for field,tgt in [(fit_groups,fit),(reserves,hold)]:
        for name, pairs in field.items():
            tgt.update(pairs)
            groups.update({k:name for k in pairs})
    return dict(fit=fit,reserved=hold,groups=groups)

obs={
'P2':view({'lower-left-light':dict(zip([f'front-A{i}' for i in range(4)],[[296,445],[332,445],[296,547],[333,547]])),
           'lower-middle-light':dict(zip([f'front-B{i}' for i in range(4)],[[402,444],[446,443],[403,549],[447,549]]))},
          {'front-gable':{'front-apex':[535,190],'front-right-eave':[847,350]},
           'porch-cap-row':{'front-post-3':[479,396],'front-post-6':[815,403]},
           'fanlight':{'front-fan-right':[603,324]}}),
'P3':view({'side-rear-light':dict(zip([f'side-A{i}' for i in range(4)],[[240,457],[294,457],[241,526],[295,526]])),
           'side-front-light':dict(zip([f'side-B{i}' for i in range(4)],[[619,457],[672,456],[619,529],[671,529]]))},
          {'eave-front-corner':{'near-main-front-edge':[932,351]},
           'chimneys':{'near-chimney-1':[457,213],'near-chimney-2':[680,223]},
           'side-gables':{'near-wing-peak-0':[621,344],'near-wing-peak-1':[372,334]}})
}
priors={
  'P2':dict(image_size=[1024,803],focal_px_options=[560,730,910,1150,1440,1830,2300],
            center_bounds=[[-23,-84,-4],[23,-7.4,16]]),
  'P3':dict(image_size=[1024,819],focal_px_options=[560,730,910,1150,1440,1830,2300],
            center_bounds=[[-95,-25,-7],[-8.3,25,19]])
}
hy={}
out=Path(sys.argv[1])
for name,ax,front_depth,roofrise in [('compact',.82,.77,.89),('intermediate',1.,1.,1.),('deep',1.18,1.22,1.15)]:
    def morph(pt):
        x,y,z=pt
        yf=-4.85
        yy=yf+(y-yf)*(front_depth if y<yf else ax)
        if z>3.65:
            z=3.65+(z-3.65)*roofrise
        return [x,yy,z]
    hy[name]={key:morph(pt) for key,pt in xyz.items()}
    mo=deepcopy(model)
    mo['id']='brame-proportions-'+name
    for part in mo['meshes']:
        part['vertices']=[morph(pt) for pt in part['vertices']]
    fo=out/('proportion-'+name)
    fo.mkdir(parents=True,exist_ok=True)
    (fo/'phase-6.json').write_text(json.dumps(mo,indent=2))
    write_obj(mo,fo/'phase-6.obj')
protocol=dict(hypotheses=hy,observations=obs,priors=priors)
(out/'brame-camera-protocol.json').write_text(json.dumps(protocol,indent=2))
r=compare_camera_hypotheses(hy,obs,priors=priors,min_gain_px=4,max_group_regression_px=4,sigma_px=5,max_fit_rms_px=15)
(out/'brame-camera-results.json').write_text(json.dumps(r,indent=2))
print({h:{v:(x.get('fit',{}).get('rms_px'),x.get('camera',{}).get('focal_px'),(x.get('reserved') or {}).get('balanced_px'),x.get('center_on_prior_limit')) for v,x in views.items()} for h,views in r['candidates'].items()})
print(r['status'],r['optical_envelope']['status'])
