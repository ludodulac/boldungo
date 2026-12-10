"""Re-register the scene and inspect paths using the same editable geometry."""
import sys
import json
from pathlib import Path
import numpy as np
from build import make
from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses
from brickhouse.spatial_routes import SurfacePatch, RouteLeg, inspect_route

def objects(c):
    return {m['id']:m for m in make(6,c)['meshes']}

def at(m,i):
    return list(m['vertices'][i])

def points(c):
    ms=objects(c)
    # P08 anchors associate only corresponding physical roof eaves and observed
    # siding/ground transitions, not hypothetical posts absent from the baseline.
    rr=ms['main-pan-1' if c else 'single-roof-pan-1']
    s=ms['main-pan-0' if c else 'single-roof-pan-0']
    end=ms['west-wall' if c else 'closed-west']
    # Coordinates may differ by construction hypothesis, never reused from fit.
    window=lambda i,j: at(ms['street-side-opening-'+str(i)+'-pane'],j)
    return {'road-edge':at(rr,7),'west-apex':at(rr,4),'garden-side-eave':at(s,4),
            'return-low':at(end,0), 'return-head':at(end,3),
            'near-window-top':window(1,3),'near-window-bottom':window(1,0),
            'north-floor':[-11.35,3.55,.07], 'porch-back-floor':[-11.25,1.02,.07],
            # Uncalibrated manual pixel picks. P06 only one mechanical façade,
            # hence eave and photographed door reveal provide a thin baseline.
            'eave-a':[8.50,3.96,2.85 if c!=1 else 2.55],
            'eave-b':[4.1,3.96,2.85 if c!=1 else 2.55],
            'door-tl':[6.62,3.55,2.27], 'door-tr':[4.48,3.55,2.27],
            'door-br':[4.48,3.55,.07],'door-bl':[6.62,3.55,.07],
            'window-left-top':window(1,2),'window-left-bottom':window(1,0),
            'window-right-top':window(4 if c==2 else 3,2),
            'window-right-bottom':window(4 if c==2 else 3,0)}

def view(fit_groups,held_groups):
    fit={k:v for pairs in fit_groups.values() for k,v in pairs.items()}
    reserved={k:v for pairs in held_groups.values() for k,v in pairs.items()}
    groups={k:g for g,p in (fit_groups|held_groups).items() for k in p}
    return dict(fit=fit,reserved=reserved,groups=groups)

def poses():
    # Coordinates refer to the unresized-to-fit original medium-file pixels.
    obs={'G06':view({'outer-eave':{'eave-a':[85,228],'eave-b':[326,226]},
                     'entry-opening':{'door-tl':[244,240],'door-tr':[361,240],
                                    'door-br':[361,345],'door-bl':[245,345]}},
                     {'separate-left-window':{'window-left-top':[124,269],'window-left-bottom':[93,296]},
                      'separate-right-window':{'window-right-top':[471,269],'window-right-bottom':[442,294]}})}
    prior={'G06':dict(image_size=[528,422],focal_px_options=[425,520,650,840,1100,1500,1950],
                       center_bounds=[[-2,5,-.05],[19,45,7]])}
    return compare_camera_hypotheses({f'cycle-{i}':points(i) for i in range(3)},obs,priors=prior,
        sigma_px=3.5,max_fit_rms_px=15,min_gain_px=4,max_group_regression_px=4)

def patch_set(model,exclude=()):
    walk={'deck','tread','floor','ground','threshold','road'}
    out=[]
    for o in model.values():
        n=o['id'];role=o['role']
        if n.startswith(exclude) or n.startswith('street-cladding') or n.startswith('east-end'):
            continue
        for j,face in enumerate(o['faces']):
            vertices=tuple(tuple(o['vertices'][i]) for i in face)
            if role in walk and len(o['faces'])>1 and j!=1:
                continue  # explicit riser legs replace intentional tread fronts
            if len(face)>4:
                # Off-route concave gable silhouettes do not make route solids.
                continue
            out.append(SurfacePatch(n+f':{j}', 'ground' if role=='road' else role,
                vertices,'solid','assumed' if o['status']=='assumed' else 'deduced','/'.join(o['evidence'])))
    return out

def legs(p):
    return [RouteLeg('riser' if np.linalg.norm(np.subtract(a[:2],b[:2]))<1e-8 else 'floor',a,b) for a,b in zip(p,p[1:])]

def routes():
    m=objects(2);p=patch_set(m)
    center=5.15
    ep=[(center,4.84,-.035),(center,4.28,-.035),(center,3.78,.07),(center,3.48,.07),(center,3.13,.07)]
    gp=[]
    for i in range(4):
        t=m[f'garden-tread-{i}']['vertices']
        y0,y1,z=t[4][1],t[6][1],t[4][2]
        gp.extend([(0.78,y0+.11 if not i else y0,z),(0.78,y1,z)])
    gp.extend([(0.78,-3.93,.72),(.78,-3.04,.72),(2.62,-3.04,.72)])
    cp=[(2.62,-3.04,.72)]
    for i in range(3):
        t=m[f'cross-level-tread-{i}']['vertices'];x0,x1,z=t[4][0],t[5][0],t[4][2]
        if i==0:
            cp.append((x0,-3.04,.72))
        cp.extend([(x0,-3.04,z),(x1,-3.04,z)])
    cp.extend([(3.60,-3.04,.23),(4.38,-3.04,.23)])
    kwargs=dict(radius=.13,headroom=1.5,max_riser=.285,model_complete=True,
               start_region_free=True,floor_transition_allowance=.031)
    def inspect(path,patches): return inspect_route(legs(path),patches,**kwargs)
    result={name:inspect(path,p) for name,path in [('street-to-threshold',ep),('garden-stairs-to-gallery',gp),
        ('gallery-to-lower-terrace',cp)]}
    sl=( (center-.30,3.55,.10),(center+.30,3.55,.10),
         (center+.30,3.55,2.15),(center-.30,3.55,2.15) )
    for status in ('solid','unknown'):
        extra=SurfacePatch('blocked-or-unseen-door','wall',sl,status,
                            'assumed' if status=='solid' else 'unknown','negative control')
        result['injected-'+status]=inspect(ep,p+[extra])
    return result

def main(folder):
    folder.mkdir(parents=True,exist_ok=True)
    b=poses();a=routes()
    (folder/'camera.json').write_text(json.dumps(b,indent=2))
    (folder/'routes.json').write_text(json.dumps(a,indent=2))
    print('camera',b['status'])
    for k,i in b['candidates'].items():
        print(k,i['G06']['fit']['rms_px'],i['G06']['reserved'])
    for k,i in a.items():
        print(k,i['status'],[(u['leg'],u['code'],u.get('surface','')) for u in i['issues'] if 'leg'in u])

if __name__=='__main__':main(Path(sys.argv[1]))
