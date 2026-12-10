"""Brame-Bennett: six stages from P1–P5 only; no building plans or surveyed dimensions."""
from pathlib import Path
import math, json, sys

from brickhouse.vision.building_mass import write_obj, _wall_polygons

# Photo reading, not automatic detection. N/S/E/W below are model coordinates.
# Each part retains its photographic evidence or explicit unknown status.
OBS = {
'P1': ['Front apex and right rake; left rake largely masked by tree.',
       'Raised garden behind low retaining edge; road steps are separate from doorstep.',
       'Central door and two left windows partly visible; foliage conceals right middle bay.',
       'Tall open column row; no wall in its front plane.',
       'Garden stair reaches gate, not the house floor.',
       'Rectangular stack beyond roof plane; fence and shrub shapes not structural.'],
'P2': ['Right rake and horizontal cornice meet; shallow front perspective.',
       'Window heads well above grade, house floor behind planting and fence.',
       'Central door + rectangular transom; tall sash windows, radial half-round above.',
       'Four posts directly discernible; 2 positions under foliage provisional.',
       'Three exposed step riser edges at the garden boundary; base/upper path not counted.',
       'Deep head fascia; radial fan divisions, shutters and transom.'],
'P3': ['Long near eave and main back-to-front ridge, two large chimney penetrations.',
       'Side range sits below body eave; host wall partly hidden by its lower roof.',
       'At least two small sash units and a screened opening on side range.',
       'Two distinct small transverse roof breaks, with side screen and front column bay.',
       'Under main front canopy visible open side; secondary covered zone screened.',
       'Stack profiles rectangular; screen posts and balustrade not full stone walls.'],
'P4': ['Rear gable on principal body; possible separate right-hand gable in projection.',
       'Rear screened/glazed work obscures lower host; footing obscured by foreground.',
       'Row of light vertical subdivisions under left rear eave; no mirrored copy to right.',
       'Low faceted rear canopy; laterally adjacent structure connection not confirmed.',
       'No supported path through closed right silhouette; exact junction left unknown.',
       'Trees hide contact to ground; window divisions visible, colors not recoverable.'],
'P5': ['Side rake/gable and main eave share a roof edge; distinct little independent roof lacks evidence.',
       'Recessed façade distinct from column frontage; both use ceiling/soffit plane.',
       'Sash and entrance on recessed plane; canopy front is not glass.',
       'Aligned round shafts, at least three visible; main roof covers approach.',
       'Head below supporting cornice and columns contact porch surface; approach open.',
       'Square head/cap trim on round shafts and band below cornice.'],
}

def phase(trial,n):
    if not 1<=n<=6: raise ValueError(n)
    v=trial!='first'
    c=trial=='reviewed'
    W=10.; front=-7.; back=6.9 if v else 5.3
    eave=3.65 if v else 3.92; rise=2.38 if v else 2.3
    frontwall=-4.85 if v else -6.25
    out=[]
    white=(.79,.77,.71); stone=(.57,.55,.49); glass=(.32,.37,.38); dark=(.33,.34,.34)
    def part(i,role,vertices,faces,views,st='deduced',color=None):
        out.append(dict(id=i,role=role,vertices=vertices,faces=faces,evidence=[f'{p}/phase-{n}' for p in views],status=st,**({'color':color} if color else {})))
    def poly(i,role,p,src,**kw):part(i,role,p,[list(range(len(p)))],src,**kw)
    def box(i,role,x,y,z,X,Y,Z,src,**kw):
        part(i,role,[(x,y,z),(X,y,z),(X,Y,z),(x,Y,z),(x,y,Z),(X,y,Z),(X,Y,Z),(x,Y,Z)],
            [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],src,**kw)
    def cyl(i,x,y,z,Z,r,src):
        k=18
        pts=[(x+r*math.cos(2*math.pi*j/k),y+r*math.sin(2*math.pi*j/k),h) for h in (z,Z) for j in range(k)]
        part(i,'support',pts,[(j,(j+1)%k,(j+1)%k+k,j+k) for j in range(k)]+[tuple(reversed(range(k))),tuple(range(k,k*2))],src,color=white)
    def wall(i,a,b,z,H,cuts,views,st='deduced'):
        pol=list(_wall_polygons(a,b,H-z,[(u-w/2,u+w/2,s-z,s+h-z) for u,w,s,h,_ in cuts]))
        part(i,'wall',[(x,y,h+z) for f in pol for x,y,h in f],[list(range(j*4,j*4+4)) for j in range(len(pol))],views,st,color=white)
        dx=b[0]-a[0];dy=b[1]-a[1];span=abs(dx)+abs(dy)
        def p(u,h):return(a[0]+u*dx/span,a[1]+u*dy/span,h)
        for j,(u,w,s,h,typ) in enumerate(cuts):
            # Real cut through façade plane, with an independently editable inset leaf.
            pos=[p(u-w/2,s),p(u+w/2,s),p(u+w/2,s+h),p(u-w/2,s+h)]
            base=f'{i}-{typ}-{j}'
            poly(base,typ,pos,views,color=glass if typ=='window' else (.27,.25,.23))
            if n>=6:
                q=[p(t,level) for t,level in [(u-.018,s),(u+.018,s),(u+.018,s+h),(u-.018,s+h)]]
                q=[(x+dy/span*.008,y-dx/span*.008,h) for x,y,h in q]
                poly(base+'-mullion','frame',q,views,color=white)
                if typ=='window':
                    for r in (.33,.66):
                        yp=s+r*h
                        q=[p(t,level) for t,level in [(u-w/2,yp-.014),(u+w/2,yp-.014),(u+w/2,yp+.014),(u-w/2,yp+.014)]]
                        poly(base+f'-bar-{r}','frame',[(x+dy/span*.009,y-dx/span*.009,h) for x,y,h in q],views,color=white)
    src=['P1','P2','P3','P4','P5']
    roof_front=front-.14 if v else frontwall-.16
    for side in (-1,1):
        poly(f'main-roof-{side}','roof',[(side*5.22,roof_front,eave),(side*5.22,back+.20,eave),
                                         (0,back+.20,eave+rise),(0,roof_front,eave+rise)],src,color=dark)
    for y,k in [(roof_front,'front'),(back,'rear')]:
        poly(k+'-gable','gable',[(-5.18,y,eave),(5.18,y,eave),(0,y,eave+rise)],['P1','P2','P4','P5'],color=white)
    front_c=[(.96,.72,.6,1.76,'window'),(2.87,.82,.60,1.77,'window'),(4.63,.90,.30,2.14,'door'),(7.7,.80,.62,1.75,'window')]
    if not v: front_c=[(2.15,1.1,.64,1.55,'window'),(5,.9,.30,2.1,'door'),(7.85,1.1,.64,1.55,'window')]
    wall('host-entry',(-5,frontwall),(5,frontwall),.28,eave-.07,front_c if n>=3 else [],['P1','P2','P5'])
    wall('host-south',(5,frontwall),(5,back),.28,eave,[],['P3','P5'])
    wall('host-north',(-5,back),(-5,frontwall),.28,eave,[],['P4'],st='unknown')
    wall('host-rear',(5,back),(-5,back),.28,eave,[],['P4'],st='assumed')
    if n>=2:
        box('host-raised-base','floor',-5,frontwall,0,5,back,.28,['P2','P3'],color=stone)
        box('main-eave-near','frame',5.04,roof_front,eave-.14,5.23,back+.20,eave,['P3','P5'],color=white)
    if n>=3 and v:
        y=roof_front-.005
        arc=[(.03+1.00*math.cos(math.pi*j/22),y,eave+.49+.52*math.sin(math.pi*j/22)) for j in range(23)]
        poly('front-fanlight','window',arc,['P1','P2','P5'],color=glass)
        q=(.03,y-.007,eave+.49)
        if n>=6:
            for j in range(1,8):
                t=math.pi*j/8
                pt=arc[round(22*j/8)]
                poly(f'fanlight-spoke-{j}','frame',[q,(q[0]+.024,q[1],q[2]),(pt[0]+.015,y-.007,pt[2]),(pt[0],y-.007,pt[2])],['P2'],color=white)
        box('entry-transom','window',-.78,frontwall-.017,2.49,.04,frontwall-.009,2.73,['P2'],color=glass)
    if n>=4:
        box('porch-deck','platform',-5,front-.05,0,5,frontwall+.06,.30,['P1','P2','P5'],color=stone)
        box('porch-front-entablature','beam',-5.22,front-.14,eave-.52,5.22,front+.16,eave,['P2','P5'],color=white)
        box('porch-ceiling','beam',-5.05,front-.04,eave-.52,5.05,frontwall+.02,eave-.47,['P3','P5'],color=white)
        if not v:
            poly('independent-low-canopy','roof',[(-5.24,front-.16,eave),(5.24,front-.16,eave),(5.24,frontwall,eave+.18),(-5.24,frontwall,eave+.18)],['P2'],st='assumed',color=dark)
        xs=[-4.73,-2.82,-.91,1.00,2.91,4.82] if v else [-4.62,-1.54,1.54,4.62]
        for j,x in enumerate(xs):
            cyl(f'porch-post-{j+1}',x,front+.17,.30,eave-.52,.158,['P2','P5'])
            if n>=6: box(f'cap-{j+1}','frame',x-.20,front-.04,eave-.60,x+.20,front+.38,eave-.50,['P5'],color=white)
        if v:
            xa,xb=4.98,7.88
            y0,y1,y2=(-2.58,1.15,5.42) if c else (-2.30,1.27,5.05)
            wall('side-work-first',(xb,y0),(xb,y1),.18,2.39,
                 ([(1.02,1.16,.52,1.50,'window'),(2.71,1.00,.64,1.17,'window')] if c else [(2.78,.60,.65,1.02,'window')]),['P3'])
            wall('side-work-second',(xb,y1),(xb,y2),.18,2.39,
                 ([(1.13,1.58,.48,1.66,'window'),(3.43,.88,.66,1.03,'window')] if c else [(2.35,.90,.72,1.03,'window')]),['P3'])
            wall('side-work-front',(xa,y0),(xb,y0),.18,2.39,
                 [(.83,.64,.59,1.03,'window')],['P3','P5'],st='assumed')
            wall('side-work-back',(xb,y2),(xa,y2),.18,2.39,[],['P3','P4'],st='assumed')
            for j,(a,b) in enumerate([(y0,y1),(y1,y2)]):
                mid=(a+b)*.5
                peak=3.36 if j==0 else 3.12
                poly(f'side-work-gable-{j}','gable',[(xb,a,2.4),(xb,b,2.4),(xb,mid,peak)],['P3'],color=white)
                for k,side in enumerate((a,b)):
                    poly(f'side-work-roof-{j}-{k}','roof',[(xa,side,2.4),(xb+.12,side,2.4),(xb+.12,mid,peak),(xa,mid,peak)],['P3'],color=dark)
            ry=back+1.85
            wall('rear-light-wall',(-4.84,ry),(-.78,ry),.23,2.55,
                 [(.42+j*.79,.58,.52,1.65,'window') for j in range(5)],['P4'],st='assumed')
            poly('rear-gallery-roof','roof',[(-5.07,back-.08,3.01),(-.72,back-.08,3.01),(-.72,ry+.12,2.59),(-5.07,ry+.12,2.59)],['P4'],color=dark)
    if n>=4 and c:
        # Side photo shows louvers/screen across a central zone, not a blank
        # wall. Lower rails and narrow posts approximate that zone only.
        for j in range(13):
            y=.80+j*.137
            box(f'side-work-screen-baluster-{j}','frame',7.9,y,.26,7.953,y+.033,.70,['P3'],color=white)
        box('side-work-screen-toprail','beam',7.89,.77,.70,7.976,2.52,.78,['P3'],color=white)
        box('side-work-junction-post','support',7.87,1.076,.22,7.98,1.19,2.37,['P3'],color=white)
        # Fill roof-edge fascia only; preserve the open lower side of the porch.
        for side in (-1,1):
            box(f'porch-side-fascia-{side}','beam',side*5.15-.09,roof_front,eave-.52,side*5.15+.09,frontwall,eave,['P5'],color=white)
    if n>=5:
        # Projected garden boundary steps are not the porch flight. Keep an
        # independent short schematic lower track and do not infer hidden count.
        fy=front-3.5
        for j in range(3):
            box(f'garden-visible-step-{j+1}','platform',-.8,fy-.48+.24*j,-.48,.88,fy+.64,-.34+.14*j,['P1','P2'],st='assumed',color=stone)
        box('garden-path-witness','floor',-.77,fy+.64,-.12,.87,front-.08,-.06,['P1','P2'],st='assumed',color=stone)
        if v:
            # Faceted canopy near rear: its apparent join and infill are unknown.
            rear_loop=[(-.85,back+.70),(1.96,back+.70),(2.28,back+1.47),(1.99,back+2.10),(-.83,back+2.10)]
            for j,(x,y) in enumerate(rear_loop):
                xx,yy=rear_loop[(j+1)%len(rear_loop)]
                poly(f'rear-hood-{j}','roof',[(x,y,2.17),(xx,yy,2.17),(.65,back+1.22,2.69)],['P4'],st='assumed',color=dark)
            for x in (-.77,1.86): cyl(f'rear-post-{x}',x,back+2.0,.13,2.17,.064,['P4'])
    if n>=6:
        locs=[(-3.2,2.45),(-3.25,-2.8)] if v else [(3.2,-1)]
        for j,(x,y) in enumerate(locs):
            bottom=eave+rise*(1-(abs(x)+.24)/5.22)-.07
            # Bottom far side crosses the roof slightly: no floating stacks.
            box(f'brick-stack-{j}','chimney',x-.23,y-.27,bottom,x+.25,y+.24,bottom+1.98,['P1','P3','P4'],color=(.54,.48,.43))
            box(f'brick-stack-cap-{j}','chimney',x-.28,y-.32,bottom+1.94,x+.31,y+.3,bottom+2.05,['P3'],color=stone)
    if c:
        # Rear glazing appears to the left of the faceted canopy. In the
        # rear-facing coordinate frame, model X is visually reversed.
        for m in out:
            if m['id'].startswith(('rear-light-wall','rear-gallery-roof','rear-hood-','rear-post-')):
                m['vertices']=[(-x,y,z) for x,y,z in m['vertices']]
                m['faces']=[tuple(reversed(f)) for f in m['faces']]
    if v:
        # P3's porch is on the right of the pictured side, so that side
        # is at negative model X, not positive. Keep the P2 openings in
        # their directly observed left-right order rather than mirroring all.
        for m in out:
            if m['id'].startswith('side-work-'):
                m['vertices']=[(-x,y,z) for x,y,z in m['vertices']]
                m['faces']=[tuple(reversed(f)) for f in m['faces']]
            if m['id']=='host-south':
                m['status']='unknown'
            if m['id']=='host-north':
                m['status']='deduced'
                m['evidence']=['P3/side-outline','P5/porch-return']
    return dict(id=f'brame-{trial}-{n}',spec=dict(width=W,depth=back-front,height=eave,roof=dict(rise=rise)),meshes=out,
                observations=OBS,unknown=['fifth and sixth post count under foliage','connection of right rear gable','true depth and metric scale','complete garden stair count','rear grade'])

if __name__=='__main__':
    dst=Path(sys.argv[1])
    for trial in ('first','revised','reviewed'):
        folder=dst/trial;folder.mkdir(parents=True,exist_ok=True)
        for n in range(1,7):
            m=phase(trial,n)
            p=folder/f'phase-{n}.json'
            p.write_text(json.dumps(m,indent=2,ensure_ascii=False)+'\n')
            write_obj(m,p.with_suffix('.obj'))
