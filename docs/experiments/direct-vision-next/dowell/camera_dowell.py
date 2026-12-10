"""Public Dowell P1/P4 tests: each geometry and viewpoint gets a fresh camera.

Coordinates were read by eye from the original 1024px copies. Reserved façade
parts were not used to fit poses, but the photos were seen during construction.
No metre scale, no hidden-side validation, and no global camera calibration.
"""
import json,sys
from pathlib import Path
from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses
from brickhouse.vision.frozen_camera import look_at

def geometry(rev, porch_extension=0, pose_shell_width=10):
    D=8.05 if rev else 9.40; e=6.83 if rev else 6.68
    winx=2.94 if rev else 2.67; a=D/2
    dep=(1.36 if rev else 1.75)+porch_extension
    w=3.26 if rev else 3.65; z=3.925 if rev else 4.12
    d={}
    y=-a
    for side,sgn in [('left',-1),('right',1)]:
        u=sgn*winx
        for word,xx,zz in [('lo-l',u-.575,1.18),('lo-r',u+.575,1.18),
                           ('sh-l',u-.575,2.91),('sh-r',u+.575,2.91),
                           ('apex',u,3.45)]:
            d[f'{side}-{word}']=[xx,y,zz]
        d[f'{side}-cornice']=[sgn*pose_shell_width/2,y,e-.17]
        d[f'{side}-column-cap']=[sgn*(w/2-.24),y-dep+.22,z-.21]
    d['entrance-apex']=[0,y,3.52]
    d['left-top-apex']=[-winx,y,6.44]
    d['left-top-sill-mid']=[-winx,y,4.02]
    return d

def view(fit,reserved):
    def group(k):
        if k.endswith('cornice'):return 'body-cornice'
        if k.endswith('column-cap'):return 'portico-capital'
        if k=='entrance-apex':return 'entry-arch'
        if '-top-' in k:return 'upper-window'
        return k.split('-')[0]+'-lower-window'
    return dict(fit=fit,reserved=reserved,groups={k:group(k) for k in fit|reserved})

def main(out):
    photos={
      'P1':view({'left-lo-l':[299,445],'left-lo-r':[345,451],'left-sh-l':[299,330],
                 'left-sh-r':[348,336],'left-apex':[324,306],
                 'left-cornice':[204,60],'right-cornice':[607,227]},
                {'left-column-cap':[476,309],'right-column-cap':[554,333],
                 'entrance-apex':[448,326],'left-top-apex':[322,110],'left-top-sill-mid':[324,255]}),
      'P4':view({'left-lo-l':[356,513],'left-lo-r':[402,513],'left-sh-l':[355,424],
                 'left-sh-r':[404,423],'left-apex':[379,403],
                 'right-sh-l':[703,418],'right-sh-r':[750,416],
                 'right-lo-l':[702,518],'right-lo-r':[749,516],'right-apex':[727,399]},
                {'left-column-cap':[471,383],'entrance-apex':[548,393]}),
    }
    priors={
      'P1':dict(image_size=[1024,744],focal_px_options=[620,800,1020,1300,1660,2100],
                center_bounds=[[-23,-48,.1],[-.7,-8,6]]),
      'P4':dict(image_size=[1024,749],focal_px_options=[700,960,1260,1640,2130,2760],
                center_bounds=[[-16,-60,.05],[16,-8,8]],
                initial=look_at((.25,-22,2.4),(0,-4,3.8),1024,(1024,749)))
    }
    hypotheses={'first-mass-wide-deck':geometry(False),'revised-compact-deck':geometry(True),
                'revised-plus-deep-deck':geometry(True,.85)}
    res=compare_camera_hypotheses(hypotheses,photos,priors=priors,
                                  min_gain_px=4,max_group_regression_px=4,sigma_px=4)
    isolated=compare_camera_hypotheses({k:v for k,v in hypotheses.items() if k.startswith('revised')},photos,priors=priors,
                                           min_gain_px=4,max_group_regression_px=4,sigma_px=4)
    out.write_text(json.dumps(dict(**res,depth_only_comparison=isolated,photo_marks=photos,hypotheses=hypotheses,priors={k:{a:b.serializable() if a=='initial' else b for a,b in v.items()} for k,v in priors.items()}),indent=2))
    print(res['status'],res['preferred'],res.get('optical_envelope',{}).get('status'))
    for key,v in res['candidates'].items():
        print(key, {n:(x['camera']['focal_px'],round(x['fit']['rms_px'],1),
                       x['fit_landmark_rank'],x['center_on_prior_limit'],
                       {a:round(b,1) for a,b in x['reserved']['group_rmse_px'].items()})
                    if 'fit' in x else x for n,x in v.items()})
    print('depth-only:',isolated['preferred'], isolated.get('optical_envelope'))
if __name__=='__main__':main(Path(sys.argv[1]))
