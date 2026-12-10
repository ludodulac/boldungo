"""One real site, manually read from ground imagery, not the output of an automatic detector.

No surveyed dimensions, source images, geolocation, floor plans or owner data are inputs.
Numbers are a pose-independent first sketch in arbitrary architectural units.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from math import cos, sin, tau

COLORS = {'timber': (.38,.315,.255), 'edges': (.52,.40,.29), 'wood': (.36,.29,.232),
          'dark': (.18,.195,.19), 'glass': (.34,.405,.41), 'roof': (.38,.404,.40),
          'footing': (.54,.529,.485), 'rail': (.34,.385,.363),
          'grass': (.34,.42,.252), 'road': (.25,.265,.252), 'inside': (.69,.64,.50)}
PF=('G01','G12')
STREET=('G06','G08')
VIEWS=[[-1.2,2,.19],[-2.8,-1.7,.20],[.02,-4,.14],
       [2.4,-3,.34],[3.5,.9,.22],[.001,-.001,4.0]]
LEVELS=['Volume et couverture','Façades et niveaux','Ouvertures et seuils',
        'Ouvrages et appuis','Raccords et parcours','Matières et détails']

class Scene:
    def __init__(self):
        self.items=[]

    def mesh(self, name, role, points, faces, src, material, status='deduced'):
        assert src
        self.items.append(dict(id=name,role=role,vertices=points,faces=faces,
                               color=COLORS[material],status=status,evidence=src))

    def face(self, name, role, pts, src, mat, status='deduced'):
        self.mesh(name,role,pts,[tuple(range(len(pts)))],src,mat,status)

    def wedge(self,name,role,x0,x1,y0,y1,z0,z1,t0,t1,src,mat,status='deduced'):
        assert x0<x1 and y0<y1 and z0<t0 and z1<t1, name
        points=[(x0,y0,z0),(x1,y0,z0),(x1,y1,z1),(x0,y1,z1),
                (x0,y0,t0),(x1,y0,t0),(x1,y1,t1),(x0,y1,t1)]
        self.mesh(name,role,points,[(3,2,1,0),(4,5,6,7),(0,1,5,4),
                    (1,2,6,5),(2,3,7,6),(3,0,4,7)],src,mat,status)

    def box(self,name,role,x0,x1,y0,y1,z0,z1,src,mat,status='deduced'):
        self.wedge(name,role,x0,x1,y0,y1,z0,z0,z1,z1,src,mat,status)

    def wall(self,name,start,end,floor,top,holes,src,mat='timber',status='deduced'):
        x,y=start; xx,yy=end
        A=(xx-x,yy-y); length=(A[0]**2+A[1]**2)**.5
        u,v=(a/length for a in A)
        def f(q,z,i=0.): return (x+u*q-v*i,y+v*q+u*i,z)
        def quad(a,b,c,d,dep=0.):
            return [f(a,c,dep),f(b,c,dep),f(b,d,dep),f(a,d,dep)]
        # Keep true open door holes. Glazing is an inset surface, not a photo decal.
        edges=sorted({0.,length,*(q for a,b,*_ in holes for q in (a,b))})
        pts=[]; faces=[]
        def panel(q):
            faces.append(list(range(len(pts),len(pts)+len(q))));pts.extend(q)
        for a,b in zip(edges,edges[1:]):
            middle=(a+b)*.5
            gaps=sorted((z,t) for l,r,z,t,k in holes if l<middle<r)
            bottom=floor
            for z,t in gaps+[(top,top)]:
                if z>bottom: panel(quad(a,b,bottom,z))
                bottom=t
        self.mesh(name,'wall',pts,faces,src,mat,status)
        for i,(l,r,z,t,k) in enumerate(holes):
            assert 0<l<r<length and floor<=z<t<=top,(name,l,r,z,t,k)
            n=name+'-opening-'+str(i+1)
            w=min(.045,(r-l)*.08,(t-z)*.08)
            for x1,x2 in [(l,l+w),(r-w,r)]+([(l+(r-l)*.55-w/2,l+(r-l)*.55+w/2)] if k in ('paired','entry','slide') else []):
                self.face(n+f'-jamb-{x1:.3f}','frame',quad(x1,x2,z,t,.027),src,'edges')
            for z1,z2 in ((z,z+w),(t-w,t)):
                self.face(n+f'-sill-or-lintel-{z1:.3f}','frame',quad(l,l+(r-l)*.555 if k=='entry' and z1==z else r,z1,z2,.027),src,'edges')
            for q in (l,r):
                self.face(n+f'-reveal-{q:.3f}','frame',[f(q,z),f(q,t),f(q,t,.127),f(q,z,.127)],src,'edges')
            if k=='entry':
                a=l+(r-l)*.555
                self.face(n+'-fixed-sidelight','window',quad(l+w,a-w,z+w,t-w,.06),src,'glass')
                self.face(n+'-door-swung-in','door',[f(r-w,z+w),f(r-.23,z+w,.78),
                        f(r-.23,t-w,.78),f(r-w,t-w)],src,'edges')
            else:
                self.face(n+'-pane','window',quad(l+w,r-w,z+w,t-w,.10),src,'glass')

    def oculus_wall(self,name,x,y0,y1,z0,z1,cy,cz,r,src):
        # Split the timber plane with annular quads. No solid panel behind this circular sash.
        real=[(cy+r*cos(i*tau/48),cz+r*sin(i*tau/48)) for i in range(48)]
        bounds=[]
        for py,pz in real:
            dy,dz=py-cy,pz-cz
            scales=[(q-c)/(d if d else 1.) for q,c,d in ((y0,cy,dy),(y1,cy,dy),(z0,cz,dz),(z1,cz,dz)) if abs(d)>1e-10 and (q-c)/d>0]
            m=min(scales); bounds.append((cy+m*dy,cz+m*dz))
        pts=[]; faces=[]
        for i in range(48):
            j=(i+1)%48
            yo,zo=bounds[i]; yp,zp=bounds[j]
            # Boundary corner must be included if two adjacent rays hit different box edges.
            q=[real[i],real[j],bounds[j]]
            for corner in [(a,b) for a in (y0,y1) for b in (z0,z1)]:
                if not(any(abs(a-b)<1e-8 for a,b in zip(bounds[i],bounds[j]))) and                   min(yo,yp)-1e-8<=corner[0]<=max(yo,yp)+1e-8 and min(zo,zp)-1e-8<=corner[1]<=max(zo,zp)+1e-8:
                    q.append(corner);break
            q.append(bounds[i])
            faces.append(list(range(len(pts),len(pts)+len(q))))
            pts.extend((x,y,z) for y,z in q)
        self.mesh(name,'wall',pts,faces,src,'timber')
        for i in range(48):
            j=(i+1)%48
            outer=[real[i],real[j]]
            inner=[(cy+(y-cy)*.91,cz+(z-cz)*.91) for y,z in outer]
            self.face(f'{name}-round-sash-{i:02}','frame',[(x+.018,y,z) for y,z in outer+inner[::-1]],src,'edges')
        self.face(name+'-round-pane','window',[(x-.044,cy+(y-cy)*.931,cz+(z-cz)*.931) for y,z in real],src,'glass')

def make(stage,cycle):
    if stage not in range(1,7) or cycle not in range(3): raise ValueError('invalid stage/cycle')
    # +y street, -y garden. The view on the covered car bay is from (-x,+y).
    improved=cycle>=1
    final=cycle>=2
    west,east,y_garden,y_street=-11.25,10.05,-2.43,3.55
    ridge_y=.05
    eave_s,eave_n=-4.05,3.96
    ridge_z=4.25 if improved else 4.58
    north_edge=2.85
    south_edge=3.12 if improved else 2.85
    lower_x=3.52 if improved else 3.99
    foot_s=.72 if improved else .35
    foot_n=.07
    foot_e=.23 if improved else foot_s
    q=Scene();b=q.box;f=q.face;w=q.wall
    def roofz(y,drop=0):
        edge,zz=(eave_n,north_edge) if y>ridge_y else (eave_s,south_edge)
        return ridge_z+(zz-ridge_z)*(y-ridge_y)/(edge-ridge_y)-(drop*(y-ridge_y)/(eave_s-ridge_y) if final and y<ridge_y else 0 if final else drop)
    def roof(name,a,c,d=0):
        for j,(y0,y1) in enumerate(((eave_s,ridge_y),(ridge_y,eave_n))):
            z0=roofz(y0,d);z1=roofz(y1,d)
            q.wedge(name+f'-pan-{j}','roof',a,c,y0,y1,z0-.095,z1-.095,z0,z1,
                    ('G08','G01','G12'),'roof')
    if improved:
        roof('main',west-.38,lower_x+.08)
        roof('lower',lower_x+.08,east+.34,.36 if final else .30)
        if final:
            # Keep the street roof straight: only the garden eave breaks.
            g=-3.90; x=lower_x+.08
            f('garden-eave-transition','frame',[(x,g,roofz(g)-.095),
              (x,ridge_y-.01,roofz(ridge_y-.01)-.095),
              (x,ridge_y-.01,roofz(ridge_y-.01,.36)-.095),
              (x,g,roofz(g,.36)-.095)],('G01','G12','G06'),'wood','assumed')
        else:
            b('closed-roof-step','wall',lower_x,lower_x+.085,-3.62,3.50,3.01,3.31,
              ('G01','G12'),'wood','assumed')
    else:
        roof('single-roof',west-.38,east+.34)
    # Continuous pitched gable triangles meet the two end-wall heads; the western
    # carport opening does not receive a false closing façade under this roof.
    for name,x,yo,yp,drop,src in (('west',west,y_garden,1.02,0,('G03','G08','G11')),
                                ('east',east,y_garden,y_street,.36 if final else .30 if improved else 0,('G10',))):
        base=(2.91 if name=='west' else 2.67)
        roofz1=roofz(yo,drop)-.095;roofz2=roofz(yp,drop)-.095
        f(name+'-gable','gable',[(x,yo,base),(x,yp,base),(x,yp,roofz2),
            (x,ridge_y,roofz(ridge_y,drop)-.095),(x,yo,roofz1)],src,'timber')
    if stage==1:
        for name,a,c,d in [('mass/main',west,lower_x,0),('mass/lower',lower_x,east,.3 if improved else 0)]:
            b(name,'wall',a,c,y_garden,y_street,0,2.77-d,('G08','G01'),'timber')
        return dict(meshes=q.items,spec=spec(stage,cycle))
    # One main slab with road threshold; raised gallery and lower wing separate.
    b('main-floor','floor',west,lower_x,y_garden,y_street,-.08,foot_n,STREET,'footing','assumed')
    b('east-floor','floor',lower_x,east,y_garden,.16 if final else y_street,-.07,foot_e,('G09','G15'),'inside','assumed')
    if final:
        b('street-side-interior-entry-floor','floor',lower_x,east,.16,y_street,-.07,foot_n,('G06',),'inside','assumed')
    if stage>=2:
        # Street approaches are level relative to the doorstep; garden drops away.
        q.wedge('ground-grade','ground',west-.60,east+.60,-5.30,-2.55,-.84,-.81,
                -.65 if improved else -.33,-.43 if improved else -.33,('G01','G12','G11'),'grass','assumed')
        b('street-pavement','road',west-.65,east+.65,4.28,5.25,-.11,-.035,
          ('G06','G08'),'road','assumed')
        b('main-south-threshold-slab','floor',west,lower_x,-2.58,-2.37,foot_s-.13,foot_s,PF,'edges','assumed')
    # Road long wall starts at the transverse return to the uncovered opening.
    r_start=east
    r_end=west+5.52 if improved else west
    s0=y_street
    P=[(1.02,1.52,.98,1.52,'square'),*([(2.26,2.77,.98,1.55,'square')] if final else []),(3.43,5.57,foot_n,2.27,'entry'),
       (6.70,7.23,1.04,1.60,'square'),(8.35,8.88,1.04,1.62,'square'),
       (10.72,11.27,1.00,1.61,'square'),(12.13,12.67,1.00,1.61,'square')]
    if not improved:
        P=[(a,b,z,t,'square' if k=='entry' else k) for a,b,z,t,k in P]
    w('street-side',(r_start,s0),(r_end,s0),foot_n,2.89,P if stage>=3 else [],('G06','G04','G08'))
    # Lower wing and the gallery end jut at different Y locations; there is no
    # fake wall across the covered terrace. The covered area at lower_x is open.
    for name,aa,bb,yy,z,t,opening in [
       ('main-garden',west,lower_x,y_garden,foot_s,3.13,
          [(1.39,3.14,foot_s+.07,2.54,'paired'),(4.21,6.11,foot_s+.06,2.54,'paired'),
           (7.30,9.21,foot_s+.06,2.53,'paired'),(10.73,12.61,foot_s+.06,2.54,'paired')]),
       ('lower-garden',lower_x+2.36,east,y_garden+.13,foot_e,2.72,
          [(.35,3.48,foot_e+.019,2.31,'slide') if final else (.61,2.74,foot_e+.04,2.25,'slide')])]:
        if not improved and name=='lower-garden': aa=lower_x+.05
        w(name,(aa,yy),(bb,yy),z,t,opening if stage>=3 else [],('G01','G12','G09','G02') if final and name=='lower-garden' else ('G01','G12','G09'))
    if improved:
        w('terrace-return',(lower_x+2.36,y_garden+.13),(lower_x+2.36,-.72),foot_e,2.72,
          [(.22,1.39,foot_e+.04,2.25,'slide')] if stage>=3 else [],('G09','G15'))
        w('lower-recess-back',(lower_x,-.72),(lower_x+2.36,-.72),foot_e,2.72,[],('G09',),status='assumed')
        w('west-wall',(west,y_garden),(west,1.02),foot_n,2.91,[],('G03','G11'))
        w('carbay-long-back',(west,1.02),(r_end,1.02),foot_n,3.10,[],('G03','G08'))
        w('carbay-transverse-return',(r_end,1.02),(r_end,y_street),foot_n,2.90,[],('G08','G04'))
    else:
        w('closed-west',(west,y_garden),(west,y_street),foot_n,2.91,[],('G08',),status='assumed')
    if stage>=3 and improved:
        q.oculus_wall('east-end',east,y_garden+.13,y_street,foot_e,2.67,-.05,1.75,.65,('G10',))
    else:
        w('east-end',(east,y_garden+.13),(east,y_street),foot_e,2.67,[],('G10',))
    if stage>=4:
        # Deck free space kept: narrow slab on distinct support walls, not solid filling.
        bridge=lower_x+.08
        b('raised-gallery','deck',west,bridge-.84 if final else bridge,-3.93,y_garden+.01,foot_s-.14,foot_s,PF,'wood')
        if final:
            b('raised-gallery-last-narrow-side','deck',bridge-.84,bridge,-2.81,y_garden+.01,foot_s-.14,foot_s,PF,'wood')
        b('lower-terrace','deck',bridge,east,-3.93,y_garden+.22,foot_e-.13,foot_e,
          ('G01','G09','G12'),'wood')
        all_posts=[west+.3,-8.60,-5.68,-2.77,.16,2.66 if final else 3.25,3.88,6.55,9.67]
        for j,x in enumerate(all_posts):
            dz=.36 if final and x>bridge else .30 if improved and x>bridge else 0
            z=foot_e if x>bridge else foot_s; top=roofz(-3.75,dz)-.095
            b(f'gallery-post-{j}','support',x-.065,x+.065,-3.82,-3.68,z,top,PF,'edges')
            if j<6:
                b(f'gallery-bearing-{j}','support',x-.105,x+.105,-3.96,-2.27,-.67,foot_s-.14,
                  PF,'footing','assumed')
        if final:
            b('foundation-side-wing','support',west-.04,west+.18,-3.93,-2.36,-.63,foot_s-.14,('G03','G11'),'footing')
            for i,x in enumerate((3.90,6.53,9.64)):
                b(f'lower-deck-bearing-{i}','support',x-.09,x+.09,-3.92,-2.32,-.58,foot_e-.13,('G02','G12'),'footing','assumed')
            b('lower-deck-back-bearing','support',6.05,9.94,-2.46,-2.26,-.59,foot_e-.13,('G02',),'footing','assumed')
        for j,(x,z) in enumerate([(west,foot_s),(bridge,foot_e)]):
            xe=bridge if j==0 else east
            # Lowered horizontal wooden lower railing + a fine metal top line.
            gap=(-.56,2.14) if final and j==0 else (.00,1.26) if improved and j==0 else (.99,1.00)
            sides=[(x,xe)] if gap[0]<x or gap[1]>xe or j==1 else [(x,gap[0]),(gap[1],xe)]
            for k,(a,c) in enumerate(sides):
                b(f'rail-{j}-{k}','frame',a,c,-3.84,-3.80,z+.53,z+.561,PF,'rail')
                b(f'wood-bench-edge-{j}-{k}','frame',a,c,-3.88,-3.70,z+.31,z+.38,PF,'edges')
        if improved:
            b('carbay-walkable-slab','floor',west-.1,r_end+.025,1.01,4.12,-.01,foot_n,('G03','G08'),'footing')
            for i,x in enumerate([west+.13,west+2.18]):
                b(f'carbay-post-{i}','support',x-.066,x+.066,3.48,3.61,foot_n,roofz(3.55)-.095,
                  ('G08','G05'),'edges')
    if stage>=5:
        if improved:
            # Three observed dark edges / faces, exact tread count remains inferred.
            # The vertical path steps lie on actual tread boundaries. A route is
            # measured only in this model; real clearance and hidden slopes untested.
            width=(-.54,2.12) if final else (.0,1.26)
            ybounds=[-5.22,-4.895,-4.58,-4.255,-3.93]
            heights=[-.52,-.216,.094,.407,foot_s] if not final else [-.32,-.06,.20,.46,foot_s]
            for i,(a,c) in enumerate(zip(ybounds,ybounds[1:])):
                b(f'garden-tread-{i}','tread',*width,a,c,heights[i]-.07,heights[i],
                  ('G01','G11'),'edges','assumed')
            x0=east-(3.43+5.57)*.5-.40
            f('road-threshold-path','threshold',[(x0-.42,4.28,-.035),(x0+.42,4.28,-.035),
                 (x0+.42,3.78,foot_n),(x0-.42,3.78,foot_n)],('G06',),'footing')
            # Bridge behind the opening on the same level as the street threshold.
            f('entry-patch','floor',[(x0-.43,3.78,foot_n),(x0+.43,3.78,foot_n),
                (x0+.43,3.13,foot_n),(x0-.43,3.13,foot_n)],('G06',),'inside','assumed')
            for i in range(3):
                b(f'cross-level-tread-{i}','tread',bridge-.84+i*.28,bridge-.56+i*.28,
                  -3.64,-2.81,foot_e-.035,
                  (foot_s-(i+1)*(foot_s-foot_e)/4) if final else (foot_s-i*(foot_s-foot_e)/3),
                  ('G09','G15'),'edges','assumed')
        else:
            b('filled-garden-understory','wall',west,east,-3.92,y_garden,-.34,foot_s-.15,
              PF,'footing','assumed')
    if stage>=6:
        if improved:
            for j in range(37):
                x=west+.20+j*(lower_x-west-.5)/36
                q.wedge(f'exposed-gallery-rafter-{j}','beam',x-.036,x+.036,-3.98,-2.43,
                    roofz(-3.98)-.19,roofz(-2.43)-.19,roofz(-3.98)-.092,roofz(-2.43)-.092,
                    ('G12','G13','G01'),'edges')
            for j in range(18):
                x=lower_x+.26+j*(east-lower_x-.43)/17; drop=.36 if final else .3
                q.wedge(f'lower-rafter-{j}','beam',x-.039,x+.039,-3.98,-2.30,
                    roofz(-3.98,drop)-.19,roofz(-2.30,drop)-.19,
                    roofz(-3.98,drop)-.092,roofz(-2.30,drop)-.092,('G09','G12'),'edges')
            # Beam is tied to actual post tops, not decorative disconnected props.
            for j,(a,c,drop) in enumerate([(west-.05,lower_x+.08,0),(lower_x+.08,east+.09,.36 if final else .3)]):
                z0=roofz(-3.82,drop);z1=roofz(-3.68,drop)
                q.wedge(f'gallery-eave-beam-{j}','beam',a,c,-3.82,-3.68,
                    z0-.227,z1-.227,z0-.085,z1-.085,('G12','G13'),'wood')
            for j,(x,y) in enumerate([(west+5.61,3.84),(.3,-3.86),(3.73,-3.89)]):
                z=roofz(y)-.075-(.3 if x>lower_x else 0)
                b(f'leader-{j}','frame',x-.023,x+.023,y-.025,y+.025,
                  -.38 if y<0 else -.035,z,('G04','G12'),'rail')
            # Shallow siding lines behind the post structure preserve grain direction.
            for j in range(83):
                x=r_end+.076+j*.181
                if x>east-.08: break
                u=east-x
                ranges=[(foot_n+.025,2.87)]
                for a,c,down,up,_ in P:
                    if a-.004<=u<=c+.004: ranges=[(foot_n+.025,down),(up,2.87)]
                for k,(z0,z1) in enumerate(ranges):
                    if z1-z0>.02:
                        b(f'street-cladding-joint-{j}-{k}','frame',x-.003,x+.003,3.552,3.556,z0,z1,('G04','G06'),'wood')
    ids=[m['id'] for m in q.items]
    if len(set(ids))!=len(ids): raise ValueError('duplicate geometry identifier')
    return dict(meshes=q.items,spec=spec(stage,cycle))

def spec(stage,cycle):
    return {'width':22.1,'depth':10.7,'height':3.5,'roof':{'rise':.7},
            'stage':stage,'cycle':cycle,'title':LEVELS[stage-1],'scale':'relative model units'}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path);parser.add_argument('cycles',type=int,nargs='*',default=[0,1,2])
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    (args.out/'views.json').write_text(json.dumps(VIEWS)+'\n')
    for cycle in args.cycles:
        folder=args.out/f'cycle-{cycle}';folder.mkdir(exist_ok=True)
        for stage in range(1,7):
            obj=make(stage,cycle)
            out=json.dumps(obj,indent=2,ensure_ascii=False)+'\n'
            (folder/f'phase-{stage}.json').write_text(out)
        model=folder/'phase-6.json'
        (folder/'geometry.sha256').write_text(hashlib.sha256(model.read_bytes()).hexdigest()+'\n')

if __name__=='__main__': main()
