"""Editable schematic Bliesgau design-assisted revision; not a photo-only run."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build import Scene, LEVELS, make

# Shared arbitrary design unit (not metres): relative stations digitized from
# the published plan; levels from the transverse design sections, separate from photos.
X=lambda p:(p-300)*.015-11.63
Y=lambda p:3.55-(p-372)*.015
UP,LOW=0.,-.435
RIDGE=-.15
RIDGE_Z=3.01
P=('Plan Roman Morschett','Coupe 01–03')
S=('Élévation sud','G01','G12')
N=('Plan Roman Morschett','G06','G08')
M=300,1768
A,B=355,1008
E=1236
NORTH=372
SOUTH=785

def make_assisted(stage):
    if not 1<=stage<=6:
        raise ValueError('invalid phase')
    q=Scene();b=q.box;f=q.face;w=q.wall
    def box(name,role,l,r,north,south,z0,z1,src=P,mat='wood',status='design-assisted'):
        b(name,role,X(l),X(r),Y(south),Y(north),z0,z1,src,mat,status)
    def roofz(y):
        return RIDGE_Z-(.22 if y>RIDGE else .215)*abs(y-RIDGE)
    def roof(name,l,r,y0,y1):
        q.wedge(name,'roof',X(l),X(r),y0,y1,roofz(y0)-.12,roofz(y1)-.12,
                roofz(y0),roofz(y1),S,'roof','design-assisted')
    roof('north-roof',*M,RIDGE,Y(A))
    roof('south-roof-short',M[0],E,Y(861),RIDGE)
    roof('south-roof-deep',E,M[1],Y(B),RIDGE)
    if stage==1:
        box('main-conditioning-mass','wall',626,1738,NORTH,SOUTH,UP,2.10,P,'timber')
        box('living-wing-mass','wall',1413,1738,SOUTH,932,LOW,1.77,P,'timber')
    if stage>=2:
        box('upper-floor','floor',626,1738,372,690,-.17,UP,P,'inside')
        box('upper-floor-garden','floor',626,1413,690,785,-.17,UP,P,'inside')
        box('living-floor','floor',1413,1738,690,932,LOW-.19,LOW,P,'inside')
        # Ground and roadway modeled as connected patches, with no surveyed profile.
        # Locally tie foot of orchard staircase to the first riser at span 1032–1090.
        sections=[
          (300,.106,-.47,-.88,-1.03,-1.36),
          (1032,.104,-.46,-.84,-1.02,-1.35),
          (1413,.438,-.47,-.84,-1.01,-1.33),
          (1768,.438,-.47,-.84,-1.00,-1.31)]
        yy=[Y(149),Y(372),Y(850),Y(992),Y(1230)]
        for col,((l,*nl),(r,*nr)) in enumerate(zip(sections,sections[1:])):
            for i,(y0,y1) in enumerate(zip(yy,yy[1:])):
                mesh=('road-top' if i==0 else 'garden-grade')+f'-{col}-{i}'
                f(mesh,'ground',[(X(l),y0,nl[i]),(X(r),y0,nr[i]),
                    (X(r),y1,nr[i+1]),(X(l),y1,nl[i+1])],P,'grass','assumed')
        for i,((l,zl,*_),(r,zr,*_)) in enumerate(zip(sections,sections[1:])):
            f(f'street-lane-{i}','road',[(X(l),Y(-650),zl),(X(r),Y(-650),zr),
               (X(r),Y(149),zr),(X(l),Y(149),zl)],N,'road','assumed')
        f('orchard-continuation','ground',[(X(300),Y(1230),-1.36),(X(1768),Y(1230),-1.31),
          (X(1768),Y(1900),-1.62),(X(300),Y(1900),-1.68)],P,'grass','assumed')
        for side, l, r, p0, p1, floor, holes in [
          ('street',1738,626,372,372,UP,[(1557,1592, .89,1.34,'square'),(1463,1499,.89,1.35,'square'),
                        (1269,1413,UP,1.95,'entry'),(1137,1172,.89,1.36,'square'),
                        (1043,1079,.89,1.36,'square'),(949,985,.89,1.36,'square')]),
          ('upper-garden',626,1413,785,785,UP,[(697,785,UP,1.89,'paired'),(838,927,UP,1.89,'paired'),
                        (982,1068,UP,1.89,'paired'),(1111,1405,UP,1.94,'slide')]),
          ('living-garden',1413,1738,932,932,LOW,[(1424,1564,LOW,1.43,'slide')]),
          ('storage-garden',335,578,785,785,UP,[]),
          ('storage-west',335,335,662,785,UP,[]),
          ('storage-east',578,578,785,662,UP,[]),
          ('storage-north',578,335,662,662,UP,[]),
          ('carport-return',626,626,372,785,UP,[]),
          ('living-return',1413,1413,932,785,LOW,[(793,923,LOW,1.48,'slide')]),
        ]:
            # Inputs for wall openings are station coordinates along the local wall axis.
            along=(lambda a:abs(X(a)-X(l))) if p0==p1 else (lambda a:abs(Y(a)-Y(p0)))
            if side=='living-return':
                top=1.99
            elif side=='living-garden':
                top=roofz(Y(932))-.13
            else:
                top=roofz(Y(p0))-.14 if p0==p1 else 2.10
            intervals=[]
            if stage>=3:
                for a,c,d,t,k in holes:
                    a,c=sorted([along(a),along(c)])
                    if c-a>.03:
                        intervals.append((a,c,d,t,k))
            w(side,(X(l),Y(p0)),(X(r),Y(p1)),floor,top,intervals,
              N if side in ('street','carport-return') else S,status='design-assisted')
        # Two gables: the north–south opening is only on the east.
        for n,l,p0,p1,base in [('west-gable',335,662,785,2.1),
                                ('body-west-gable',626,372,785,2.10),
                                ('east-gable',1738,372,932,1.87)]:
            x=X(l); y0,y1=Y(p1),Y(p0)
            ys=sorted({y0,y1,*([RIDGE] if y0<RIDGE<y1 else [])})
            for i,(yn,ys_) in enumerate(zip(ys,ys[1:])):
                z=min(base,roofz(yn)-.12,roofz(ys_)-.12)
                if z<roofz(yn)-.119 and z<roofz(ys_)-.119:
                    f(n+f'-{i}','gable',[(x,yn,z),(x,ys_,z),(x,ys_,roofz(ys_)-.12),
                      (x,yn,roofz(yn)-.12)],P,'timber','design-assisted')
        if stage>=3:
            q.oculus_wall('east-office',X(1738),Y(690),Y(372),UP,1.88,
                           Y(564),1.12,.62,('Élévation est','G10'))
        else:
            w('east-office',(X(1738),Y(690)),(X(1738),Y(372)),UP,1.88,[],P)
        w('east-living-end',(X(1738),Y(932)),(X(1738),Y(690)),LOW,1.88,[],P)
    if stage>=4:
        box('raised-gallery','deck',315,1265,785,844,-.108,UP,S)
        box('lower-terrace-front','deck',1090,1745,932,993,LOW-.103,LOW,S)
        box('lower-terrace-inner','deck',1090,1413,844,932,LOW-.103,LOW,S)
        box('lower-terrace-return','deck',1316,1413,785,844,LOW-.103,LOW,S)
        # Repeated transverse concrete supports carry joists, not a closed skirt.
        for i,p in enumerate([332,487,642,797,952,1107,1262,1417,1572,1727]):
            upper=p<=1262
            span=(785,844) if p<1090 else (785,993) if p<1413 else (932,993)
            underside=UP-.108 if upper else LOW-.103
            if p==1107:
                span=(785,844)
            if p==1262:
                span=(785,844)
            box(f'gallery-concrete-bulkhead-{i}','support',p-4,p+4,*span,-.96,underside,S,'footing')
            if p in (1262,1417,1572,1727):
                box(f'lower-concrete-bulkhead-{i}','support',p-4,p+4,
                    844 if p==1262 else 932,993,-1.12,LOW-.103,S,'footing')
            if upper:
                box(f'gallery-column-{i}','support',p-4,p+4,833,841,UP,roofz(Y(837))-.12,S,'edges')
            if p>=1262:
                box(f'lower-column-{i}','support',p-4,p+4,981,989,LOW,roofz(Y(985))-.12,S,'edges')
        box('body-stem-wall','support',626,1090,775,786,-.93,-.17,S,'footing')
        box('living-stem-wall','support',1413,1738,925,937,-1.04,LOW-.19,S,'footing')
        box('carport-apron','floor',327,626,372,661,-.15,UP,N,'footing')
        box('storage-slab','floor',334,579,662,785,-.57,UP,S,'footing')
        for i,(p,y) in enumerate([(332,379),(487,379),(332,607)]):
            box(f'carport-column-{i}','support',p-4,p+4,y-4,y+4,UP,roofz(Y(y))-.12,N,'edges')
        for i,(a,c) in enumerate(zip([332,487,642,797,952,1107],[487,642,797,952,1107,1262])):
            box(f'gallery-bench-{i}','frame',a+4,c-4,823,840,.30,.34,S,'edges')
            box(f'gallery-rail-{i}','frame',a,c,837,839,.60,.625,S,'rail')
    if stage>=5:
        def flight(name,l,r,north,south,base,top,n,src,axis):
            for i in range(n):
                u,v=i/n,(i+1)/n
                lo,hi=base+(top-base)*i/n,base+(top-base)*(i+1)/n
                aa,cc,nn,ss=(l+(r-l)*u,l+(r-l)*v,north,south) if axis=='x' else (l,r,north+(south-north)*u,north+(south-north)*v)
                box(f'{name}-{i}','tread',aa,cc,nn,ss,min(lo,hi)-.067,hi,src,'edges')
        flight('orchard-stair',1032,1090,844,993,-.94,LOW,4,('Plan','Élévation sud','G01'),'x')
        flight('gallery-cross-stair',1265,1316,785,844,UP,LOW,4,('Plan','Élévation sud','G09'),'x')
        flight('interior-split-stair',1413,1454,694,775,UP,LOW,3,('Coupe 01','G15'),'x')
        flight('street-approach-stair',1269,1319,149,322,.28,UP,3,('Plan','Coupe 02'),'y')
        box('street-entry-landing','threshold',1269,1413,322,372,-.08,UP,('Plan','G06'),'footing')
    if stage>=6:
        # Preserve readable deep timber members, eaves, edge joints and shadow gaps.
        for i,x in enumerate(range(322,1751,34)):
            yedge=Y(852 if x<E else 999)
            inner=Y(785 if x<1413 else 932)
            q.wedge(f'visible-rafter-{i}','beam',X(x-2),X(x+2),yedge,inner,
                    roofz(yedge)-.219,roofz(inner)-.219,roofz(yedge)-.118,roofz(inner)-.118,
                    ('G01','G12','G13','Détail laube'),'edges','design-assisted')
        for k,(a,c,ny) in enumerate([(324,1268,838),(1236,1744,986),(327,628,379)]):
            y=Y(ny);z=roofz(y)-.12
            box(f'eaves-timber-beam-{k}','beam',a,c,ny-4,ny+4,z-.14,z+.012,S,'edges')
        for k,(a,c,ny) in enumerate([(300,E,860),(E,1768,1007),(300,1768,355)]):
            z=roofz(Y(ny))
            box(f'gutter-{k}','frame',a,c,ny-1,ny+1,z-.065,z-.006,('G12','G08'),'rail')
        for i,(x,y,base) in enumerate([(1263,984,LOW),(1419,986,LOW),(331,839,UP),(626,379,UP)]):
            box(f'drainpipe-{i}','frame',x-2,x+2,y-2,y+2,base-.29,roofz(Y(y))-.11,S,'rail')
        box('flue','frame',1689,1700,576,586,roofz(Y(580))-.20,roofz(Y(580))+.57,('Élévation sud',),'rail')
        # Introduce slatted seams only on the real projected deck portions.
        for j,y in enumerate(range(792,844,8)):
            box(f'upper-deck-seam-{j}','frame',315,1265,y,y+1,UP+.0004,UP+.004,S,'dark')
        for j,y in enumerate(range(848,993,8)):
            box(f'lower-deck-seam-{j}','frame',1090,1413 if y<932 else 1745,
                y,y+1,LOW+.0004,LOW+.004,S,'dark')
        for i,(l,r,north,south,top,floor,openings) in enumerate([
          (626,1738,372,372,2.06,UP,[(949,985),(1043,1079),(1137,1172),(1269,1413),(1463,1499),(1557,1592)]),
          (335,578,786,786,2.55,UP,[]),
          (626,1413,786,786,2.55,UP,[(697,785),(838,927),(982,1068),(1111,1405)]),
          (1413,1738,933,933,1.77,LOW,[(1424,1564)])]):
            for k,x in enumerate(range(l+4,r-2,9)):
                if any(a<=x<=c for a,c in openings): continue
                # Offset seams out toward the viewer rather than into the wall.
                d=-.25 if i==0 else .25
                box(f'timber-seam-{i}-{k}','frame',x,x+.35,north+d-.02,south+d+.02,
                    floor+.055,min(top,roofz(Y(north))-.16),P,'edges')
    return {'meshes':q.items,'spec':dict(width=22.02,depth=14.9,height=3.0,
        roof={'rise':.8},stage=stage,title=LEVELS[stage-1],scale='relative',
        provenance='design-assisted, not surveyed')}


def main(root):
    for name in ('frozen','assisted'):
        base=root/name; base.mkdir(parents=True,exist_ok=True)
        for i in range(1,7):
            (base/f'phase-{i}.json').write_text(json.dumps(make(i,2) if name=='frozen' else make_assisted(i),
                   indent=2,ensure_ascii=False)+'\n')
        p=base/'phase-6.json'
        (base/'geometry.sha256').write_text(hashlib.sha256(p.read_bytes()).hexdigest()+'\n')

if __name__=='__main__':main(Path(sys.argv[1]))
