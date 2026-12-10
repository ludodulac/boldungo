"""Partial reconstruction of joined ordinary dwellings: raster-only 2026 photos.

No other building in the loop is used as a copy. Geometry is unitless/premetric.
The six stages can abstain on openings/circulation hidden by aerial perspective.
"""
import json,sys
from pathlib import Path
from brickhouse.vision.building_mass import write_obj, _wall_polygons

OBS={
"P1":["long continuous ridge on foreground target; 3 front roof offshoots and hipped tip",
      "street has drives at upper level; side lower strips not a level street-wide datum",
      "garage frontage visible obliquely; do not copy garage from opposite row",
      "rear platforms project on the lawn-facing plane; eaves largely hide thresholds",
      "road turns against same end; lower side access unconfirmed",
      "grey roof, cream siding, small vent row; street and trees are context"],
"P2":["near dark roof across centre, front offshoots seen from opposite side",
      "rear deck elevated over rear ground; upper and lower portions of façade",
      "glazing at deck; partition panel not a whole external wall from this view",
      "visible handrail, posts and under-deck clear zone",
      "vegetation conceals alternate rear approach and some edges",
      "guardrail colour and pale trim; no isolated chimney certified"],
"P3":["ridge and multiple gable returns under visible tree occlusion",
      "long rear wall with dark lower openings and lighter upper level",
      "rear windows span separate elevations; count only in identified visible bay",
      "locally confirmed raised deck on columns/side privacy panel",
      "return path beneath deck not certified; connection from house possible",
      "close pair of dark openings, siding and trim separated"],
"P4":["loop and visually similar other roofs; no unique match selected",
      "frame excluded from reconstruction rather than borrowing neighbor geometry",
      "unknown","unknown","unknown","unknown"],
"P5":["long hipped roof, near end and rear secondary gables visible",
      "apparent rear level below street side; determine sign, not metric slope",
      "pale rear gables and glass at one platform, wall areas obscured",
      "two clearer raised platforms and more partial rails; not a continuous balcony",
      "do not close exposed supports, do not infer an upper route between units",
      "gravel border, bare surfaces, multiple low roof vents"]
}
pal=dict(cream=(.73,.69,.60),ash=(.32,.32,.31),light=(.66,.66,.63),wood=(.54,.46,.39),
         glass=(.28,.40,.42),base=(.57,.58,.54),grade=(.43,.48,.35),door=(.79,.77,.71))
def make(stage,c):
    v=c>=1; t=c>=2
    L,D,H=(20.4,8.35,4.7) if v else (18.7,7.40,4.45)
    X,Y=L/2,D/2
    E=H+2.25 if v else H+2.7
    out=[]
    def mesh(n,r,vs,fs,ev,tag='deduced',color='cream'):
        out.append(dict(id=n,role=r,vertices=vs,faces=fs,evidence=list(ev),status=tag,color=pal[color]))
    def poly(n,r,vs,ev,**kw): mesh(n,r,vs,[list(range(len(vs)))],ev,**kw)
    def box(n,r,lo,hi,ev,**kw):
        x,y,z=lo;a,b,c=hi
        assert min(a-x,b-y,c-z)>0
        mesh(n,r,[(x,y,z),(a,y,z),(a,b,z),(x,b,z),(x,y,c),(a,y,c),(a,b,c),(x,b,c)],
             [[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]],ev,**kw)
    def wall(n,a,b,low,top,cuts,ev,**kw):
        if stage<3:cuts=[]
        ps=_wall_polygons(a,b,top-low,[(u-w/2,u+w/2,s-low,s+h-low) for u,w,s,h,_ in cuts])
        faces=list(ps)
        mesh(n,'wall',[(x,y,z+low) for ps in faces for x,y,z in ps],
             [[4*i+j for j in range(4)] for i in range(len(faces))],ev,**kw)
        dx,dy=b[0]-a[0],b[1]-a[1]
        span=abs(dx)+abs(dy)
        def p(u,z,delta=0): return (a[0]+(dx*u-dy*delta)/span,a[1]+(dy*u+dx*delta)/span,z)
        for i,(u,w,s,h,typ) in enumerate(cuts):
            pane=[p(u-w/2,s,.025),p(u+w/2,s,.025),p(u+w/2,s+h,.025),p(u-w/2,s+h,.025)]
            poly(f'{n}-{typ}-{i}',typ,pane,ev,color='door' if typ=='garage' else 'glass')
            if stage==6:
                for q in (-.03,.03):poly(f'{n}-divider-{i}-{q}','frame',[p(u+q,s,.014),p(u+q+.03,s,.014),p(u+q+.03,s+h,.014),p(u+q,s+h,.014)],ev,color='light')
    x=X+.16; y=Y+.19; h=H
    ridge=X-(2.20 if v else .25)
    for sign,n in [(-1,'street'),(1,'garden')]:
        poly('main-slope-'+n,'roof',[(-x,sign*y,h),(x,sign*y,h),(ridge,0,E),(-ridge,0,E)],('P1','P2','P3','P5'),color='ash')
    for sgn,n in [(-1,'west'),(1,'east')]:
        poly(f'hip-end-{n}','roof',[(sgn*x,-y,h),(sgn*x,y,h),(sgn*ridge,0,E)],('P1','P5'),color='ash')
    # Rear starts at lawn; street model ends higher, yet no surveyed scale.
    lz=0.15; stre=1.0 if v else .25
    wall('street-host',(-X,-Y),(X,-Y),stre,H,[],('P1','P3'),tag='assumed')
    rear=[(1.33,.68,2.50,.84,'window'),(2.69,.67,2.50,.84,'window'),(2.10,.81,.39,.69,'window'),
          (4.11,1.58,2.29,1.54,'door-glazing'),(7.85,1.45,2.29,1.54,'door-glazing'),
          (9.20,1.08,.44,.77,'window'),(16.2,1.54,2.29,1.54,'door-glazing')]
    if c>=3:
        rear=[(1.40,.74,2.55,.76,'window'),(1.45,.78,.42,.71,'window'),
              (3.4,1.42,2.23,1.53,'door-glazing'),(7.95,1.48,2.23,1.53,'door-glazing'),
              (10.4,.85,.46,.74,'window'),(13.45,1.58,2.23,1.53,'door-glazing'),
              (17.2,1.50,2.23,1.53,'door-glazing'),(18.9,.8,.42,.72,'window')]
    wall('garden-host',(X,Y),(-X,Y),lz,H,rear if v else [],('P2','P3','P5'))
    westcuts=[(5.15,.85,2.67,.66,'window')] if t else []
    wall('near-end',(-X,Y),(-X,-Y),lz,H,westcuts,('P1','P2','P5'))
    wall('hidden-end',(X,-Y),(X,Y),lz,H,[],('P3','P5'),tag='unknown')
    if stage>=2:
        box('street-side-grade-reference','floor',(-X-1,-9.6,stre-.16),(X+1,-Y,stre),('P1',),tag='assumed',color='grade')
        box('rear-lawn-reference','floor',(-X-1,Y,-.07),(X+1,8.2,0),('P2','P3','P5'),tag='assumed',color='grade')
        box('base-below-rear-sills','floor',(-X,Y-.04,.00),(X,Y+.03,lz),('P2','P5'),color='base')
    if stage>=4:
        # Three garages remain members of one body. Their projections differ.
        units=[(-6.40,2.1,2.70),(-.28,1.82,2.52),(5.38,1.92,2.35)] if v else [(-5.3,1.9,1.5),(0,1.9,1.5),(5.3,1.9,1.5)]
        for j,(u,a,dep) in enumerate(units):
            u0,u1=u-a,u+a
            V=-Y-dep
            zh=H-1.10
            wall(f'front-garage-{j}',(u0,V),(u1,V),stre,zh,
                 [(a,2*a*.78,stre+.04,min(1.72,zh-stre-.13),'garage')],('P1','P3'),tag='assumed')
            box(f'garage-west-return-{j}','wall',(u0,V,stre),(u0+.09,-Y+.02,zh),('P1','P3'),tag='assumed')
            box(f'garage-east-return-{j}','wall',(u1-.09,V,stre),(u1,-Y+.02,zh),('P1','P3'),tag='assumed')
            top=H+(.94 if j==0 else .70)
            join=-Y+(top-H)*(Y+.19)/(E-H)
            poly(f'garage-front-gable-{j}','gable',[(u0,V,zh),(u1,V,zh),(u,V,top)],('P1','P3'),color='cream')
            for n,xx in [('left',u0),('right',u1)]:
                # The outer pitch extends into the body until the two roof
                # systems meet at a bounded ridge/valley, not as an isolated porch.
                poly(f'garage-roof-{j}-{n}','roof',[(xx,V,zh),(u,V,top),(u,join,top),(xx,-Y+.04,zh)],('P1','P2','P3'),color='ash')
        if v:
            for j,u in enumerate([-3.8,4.3]):
                a=1.05 if j else 1.28
                z=H+.95
                roof_y=Y+(z-H)*(-Y-.19)/(E-H)
                yy=Y+.32
                poly(f'rear-cross-gable-{j}','gable',[(u-a,yy,H-.09),(u+a,yy,H-.09),(u,yy,z)],('P2','P3','P5'),color='cream')
                for k,xx in enumerate((u-a,u+a)):
                    poly(f'rear-cross-slope-{j}-{k}','roof',[(xx,yy,H-.09),(u,yy,z),(u,roof_y,z)],('P2','P3','P5'),color='ash')
        # Decks are discrete and elevated. No continuous terrace from shadow.
        decks=[(-6.20,-3.08),(-.1,2.85),(5.15,8.12)] if v else [(-6.20,8.12)]
        if c>=3:decks=[(-8.52,-5.80),(-4.52,-1.98),(.82,3.55),(5.14,8.52)]
        for j,(a,b) in enumerate(decks):
            z=2.23; yy=Y+(1.45 if (t and j==1) else 1.64)
            box(f'deck-{j}','platform',(a,Y,z-.18),(b,yy,z),('P2','P3','P5'),tag='assumed',color='wood')
            if not v:
                box('wrong-continuous-base','wall',(a,Y,0),(b,yy,z-.18),('P2',),tag='assumed')
            else:
                for k,x in enumerate((a+.15,b-.15)):
                    box(f'deck-post-{j}-{k}','support',(x-.08,yy-.20,0),(x+.08,yy-.04,z-.18),('P2','P3','P5'),tag='deduced',color='wood')
                if j!=1 or c>=3:
                    box(f'privacy-separator-{j}','wall',(b-.08,Y,0 if c>=3 and j%2==0 else z),(b,yy,z+1.51),
                        ('P2','P5','P6') if c>=3 else ('P2','P5'),tag='assumed')
                if stage>=5:
                    for k in range(9):
                        x=a+(b-a)*k/9
                        box(f'deck-baluster-{j}-{k}','frame',(x,yy-.037,z),(x+.034,yy+.018,z+.74),('P2','P3','P5'),color='wood')
                    box(f'deck-front-rail-{j}','beam',(a,yy-.063,z+.73),(b,yy+.035,z+.80),('P2','P3','P5'),color='wood')
    if t and stage>=4:
        # The near terminating hip is not one plain plane. P1 and P5 show
        # a larger crossing ridge; do not model several houses from its valleys.
        center=-X+1.12
        zridge=E-.16
        end=Y+.20
        low=H-.04
        span=2.16
        side_limit=-X-.12
        for sign,n in [(-1,'end'),(1,'inboard')]:
            px=max(side_limit,center+sign*span)
            poly('near-crossing-'+n,'roof',[(px,-Y+.21,low),(px,end,low),(center,end-.70,zridge),
                 (center,-Y+.88,zridge)],('P1','P5'),color='ash')
        poly('near-crossing-garden-hip','roof',[(side_limit,end,low),(center+span,end,low),(center,end-.70,zridge)],('P1','P5'),color='ash')
        poly('near-crossing-street-hip','roof',[(side_limit,-Y+.21,low),(center+span,-Y+.21,low),(center,-Y+.88,zridge)],('P1','P5'),color='ash')
    if stage>=6:
        if v:
            for j in range(21):
                u=-ridge+.32+j*(2*ridge-.64)/20
                box(f'roof-vent-{j:02}','frame',(u-.065,-.047,E-.025),(u+.065,.047,E+.042),('P1','P2','P5'),color='ash')
        # No matching real stair/side lot corner: keep it unknown, not filled.
    return dict(id=f'plymouth-{c}-{stage}',spec=dict(width=L,depth=D,height=H,roof=dict(rise=E-H)),meshes=out,
                observations=OBS,unknown=['individual dwelling boundaries','replicable metric slope','invisible street entrance routes','full guard return','exact annex depths','photo P4 target unverified'])

if __name__=='__main__':
    out=Path(sys.argv[1])
    for c in range(4):
        fold=out/f'cycle-{c}';fold.mkdir(parents=True,exist_ok=True)
        for n in range(1,7):
            m=make(n,c);p=fold/f'phase-{n}.json'
            p.write_text(json.dumps(m,indent=2,ensure_ascii=False))
            write_obj(m,p.with_suffix('.obj'))
