"""Compete street grade directions using vanishing points, without estimating camera translation."""
import json
from itertools import product
import sys
import numpy as np


def line(segment):
    a,b=np.c_[np.asarray(segment,float),np.ones(2)]
    l=np.cross(a,b)
    return l/max(np.linalg.norm(l[:2]),1e-12)


def projection(anchor, ground_dir, up, slope, intrinsics):
    """Image line through a known 2D start, for a 3D direction at stated grade."""
    along=(ground_dir+up*slope)
    anchor=np.r_[anchor,1.]
    vp=intrinsics@along
    l=np.cross(anchor,vp)
    return l/max(np.linalg.norm(l[:2]),1e-12)


def test_directions(focal,x_lines,up_lines,anchor,held,slopes,center):
    K=np.array([[focal,0,center[0]],[0,focal,center[1]],[0,0,1.]])
    nK=np.linalg.inv(K)
    along=nK@np.cross(*map(line,x_lines))
    vertical=nK@np.cross(*map(line,up_lines))
    up=vertical/np.linalg.norm(vertical)
    # Image y points down. Farther along the road projects right.
    if up[1]>0:up=-up
    along=along/np.linalg.norm(along)
    non_orthogonality=abs(along@up)
    along=along-(along@up)*up
    along/=np.linalg.norm(along)
    # The unnormalized projected tangent sets the positive road direction.
    a=np.r_[anchor,1.]; direction=K@along
    if (direction[0]-a[0]*direction[2])<0:along=-along
    scores={}
    for s in slopes:
        l=projection(anchor,along,up,s,K)
        scores[float(s)]=float(np.sqrt(np.mean((np.c_[held,np.ones(len(held))]@l)**2)))
    return scores,along,up,float(non_orthogonality),K


EAVE=[(117,31),(412,301)]
LOW_LINTEL=[(357,674),(400,677)]
DOWNPIPE=[(59,95),(53,820)] # Possible clamp deviations: not the electrical pole.
WINDOW_SIDE=[(369,290),(377,407)]
ANCHOR=(135,885) # Local contact line, not the top of the curb.
RESERVE=[(208,851),(269,819),(322,793),(387,768),(441,748)]
SLOPES=[-.16,-.08,0,.05,.10,.15,.20,.25,.30,.40,.55]


def run(overlay_path=None,input_path=None):
    results=[]; sample=None
    for f,dy,vertical_x in product((400,520,680,850,1050),(-3,0,3),(-4,0,4)):
        s,a,u,err,K=test_directions(f,[EAVE,[LOW_LINTEL[0],(LOW_LINTEL[1][0],LOW_LINTEL[1][1]+dy)]],
            [DOWNPIPE,[WINDOW_SIDE[0],(WINDOW_SIDE[1][0]+vertical_x,WINDOW_SIDE[1][1])]],ANCHOR,RESERVE,SLOPES,(247.5,550.))
        results.append((s,err))
        if (f,dy,vertical_x)==(680,0,0):sample=a,u,K
    report={'scope':'P2 same photo, same visible curb, direction not metric measurement',
        'candidate_camera_profiles':len(results),
        'family_grouping':{'longitudinal':'eave and glass-block lintel','vertical':'downpipe and upper window edge',
                           'checked_only':'curb; paint band and pole are context, not ground samples'},
        'typical_abs_axis_dot_before_orthogonalizing':float(np.median([e for _,e in results])),
        'scores':{str(k):round(float(np.median([s[k] for s,_ in results])),2) for k in SLOPES},
        'winning_slopes':{},'nominal_angle_not_certified':True}
    for scores,_ in results:
        k=str(min(scores,key=scores.get));report['winning_slopes'][k]=report['winning_slopes'].get(k,0)+1
    if input_path and overlay_path:
        from PIL import Image,ImageDraw,ImageFont
        im=Image.open(input_path).convert('RGB');d=ImageDraw.Draw(im);a,u,K=sample
        d.line(EAVE,fill='#ffdb76',width=4);d.line(LOW_LINTEL,fill='#ffdb76',width=4)
        d.line(DOWNPIPE,fill='#ffdb76',width=3);d.line(WINDOW_SIDE,fill='#ffdb76',width=3)
        f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',14)
        for t,col in [(0,'#e76b8a'),(.10,'#b1da79'),(.20,'#72dce3')]:
            l=projection(ANCHOR,a,u,t,K)
            d.line([(x,-(l[0]*x+l[2])/l[1]) for x in (100,450)],fill=col,width=3)
            d.text((105,946+22*(0 if t==0 else int(t*10))),f'{t:.0%}  essai',font=f,fill=col,stroke_width=1,stroke_fill='#132d38')
        for x,y in RESERVE:d.ellipse((x-4,y-4,x+4,y+4),fill='#ffffff',outline='#14232b',width=1)
        d.ellipse((ANCHOR[0]-4,ANCHOR[1]-4,ANCHOR[0]+4,ANCHOR[1]+4),fill='#ffffff')
        im.save(overlay_path,quality=91)
    return report


if __name__=='__main__':
    print(json.dumps(run(*sys.argv[1:]),indent=2,ensure_ascii=False))
