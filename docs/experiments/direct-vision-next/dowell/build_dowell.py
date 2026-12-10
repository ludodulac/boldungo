"""Public Dowell visual experiment; five public JPEGs, no survey information.
Run with standard Python; output mesh JSON is consumed by render_dowell.py.
Positive x is photo-right in a frontal view; y positive is away from the street.
The image is read by an observer, not by this deterministic mesh builder.
"""
from pathlib import Path
import math, json, sys

OUT=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent
PAL={'wall':(.68,.65,.59),'roof':(.24,.26,.27),'ledge':(.52,.49,.43),'wood':(.31,.28,.24),'base':(.46,.42,.36),'infill':(.21,.26,.29),'post':(.84,.80,.71),'ground':(.47,.47,.43)}
M=[]
def geo(name,role,points,faces,status='deduced',evidence=''):
    M.append(dict(id=name,role=role,vertices=points,faces=faces,status=status,color=PAL[role],evidence=evidence.split()))
def box(name,role,lo,hi,**kw):
    if any(a>=b for a,b in zip(lo,hi)): raise ValueError(name)
    x,y,z=lo; a,b,c=hi
    geo(name,role,[[x,y,z],[a,y,z],[a,b,z],[x,b,z],[x,y,c],[a,y,c],[a,b,c],[x,b,c]],[[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]],**kw)
def bar(name,role,p,q,w,**kw):
    # bars in the plane XZ, along railing axis; angled bars remain editable.
    x,y,z=p; a,b,c=q
    if abs(y-b)>1e-8: raise ValueError(name)
    hz,hx=a-x,c-z; length=math.hypot(hz,hx)
    u,v=w*hx/(2*length),-w*hz/(2*length)
    geo(name,role,[[X+s*u,y+t*w*.5,Z+s*v] for X,Z in [(x,z),(a,c)] for s,t in [(1,1),(1,-1),(-1,-1),(-1,1)]],[[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]],**kw)
def face(name,role,points,**kw): geo(name,role,points,[list(range(len(points)))],**kw)
def hip(name,rect,z,rise,ridge,evidence,short=False):
    a,b,c,d=rect
    corners=[(a,b,z),(c,b,z),(c,d,z),(a,d,z)]
    if not short:
        l=(a+(c-a)*ridge,b+(d-b)/2,z+rise);r=(c-(c-a)*ridge,b+(d-b)/2,z+rise)
        faces=[[0,1,5,4],[1,2,5],[2,3,4,5],[3,0,4]]
    else:
        l=((a+c)/2,b+(d-b)*ridge,z+rise);r=((a+c)/2,d-(d-b)*ridge,z+rise)
        faces=[[0,1,4],[1,2,5,4],[2,3,5],[3,0,4,5]]
    geo(name,'roof',corners+[l,r],faces,evidence=evidence)
def arch_profile(c,w,b,s,r,n=10):
    return [(c-w/2+w*i/n,s+r*math.sqrt(max(0,1-(2*i/n-1)**2))) for i in range(n+1)]
def wall(name,width,z,height,coord,op=(),evidence='',status='deduced',repair=False,finish=False):
    """Build opaque shell only where not cut; jambs, glazing and frames are separate."""
    ranges=[]; cur=-width/2; cuts=[]
    for uid,u,w,b,s,r,role,ev in sorted(op,key=lambda q:q[1]):
        l,rr=u-w/2,u+w/2
        if not (cur<l<rr<width/2 and z<=b<=s and s+r<height):raise ValueError((uid,cur,l,rr,b,s,r,height))
        ranges.append((cur,l))
        arc=arch_profile(u,w,b,s,r)
        cuts.append((l,rr,b,arc))
        if not repair and b>z+1e-8:face(name+'-below-'+uid,'wall',[coord(l,z,0),coord(rr,z,0),coord(rr,b,0),coord(l,b,0)],evidence=evidence)
        for jj,(a,c) in enumerate(zip(arc,arc[1:]) if not repair else ()):
            u0,z0=a;u1,z1=c
            face(name+'-above-'+uid+str(jj),'wall',[coord(u0,z0,0),coord(u1,z1,0),coord(u1,height,0),coord(u0,height,0)],evidence=evidence)
        outline=[(l,b),(rr,b)]+arc[::-1]
        face(uid,'infill' if role!='door' else 'wood',[coord(x,y,.115) for x,y in outline],evidence=ev)
        for j,(aa,cc) in enumerate(zip(outline,outline[1:]+outline[:1])):
            face(uid+'-reveal-'+str(j),'ledge',[coord(*aa,0),coord(*cc,0),coord(*cc,.115),coord(*aa,.115)],evidence=ev)
        if finish:
            halo=arch_profile(u,w+.205,b-.05,s,r+.102)
            for k,((x0,h0),(x1,h1),(x2,h2),(x3,h3)) in enumerate(zip(arc,arc[1:],halo[1:],halo)):
                face(f'{uid}-surround-arch-{k}','ledge',
                     [coord(x0,h0,-.055),coord(x1,h1,-.055),coord(x2,h2,-.055),coord(x3,h3,-.055)],evidence=ev)
            for k,aa in enumerate((l,rr)):
                a1=aa-.102 if k==0 else aa+.102
                face(f'{uid}-surround-upright-{k}','ledge',
                    [coord(aa,b,-.055),coord(a1,b,-.055),coord(a1,s,-.055),coord(aa,s,-.055)],evidence=ev)
            # Faceted fanlight glazing is distinct from the leaf below it.
            face(uid+'-fanlight','infill',[coord(x,y,.10) for x,y in arc],evidence=ev)
            for k,p in enumerate((arc[2],arc[4],arc[6],arc[8])):
                x,y=p
                face(uid+'-fanbar-'+str(k),'post',
                     [coord(u-.013,s,.096),coord(u+.013,s,.096),coord(x+.011,y,.096),coord(x-.010,y,.096)],evidence=ev)
            if role=='door':
                for i,(a,c) in enumerate(((u-w*.235,u-w*.023),(u+w*.023,u+w*.235))):
                    for j,(b0,b1) in enumerate(((b+.14,b+.54),(b+.64,s-.26))):
                        face(f'{uid}-leaf-inset-{i}-{j}','ledge',
                             [coord(a,b0,.101),coord(c,b0,.101),coord(c,b1,.101),coord(a,b1,.101)],evidence=ev)
        if role=='window':
            face(uid+'-sill','post',[coord(l-.06,b-.095,-.065),coord(rr+.06,b-.095,-.065),coord(rr+.06,b-.018,-.065),coord(l-.06,b-.018,-.065)],evidence=ev)
        # window grids and timber fanlight ribs, inset rather than painted.
        for j, t in enumerate((.33,.67) if role=='window' else (.21,.79)):
            g=l+t*w
            face(uid+'-mullion-'+str(j),'post',[coord(g-.019,b+.04,.105),coord(g+.019,b+.04,.105),coord(g+.019,s,.105),coord(g-.019,s,.105)],evidence=ev)
        for j,q in enumerate([s]+([b+.31*(s-b),b+.63*(s-b)] if role=='window' else [])):
            face(uid+'-transom-'+str(j),'post',[coord(l,q-.02,.105),coord(rr,q-.02,.105),coord(rr,q+.02,.105),coord(l,q+.02,.105)],evidence=ev)
    if repair:
        positions=sorted({-width/2,width/2}|{u for _,_,_,arc in cuts for u,_ in arc})
        def roof_at(arc,x):
            for (p,h),(q,k) in zip(arc,arc[1:]):
                if p-1e-8<=x<=q+1e-8:return h+(k-h)*((x-p)/(q-p))
            raise ValueError(x)
        for j,(a,c) in enumerate(zip(positions,positions[1:])):
            mid=(a+c)*.5
            z0=z1=z
            occupied=sorted((b,arc) for l,r,b,arc in cuts if l<mid<r)
            for k,(b,arc) in enumerate(occupied+[(height,None)]):
                if min(b-z0,b-z1)>1e-8:
                    face(f'{name}-cut-face-{j}-{k}','wall',[coord(a,z0,0),coord(c,z1,0),coord(c,b,0),coord(a,b,0)],
                         status=status,evidence=evidence)
                if arc is not None:z0,z1=roof_at(arc,a),roof_at(arc,c)
    else:
        ranges.append((cur,width/2))
        for j,(a,b) in enumerate(ranges):
            face(name+'-bay-'+str(j),'wall',[coord(a,z,0),coord(b,z,0),coord(b,height,0),coord(a,height,0)],status=status,evidence=evidence)
def post(uid,x,y,z0,z1,r):
    n=16
    rings=[(z0,r*1.17),(z0+.11,r*1.17),(z0+.21,r),(z1-.18,r*.82),(z1-.085,r*1.13),(z1,r*1.15)]
    vertices=[(x+radius*math.cos(2*math.pi*i/n),y+radius*math.sin(2*math.pi*i/n),z) for z,radius in rings for i in range(n)]
    faces=[list(reversed(range(n)))]+[[j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i] for j in range(len(rings)-1) for i in range(n)]+[list(range(len(vertices)-n,len(vertices)))]
    geo(uid,'post',vertices,faces,evidence='P1 P4 P5')
def model(st, rev):
    global M
    M=[]
    w=10; d=8.05 if rev else 9.40; e=6.83 if rev else 6.68; a=d/2; x=w/2; h=.71
    pl=3.925 if rev else 4.12; pwidth=3.26 if rev else 3.65; dep=1.36 if rev else 1.75
    front=lambda u,z,t:(u,-a+t,z)
    north=lambda u,z,t:(-x+t,u,z)
    south=lambda u,z,t:(x-t,u,z)
    rear=lambda u,z,t:(u,a-t,z)
    wingd=4.05 if rev else 4.6; wy=a+wingd/2-.025; wx=-x if rev else -x+.48; wr=x-.38; we=3.90 if rev else 4.16
    wing=lambda u,z,t:(wx+t,wy+u,z)
    if st>=2:
        box('socle-principal','base',(-x,-a,0),(x,a,h),evidence='P1 P4')
        box('socle-annexe','base',(wx,a-.04,.01),(wr,a+wingd-.025,h),evidence='P2 P3')
    q=[]
    qwing=[]
    if st>=3:
        for i,k in enumerate((-2.94,2.94) if rev else (-2.67,2.67)):
            q.append((f'fenetre-basse-{i}',k,1.15,1.18,2.91,.54,'window','P1 P4 P5'))
            q.append((f'fenetre-haute-{i}',k,1.10,4.02,5.91,.53,'window','P1 P4 P5'))
        q.extend((('porte-principale',0,1.72,h,3.05,.47,'door','P1 P4 P5'),
                  ('baie-haute-balcon',0,1.10,pl+.035,5.88,.55,'window','P1 P4 P5')))
        for i,u in enumerate((-.06,-1.37,1.31) if rev else (0,-1.36,1.27)):
            qwing.append((f'baie-annexe-{i}',u,.90,h if i==0 else 1.18,2.99,.48,'door' if i==0 else 'window','P2 P3'))
    for tag,width,fn,ops,ev,s in [('front',w,front,q,'P1 P4 P5','observed'),('nord',d,north,[],'P1 P2','observed'),
                                    ('sud',d,south,[],'P5','deduced'),('arriere',w,rear,[],'','unknown')]:
        wall(tag,width,h if st>=2 else .01,e,fn,ops,ev,s,repair=rev,finish=rev and st>=6)
    hip('toiture-principale',(-x-.37,-a-.39,x+.37,a+.39),e+.06,.74 if rev else 1.07,.27,'P1 P2 P5')
    if st>=2:
        for n,bounds in enumerate([((-x-.30,-a-.31,e-.17),(x+.30,-a+.02,e+.06)),((-x-.30,a-.02,e-.17),(x+.30,a+.31,e+.06)),
                    ((x-.02,-a,e-.17),(x+.30,a,e+.06)),((-x-.30,-a,e-.17),(-x+.02,a,e+.06))]):
            box('corniche-'+str(n),'roof',*bounds,evidence='P1 P2 P5')
    wall('annexe-nord',wingd-.05,h if st>=2 else .01,we,wing,qwing,'P2 P3','observed',repair=rev,finish=rev and st>=6)
    for tag,fn,ww in [('annexe-est',lambda u,z,t:((wx+wr)/2+u,a+wingd-.025-t,z),wr-wx),
                      ('annexe-sud',lambda u,z,t:(wr-t,wy+u,z),wingd-.05)]:
        wall(tag,ww,h if st>=2 else .01,we,fn,evidence='',status='unknown')
    hip('toiture-annexe',(wx-.19,a-.05,wr+.19,a+wingd+.18),we+.06,.56 if rev else .66,.20,'P2 P3')
    for n,bounds in enumerate([((wx-.16,a,we-.13),(wx+.02,a+wingd,we+.03)),
                                ((wx,a+wingd-.03,we-.13),(wr,a+wingd+.11,we+.03))]):
        box('rive-annexe-'+str(n),'roof',*bounds,evidence='P2 P3')
    if st>=4:
        box('dalle-balcon','ledge',(-pwidth/2,-a-dep,pl-.21),(pwidth/2,-a+.045,pl),evidence='P1 P4 P5')
        box('emmarchement-front-palier','base',(-pwidth/2,-a-dep,.02),(pwidth/2,-a,h),evidence='P1 P5')
        for n,(px,py) in enumerate([(sgn*(pwidth/2-.24),-a-y) for y in (dep-.22,.27) for sgn in (-1,1)]):
            post('colonne-portique-'+str(n),px,py,h,pl-.21,.142 if rev else .16)
        nstep=3 if rev else 4
        for n in range(nstep):
            y1=-a-dep
            step_h=h/(nstep+1); step_d=.29
            box('marche-entree-'+str(n),'base',(-1.11,y1-step_d*(nstep-n),.01),(1.11,y1,step_h*(n+1)),status='assumed',evidence='P5')
        dc=wy+qwing[0][1]
        pd=.98 if rev else .77
        box('palier-annexe','wood',(wx-pd,dc-.62,h-.105),(wx,dc+.62,h),evidence='P3')
        # Stair faces share a stair run, while each board stays separate; actual back fill is unknown.
        nr=4 if rev else 3
        upper=h; span=.99
        if rev:
            for n in range(nr-1):
                y=dc+.62+(nr-1-n)*.265
                ht=upper*(n+1)/nr
                box(f'giron-sur-cote-{n+1}','wood',(wx-pd,y-.265,ht-.055),(wx-pd+span,y,ht),evidence='P3',status='assumed')
        else:
            for n in range(nr-1):
                xx=wx-pd-(nr-1-n)*.27
                ht=upper*(n+1)/nr
                box(f'giron-sortant-{n+1}','wood',(xx,dc-.51,ht-.062),(xx+.27,dc+.52,ht),evidence='P3',status='assumed')
        if rev:
            # Supports indicated by dark timbers in P3 (geometry provisional).
            for j,sx in enumerate((wx-pd+.04,wx-.08)):
                lo=(sx,dc+.60+(nr-1)*.265,.091)
                hi=(sx,dc+.58,h*(nr-1)/nr-.061)
                q=[(lo[0]-.043,lo[1],lo[2]),(lo[0]+.043,lo[1],lo[2]),
                   (hi[0]+.043,hi[1],hi[2]),(hi[0]-.043,hi[1],hi[2])]
                geo(f'limon-annexe-{j}','wood',q+[(x,y,z-.09) for x,y,z in q],
                    [[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]],evidence='P3',status='assumed')
        for j,sx in enumerate((wx-pd,wx-.055)):
            for k,sy in enumerate((dc-.62,dc+.62)):
                box(f'potelet-annexe-{j}-{k}','wood',(sx-.035,sy-.035,.01),(sx+.035,sy+.035,h+.83),evidence='P3')
        if rev:
            # Outer sloped guard (uncertain terminal lengths).
            rx=wx-pd
            low=(rx,dc+.62+(nr-1)*.265,.80)
            high=(rx,dc+.62,h+.83)
            verts=[(x+X,y,z+Z) for x,y,z in (low,high) for X,Z in [(-.024,-.027),(.024,-.027),(.024,.027),(-.024,.027)]]
            box('potelet-bas-volée','wood',(low[0]-.031,low[1]-.031,.01),
                (low[0]+.031,low[1]+.031,low[2]),evidence='P3',status='assumed')
            geo('rampe-volée-bois','wood',verts,[[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]],evidence='P3',status='assumed')
        for j,z in enumerate((h+.44,h+.83)):
            box(f'rampe-annexe-out-{j}','wood',(wx-pd-.028,dc-.64,z-.035),(wx-pd+.03,dc+.64,z+.027),evidence='P3')
            box(f'rampe-annexe-return-{j}','wood',(wx-pd,dc-.653,z-.035),(wx,dc-.598,z+.027),evidence='P3')
    if st>=5:
        for dx in (-pwidth/2,pwidth/2):
            box('lien-capital-'+str(dx),'ledge',(dx-.035,-a-dep-.045,pl-.17),(dx+.035,-a,pl-.04),evidence='P1 P5')
        for name,xx1,xx2,yy1,yy2 in [('gauche',-pwidth/2,-1.03,-a-dep,-a-.05),('droit',1.03,pwidth/2,-a-dep,-a-.05)]:
            # Solid flat ledgers only; do not model tree/fence as blocking walls.
            box('dalle-sous-portique-'+name,'base',(xx1,yy1,h-.04),(xx2,yy2,h+.015),evidence='P1 P5')
    if st>=6:
        yp=-a-dep+.08; bw=pwidth-.10; z0=pl+.045; z1=pl+.70
        for j in range(6):
            xp=-bw/2+j*bw/5
            box('balcon-potelet-'+str(j),'wood',(xp-.033,yp-.033,pl),(xp+.033,yp+.033,z1+.04),evidence='P1 P4 P5')
        box('balcon-main-courante','wood',(-bw/2-.032,yp-.044,z1-.035),(bw/2+.033,yp+.045,z1+.03),evidence='P1 P4 P5')
        box('balcon-lisse-basse','wood',(-bw/2-.032,yp-.030,z0-.015),(bw/2+.033,yp+.030,z0+.033),evidence='P1 P4 P5')
        for j in range(5):
            f=-bw/2+j*bw/5+.04; g=f+bw/5-.08
            for k in (0,1):
                bar(f'croix-balcon-{j}-{k}','post',(f,yp,(z0,z1)[k]),(g,yp,(z1,z0)[k]),.045,evidence='P1 P4 P5')
        for sgn in (-1,1):
            xx=sgn*bw/2
            box('balcon-retour-'+str(sgn),'wood',(xx-.031,yp,z1-.03),(xx+.031,-a,z1+.028),evidence='P1 P5')
            box('balcon-lisse-retour-'+str(sgn),'wood',(xx-.028,yp,z0-.012),(xx+.028,-a,z0+.036),evidence='P1 P5')
        box('cheminee-principale','base',(-1.89,-.31,e+.05),(-1.44,.28,e+(1.33 if rev else 1.55)),evidence='P2 P5',status='assumed')
        box('cheminee-annexe','base',(-4.25,a+.92,we+.01),(-3.76,a+1.48,we+1.00),evidence='P3',status='assumed')
    return dict(case='Dowell',variant='revised' if rev else 'initial',stage=st,
        spec=dict(width=w,depth=d,height=e,roof=dict(rise=1.1)),
        unknown=['rear face openings', 'interior', 'wing plan across unseen rear', 'exact stair run/riser count', 'flue positions'],
        meshes=M)

if __name__=='__main__':
    mode=sys.argv[2] if len(sys.argv)>2 else 'initial'
    root=OUT/mode
    root.mkdir(exist_ok=True,parents=True)
    for n in range(1,7):
        a=model(n,mode=='revised')
        (root/f'phase-{n}.json').write_text(json.dumps(a,indent=2))
