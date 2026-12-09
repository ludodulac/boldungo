"""Direct-visual Quarters P trial: editable hypotheses in relative units; no survey input."""
from argparse import ArgumentParser
import json
from pathlib import Path
from brickhouse.vision.architectural_program import execute_program
from brickhouse.vision.building_mass import write_obj

E = [
('P1','bay','Side glazing projects under a separate small cross-gable near the front.'),
('P1','chimney','Tall rectangular stack emerges from right roof slope. Far-left house is separate.'),
('P2','clip','A short horizontal gable crown below a recessed tip; equivalent pattern in P3.'),
('P2','portico','Independent small pyramidal canopy, columns, raised threshold and open sides.'),
('P2','front-openings','Central door, lateral windows and one upper sash flanked by shutters.'),
('P3','rear-clip','Rear gable has short horizontal top; horizontal trim returns from front.'),
('P3','rear-jog','Wall plane change and one upper window; low annex at image left.'),
('P4','west-eave','Long uninterrupted main eave; visible slope above.'),
('P4','dormer','Long shed dormer set above eave, with a series of small glazing panels.'),
('P5','rear-side','Rear side-wall continuity, small low service mass, dark wall junctions.'),
('P5','chimney-pipe','Thin projecting pipe is not the documented rectangular chimney.'),
]

def opening(k,s,u,z,w,h,e,role='window'):
    return dict(id=k,side=s,u=u,z=z,width=w,height=h,evidence=[e],role=role)

def model_phases(cycle):
    good = cycle>=2
    revised = cycle>=3
    d=15.0 if good else 13.8
    Y=d/2; X=5.; Z=3.9
    program=dict(id=f'quarters-p-c{cycle}',views=['P'+str(i) for i in range(1,6)],
        observations=[dict(id=k,view=p,kind=k,note=n,status='observed') for p,k,n in E],
        house=dict(width=10,depth=d,height=Z,roof=dict(kind='flat',axis='y',rise=0),
            sides=dict(south=['portico'],north=['rear-jog'],west=['west-eave'],east=['bay']),
            levels=[.61],openings=[
            opening('front-left','south',2.08,.88,1.52,1.86,'front-openings'),
            opening('front-right','south',7.9,.88,1.49,1.86,'front-openings'),
            opening('front-door','south',5,.59,1.18,2.52,'front-openings','door'),
            opening('rear-left','north',2.58,.85,1.59,1.45,'rear-jog'),
            opening('rear-right','north',7.63,1.16,1.03,1.35,'rear-jog'),
            opening('west-rear','west',2.5,1.0,1.23,1.77,'west-eave'),
            opening('west-middle','west',7.4,1.12,1.25,1.72,'west-eave'),
            opening('west-front','west',12.15,1.0,1.2,1.77,'west-eave'),
            ]))
    result=execute_program(program)
    out={}
    for i, stage in enumerate(result['stages'],1):
        m=stage['model']; a=m['meshes']; A={k:p+'/'+k for p,k,_ in E}
        def mesh(id,role,v,f,e,st='deduced',color=None):
            m=dict(id=id,role=role,status=st,vertices=v,faces=f,evidence=[A[k] for k in e])
            if color: m['color']=color
            a.append(m)
        def poly(id,role,v,e,**kw):
            mesh(id,role,v,[list(range(len(v)))],e,**kw)
        def box(id,role,lo,hi,e,**kw):
            x,y,z=lo; u,v,w=hi
            mesh(id,role,[[x,y,z],[u,y,z],[u,v,z],[x,v,z],[x,y,w],[u,y,w],[u,v,w],[x,v,w]],
                [[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]],e,**kw)
        a[:]=[p for p in a if p['role']!='roof']
        x=5.17; y=Y+.15; k=1.1 if good else 0; t=7.15 if good else 8
        inset=1.15 if good else 0
        for sign,n in [(-1,'west'),(1,'east')]:
            v=[[sign*x,-y,Z],[sign*x,y,Z],[sign*k,y,t],[0,y-inset,8],
               [0,-y+inset,8],[sign*k,-y,t]]
            if not good: v=[v[j] for j in (0,1,2,5)]
            poly(n+'-main-slope','roof',v,['clip','rear-clip','west-eave'])
        for sign,n,e in [(-1,'front','clip'),(1,'back','rear-clip')]:
            if good: poly(n+'-clipped-envelope','roof',[[-k,sign*y,t],[k,sign*y,t],[0,sign*(y-inset),8]],[e])
            v=[[-X,sign*Y,Z],[X,sign*Y,Z],[k,sign*Y,t],[-k,sign*Y,t]]
            if not good: v=v[:3]
            poly(n+'-gable','gable',v,[e],color=(.76,.75,.70))
        if i>=2:
            for n,sign in [('left',-1),('right',1)]:
                box(n+'-eave-fascia','frame',[sign*x-.04,-y,3.8],[sign*x+.04,y,3.92],['west-eave'],color=(.70,.69,.65))
            box('visible-base','floor',[-5.04,-Y-.04,-.10],[5.04,Y+.04,.29],['rear-side'])
        if i>=3:
            if revised:
                for o in program['house']['openings']:
                    k,s,u,z,ww,hh=(o[j] for j in ('id','side','u','z','width','height'))
                    px=(u-X)*(1 if s=='south' else -1)
                    py=Y-u
                    sy=(-Y if s=='south' else Y)
                    role=o['role']
                    shade=(.30,.40,.43) if role=='window' else (.43,.42,.37)
                    if s=='west':
                        lo,hi=[-X+.065,py-ww/2,z],[-X+.08,py+ww/2,z+hh]
                        box(k+'-sash-mid','frame',[-X+.033,py-.045,z],[-X+.065,py+.045,z+hh],o['evidence'],color=(.76,.75,.70))
                    else:
                        lo,hi=[px-ww/2,sy-.009,z],[px+ww/2,sy+.009,z+hh]
                        if role=='window':
                            box(k+'-sash-mid','frame',[px-.035,sy-.019,z],[px+.035,sy+.019,z+hh],o['evidence'],color=(.76,.75,.70))
                    box(k+'-infill',role,lo,hi,o['evidence'],color=shade)
            for label,y0,sign,xx,zz,ww,hh in [
                    ('front-attic',Y,-1,0,5.08,1.36,1.55),('rear-attic',Y,1,.85,4.87,.93,1.61)]:
                pos=sign*(y0+.02); evidence='front-openings' if sign<0 else 'rear-jog'
                box(label,'window',[xx-ww/2,pos-.034,zz],[xx+ww/2,pos+.034,zz+hh],[evidence])
                if sign<0 and i>=6:
                    for side in (-1,1):
                        a0=xx+side*(ww/2+.24)
                        box(f'{label}-shutter-{side}','frame',[a0-.17,pos-.07,zz],[a0+.17,pos,zz+hh],[evidence],color=(.25,.25,.23))
        if i>=4:
            lo=-6.55 if good else -4.85
            hi=2.65 if good else 1.5
            xd=-3.29; xu=-.49; z0=5.36; z1=6.9; z2=7.62
            poly('shed-dormer-face','dormer',[[xd,lo,z0],[xd,hi,z0],[xd,hi,z1],[xd,lo,z1]],['dormer'],color=(.69,.67,.61))
            poly('shed-dormer-roof','roof',[[xd-.1,lo-.12,z1],[xd-.1,hi+.12,z1],[xu,hi+.12,z2],[xu,lo-.12,z2]],['dormer'])
            for j,yd in enumerate([lo,hi]):
                poly(f'shed-dormer-return-{j}','dormer',[[xd,yd,z0],[xd,yd,z1],[xu,yd,z2]],['dormer'],color=(.65,.63,.59))
            for j in range(5 if good else 3):
                n=5 if good else 3
                p=lo+(j+.5)*(hi-lo)/n
                box(f'dormer-light-{j}','window',[xd-.035,p-.38,z0+.31],[xd-.007,p+.38,z1-.17],['dormer'])
            fy=-Y-2.06; by=-Y+.02; h=.57
            box('porch-raised-landing','platform',[-1.42,fy+.11,.12],[1.42,by,h],['portico'],color=(.55,.55,.49))
            # The stair is provisional; faint tread boundaries in P2 do not fix dimensions.
            for j in range(3 if good else 2):
                box(f'porch-step-{j+1}','platform',[-.88,fy-.76+.24*j,0],[.88,fy+.2,.14+.14*j],['portico'],st='assumed')
            for j,px in enumerate([-1.38,1.38]):
                box(f'porch-post-{j+1}','support',[px-.075,fy+.20,h],[px+.075,fy+.35,3.04],['portico'],color=(.83,.81,.76))
            porch=[[-1.64,fy-.03,3.0],[1.64,fy-.03,3.0],[1.64,by,3.0],[-1.64,by,3.0]]
            for j in range(4):
                poly(f'porch-hip-{j+1}','roof',[porch[j-1],porch[j], [0,(fy+by)/2,3.75]],['portico'])
            zlo=1.03; zhi=3.36; ct=-4.17; ob=[(5,ct-1.42),(5.7,ct-.84),(5.7,ct+.84),(5,ct+1.42)]
            for j,((px,py),(qx,qy)) in enumerate(zip(ob,ob[1:])):
                poly(f'east-bay-wall-{j+1}','wall',[[px,py,zlo],[qx,qy,zlo],[qx,qy,zhi],[px,py,zhi]],['bay'],color=(.77,.75,.71))
                ux=qx-px; uy=qy-py
                poly(f'east-bay-window-{j+1}','window',[[px+.15*ux+.012,py+.15*uy,1.40],[px+.85*ux+.012,py+.85*uy,1.40],[px+.85*ux+.012,py+.85*uy,3.05],[px+.15*ux+.012,py+.15*uy,3.05]],['bay'])
            if revised:
                # The photographic change of roof/plane can be expressed without
                # claiming either local addition runs uninterrupted end-to-end.
                box('east-side-foreground-addition','wall',[4.99,-5.62,.26],[7.2,-2.62,3.37],['bay','front-openings'],st='assumed',color=(.72,.71,.67))
                poly('east-side-addition-shed','roof',[[4.94,-5.85,3.96],[7.40,-5.85,3.25],[7.40,-2.48,3.25],[4.94,-2.48,3.96]],['bay'],st='assumed')
                box('east-side-addition-front-light','window',[5.68,-5.64,1.3],[6.79,-5.62,2.77],['front-openings'],st='assumed')
                box('east-side-addition-side-light','window',[7.20,-4.28,1.32],[7.22,-3.22,2.81],['bay'],st='assumed')
                # Keep the glazed canted body attached to the outward wall.
                for part in a:
                    if part['id'].startswith('east-bay-') or part['id'].startswith('bay-cap-'):
                        for vert in part['vertices']: vert[0]+=2.14
            box('bay-base','wall',[4.93+2.14*revised,ct-.86,.28],[5.69+2.14*revised,ct+.86,zlo],['bay'],st='assumed')
            poly('bay-cap-N','roof',[[4.68,ct-1.57,3.48],[5.85,ct-1.07,3.48],[5.84,ct,4.33],[4.63,ct,4.33]],['bay'])
            poly('bay-cap-S','roof',[[4.68,ct+1.57,3.48],[5.85,ct+1.07,3.48],[5.84,ct,4.33],[4.63,ct,4.33]],['bay'])
            poly('bay-cap-gable','gable',[[5.85,ct-1.07,3.48],[5.85,ct+1.07,3.48],[5.84,ct,4.33]],['bay'])
            box('rear-service-east-wall','wall',[4.93,Y-.14,.13],[5.15,Y+1.27,2.33],['rear-jog','rear-side'],st='assumed')
            box('rear-service-west-wall','wall',[1.21,Y-.14,.13],[1.39,Y+1.27,2.33],['rear-jog','rear-side'],st='assumed')
            box('rear-service-return','wall',[1.24,Y+1.13,.14],[5.12,Y+1.29,2.27],['rear-jog','rear-side'],st='assumed')
            poly('rear-service-shed','roof',[[1.12,Y-.31,2.84],[5.24,Y-.31,2.84],[5.24,Y+1.4,2.31],[1.12,Y+1.4,2.31]],['rear-jog','rear-side'],st='assumed')
        if i>=4 and revised:
            # First render used only a low service shed. The two rear views show
            # a taller pale side return, with a second smaller mass ahead of it.
            box('rear-east-tall-return','wall',[4.96,Y-3.1,.29],[6.94,Y+.62,3.43],['rear-jog','rear-side'],st='assumed',color=(.77,.76,.72))
            poly('rear-east-return-shed','roof',[[4.87,Y-3.27,3.91],[7.14,Y-3.27,3.38],[7.14,Y+.74,3.38],[4.87,Y+.74,3.91]],['rear-jog','rear-side'],st='assumed')
            box('rear-east-return-light','window',[5.53,Y+.608,1.35],[6.31,Y+.638,2.77],['rear-jog'],st='assumed')
        if i>=5:
            box('masonry-chimney','chimney',[2.10,-3.11,5.36],[2.67,-2.30,8.35],['chimney'],color=(.50,.43,.38))
            box('portico-bearing-header','beam',[-1.55,-Y-1.97,2.92],[1.55,-Y-1.68,3.09],['portico'],color=(.75,.73,.68))
            m['open_space_guards']=[dict(id='porch-open-approach',min=[-.82,-Y-2.15,.59],max=[.82,-Y-.03,2.89],role='preserve-covered-entry-not-through-building',evidence=['P2/portico'])]
        if i>=6:
            for sx in (-1,1):
                for f in (0,1,2):
                    zz=.67+f*.23
                    box(f'front-low-siding-band-{sx}-{f}','frame',[sx*3.0-1.5,-Y-.021,zz],[sx*3.0+1.5,-Y-.007,zz+.016],['front-openings'],color=(.66,.65,.60))
            box('chimney-head','chimney',[2.07,-3.15,8.25],[2.70,-2.25,8.37],['chimney'],color=(.51,.44,.40))
        m['cycle']=cycle
        m['provenance_note']='Direct human-like visual interpretation; default flat datum replaced by explicit roof planes. Private measurements absent. No interior inferred.'
        m['roof_plane_height_relative']=8
        out[i]=m
    return out, program

if __name__=='__main__':
    p=ArgumentParser(); p.add_argument('--out',type=Path,required=True); p.add_argument('--cycles',type=int,nargs='+',default=[1,2,3]); args=p.parse_args()
    for c in args.cycles:
        phases, program=model_phases(c)
        root=args.out/f'cycle-{c}'; root.mkdir(parents=True,exist_ok=True)
        (root/'program.json').write_text(json.dumps(program,indent=2))
        for i,m in phases.items():
            dest=root/f'phase-{i:02}'; dest.mkdir(parents=True,exist_ok=True)
            (dest/'model.json').write_text(json.dumps(m))
            write_obj(m,dest/'model.obj')
