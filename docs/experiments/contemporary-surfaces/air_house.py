"""Five ground-level colour photographs, read manually. No plans or dimensions."""
import json,sys
from pathlib import Path
import numpy as np
from brickhouse.vision.building_mass import write_obj, _wall_polygons
from brickhouse.vision.bounded_surface_relations import Surface, inspect_surface_seams

OBS={
"P1":["rectangular overroof behind foliage","horizontal boards form the outer screen; a dark inset aperture behind it","aperture not in screen plane","long open lattice independent of the inner shell","low supports; dark underside not solid cladding","warm narrow boards, pale shell"],
"P2":["flat broad canopy distinct from the white panelled box","pale side return at about right angle to rear screen","plain white side face, no exterior openings resolved","timber outer beam, slender steel supports, projecting deck","board path meets deck at its end; underdeck shadow retained","panel seams are finish, not façade breaks"],
"P3":["flat canopy above central sheltered recess","two perpendicular planes: pale side and darker long front","sliding glazed frontage set back; smaller dark door right of opening","deck and canopy wrap; columns follow their outside line","approach from foreground to short turn; rail edge differs from wall plane","joists overhead, wood exterior, dark recess"],
"P4":["long flat beam, straight edge; thin separate inner box line","long glazing setback, pale wing protrudes near right","at least three glazed bays and narrow dark door adjacent to pale projection","open deck, layered wood, steel posts bearing on pads","ramp runs across frontage, ascends from right; near slab underside visible","ramp rails descend independently of fascia"],
"P5":["canopy meets tall end screen and continuous roofline","east screen is vertical slats, unlike horizontal rear screen","small end of pale projection, slats do not mean blank wall","full-height vertical timber screen; covered balcony remains open out front","timber ramp slopes to path, left upper threshold; pads below deck","vertical grooves and exposed underside show separate pieces"]
}
palette=dict(wood=(.69,.49,.30),side=(.76,.75,.66),inside=(.245,.24,.221),
             slate=(.40,.43,.45),glass=(.41,.45,.43),ground=(.43,.47,.35))

def make(stage,cycle):
    assert 1<=stage<=6
    v=cycle>0; fix=cycle>1
    W,D=10.,6.4 if v else 5.85
    X=5.; FY=-D/2; RY=D/2
    floor=.57 if v else .40
    roof=3.63 if v else 3.78; walltop=3.18 if v else roof-.13
    y0=-.69 if v else FY+.23
    xlo,xhi=-4.05,4.62
    out=[]
    def mesh(name,role,verts,faces,src,tag='deduced',color='wood'):
        out.append(dict(id=name,role=role,vertices=verts,faces=faces,evidence=list(src),status=tag,color=palette[color]))
    def box(n,r,lo,hi,src,**kw):
        x,y,z=lo;a,b,c=hi
        assert min(a-x,b-y,c-z)>0,(n,lo,hi)
        vs=[(x,y,z),(a,y,z),(a,b,z),(x,b,z),(x,y,c),(a,y,c),(a,b,c),(x,b,c)]
        mesh(n,r,vs,[[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]],src,**kw)
    def face(n,r,verts,src,**kw): mesh(n,r,verts,[list(range(len(verts)))],src,**kw)
    foot=floor if stage>=2 else .0
    def host(n,a,b,tag='deduced',color='side',cuts=(),src=('P2','P3','P4')):
        if stage<3:cuts=()
        non=[(u-w/2,u+w/2,s-foot,s+h-foot) for u,w,s,h,_ in cuts]
        faces=list(_wall_polygons(a,b,walltop-foot,non))
        mesh(n,'wall',[(x,y,z+foot) for poly in faces for x,y,z in poly],
             [[4*i+j for j in range(4)] for i in range(len(faces))],src,tag,color)
        T=np.asarray(b)-a; span=np.linalg.norm(T); T=T/span; N=np.array([-T[1],T[0]])
        for i,(u,w,s,h,typ) in enumerate(cuts):
            # Inset panel is transparent by interpretation, not a physical void.
            # Door is left open in model to test the route only as a hypothesis.
            name=n+f'-{typ}-{i}'
            def xyz(u,z,depth=.038):
                pt=np.array(a)+T*u+N*depth
                return float(pt[0]),float(pt[1]),z
            if typ!='door':
                face(name,'window',[xyz(u-w/2,s),xyz(u+w/2,s),xyz(u+w/2,s+h),xyz(u-w/2,s+h)],src,color='glass')
            for px,j in [(u-w/2,'L'),(u+w/2,'R')]:
                face(name+'-jamb-'+j,'frame',[xyz(px,s,0),xyz(px,s,.06),xyz(px,s+h,.06),xyz(px,s+h,0)],src,color='inside')
            if stage==6 and typ=='window':
                for d in (-.03,.03):
                    face(f'{name}-center-{d}','frame',[xyz(u+d,s,.012 if cycle>=3 else .038),xyz(u+d+.06,s,.012 if cycle>=3 else .038),xyz(u+d+.06,s+h,.012 if cycle>=3 else .038),xyz(u+d,s+h,.012 if cycle>=3 else .038)],src,color='inside')
    fcuts=[(1.05,1.39,floor+.09,1.62,'window'),(2.69,1.60,floor+.09,1.62,'window'),(4.39,1.59,floor+.09,1.62,'window')]
    doorx=1.77 if fix else 2.45
    fcuts.append((doorx-xlo,.92,floor,1.94,'door'))
    host('core-front',(xlo,y0),(xhi,y0),color='inside',cuts=fcuts,src=('P3','P4'))
    host('core-west',(xlo,RY-.22),(xlo,y0),src=('P2','P3'))
    host('core-east',(xhi,y0),(xhi,RY-.22),src=('P5',),tag='assumed')
    host('core-rear',(xhi,RY-.22),(xlo,RY-.22),tag='assumed',src=('P1',))
    box('enclosed-core-roof','roof',(xlo,y0,walltop),(xhi,RY-.22,walltop+.09),('P2','P3','P4'),color='inside')
    box('outer-canopy','roof',(-X,FY,roof-.19),(X,RY,roof),('P1','P2','P3','P4','P5'))
    if stage>=2:
        box('outside-deck','platform',(-X,FY,floor-.22),(X,RY,floor),('P2','P3','P4','P5'))
        box('ground-reference','floor',(-6.6,-5.7,-.07),(6.4,4.3,0),('P2','P4','P5'),color='ground',tag='assumed')
    if stage>=4:
        # Keep the pale projection independent of the full-length screen.
        wingx=2.90 if fix else 3.18
        wingy=-1.85 if fix else -1.32 if v else FY+.12
        box('front-right-pale-projection','wall',(wingx,wingy,floor),(xhi,y0+.018,walltop),('P3','P4','P5'),color='side')
        if not v:
            box('early-screen-filled','wall',(4.84,FY,floor),(X,RY,roof-.19),('P5',),tag='assumed')
            box('early-solid-skirt','wall',(-X,FY,0),(X,RY,floor-.22),('P2',),tag='assumed',color='inside')
        else:
            for j in range(16):
                z=floor+.14+j*(roof-.19-floor-.18)/16
                box(f'rear-louvre-{j:02}','frame',(-X,RY-.07,z),(X,RY+.06,z+.095),('P1','P2'))
            for j in range(6):
                x=-X+j*(2*X-.09)/5
                box(f'rear-screen-post-{j}','support',(x,RY-.12,floor),(x+.09,RY-.027,roof-.19),('P1','P2'))
            for j in range(31 if fix else 27):
                y=FY+j*(RY-FY-.11)/(30 if fix else 26)
                box(f'east-louvre-{j:02}','frame',(X-.12,y,floor),(X+.018,y+.059,roof-.19),('P5',))
            if fix:
                box('east-screen-front-upright','support',(X-.13,FY-.02,floor),(X+.055,FY+.145,roof-.19),('P5',))
            # Board edge and exposed steel posts mark a frame, not an enclosed wall.
            for j,(x,y) in enumerate([(-4.94,FY+.09),(1.05 if fix else -.15,FY+.09),(4.92,FY+.09),(-4.94,-.48)]):
                box(f'canopy-post-{j}','support',(x-.026,y-.026,floor),(x+.026,y+.026,roof-.19),('P2','P3','P4','P5'),color='slate')
            for j,(x,y) in enumerate([(-4.7,FY+.10),(-1.65,FY+.12),(2.77,FY+.24),(4.7,-2.36),(-4.56,2.25),(4.31,2.50)]):
                box(f'under-deck-bearing-{j}','support',(x-.16,y-.15,0),(x+.16,y+.15,floor-.22),('P2','P3','P4'),tag='assumed',color='slate')
    if stage>=5:
        if v:
            # Use two route surfaces: incline from low right to raised left,
            # then a level turn across the width of the deck to the access door.
            xa,xb=(-2.32,4.88) if fix else (-1.88,4.78)
            yl,yh=FY-.95,FY-.02
            pf=[(xa,yl,floor),(xb,yl,.035),(xb,yh,.035),(xa,yh,floor)]
            face('access-ramp','ramp',pf,('P3','P4','P5'))
            if cycle>=3:
                bottom=[(x,y,max(.002,z-.13)) for x,y,z in pf]
                for i in (0,2):
                    j=(i+1)%4
                    face(f'ramp-edge-trim-{i}','frame',[pf[i],pf[j],bottom[j],bottom[i]],('P5','P6'))
                face('ramp-board-under','platform',bottom,('P5','P6'))
            box('turning-landing','landing',(xa-.88,yl,floor-.15),(xa, FY+.24,floor),('P4','P5'))
            box('approach-low','floor',(xb-.035,yl-.9,0),(xb+.81,yh+.10,.035),('P3','P4','P5'))
            for y in (yl+.045,yh-.05):
                for i in range(7):
                    tx=xa+(xb-xa)*i/6
                    z=floor+(0.035-floor)*i/6
                    box(f'rail-upright-{i}-{y:.2f}','support',(tx-.022,y-.021,z),(tx+.022,y+.021,z+.91),('P4','P5'),color='slate')
                face(f'rail-upper-{y:.2f}','frame',[(xa,y,floor+.895),(xb,y,.93),(xb,y,.97),(xa,y,floor+.935)],('P4','P5'),color='slate')
        else:
            # First reading: no ramp through the frontage, door almost flush
            # with edge. A short stair toward the wall cannot explain P4/P5.
            for j in range(4):
                box(f'early-steps-{j}','platform',(1.2,FY-.95+.30*j,0),(3.1,FY+.06,floor*(j+1)/3),('P4',),tag='assumed')
    if stage>=6:
        if v:
            for j in range(25):
                x=-X+.12+j*.405
                box(f'canopy-joist-{j:02}','beam',(x,FY+.017,roof-.25),(x+.051,RY-.03,roof-.19),('P3','P4','P5'))
            for y in (-2.77,-1.69,1.26):
                box(f'soffit-joist-{y:.2f}','beam',(-4.91,y,roof-.28),(4.91,y+.081,roof-.20),('P3','P4','P5'))
        for fn,z in enumerate([floor+1.23] if stage>=2 else []):
            face(f'pale-match-seam-{fn}','frame',[(xlo-.002,-.05,z),(xlo-.002,RY-.4,z),
                  (xlo-.002,RY-.4,z+.012),(xlo-.002,-.05,z+.012)],('P2','P3'),color='slate')
    if fix and stage>=6:
        # Distinguish the pale curtains behind glazing from the dark frames.
        # Their depth is provisional and they do not fill the access gap.
        for j,(u,w,s,h,typ) in enumerate(fcuts):
            if typ!='window':continue
            for k in range(7):
                x=xlo+u-w/2+.065+k*(w-.13)/6
                box(f'curtain-fold-{j}-{k}','frame',(x-.02,y0+.096,s+.06),(x+.02,y0+.109,s+h-.07),('P3','P4'),color='side',tag='assumed')
        for s in (-1,1):
            box(f'covered-edge-{s}','frame',(s*X-.036,FY,roof-.19),(s*X+.048,RY,roof),('P2','P5'))
    return dict(id=f'air-{cycle}-{stage}',spec=dict(width=W,depth=D,height=roof,roof=dict(rise=0)),meshes=out,
                observations=OBS,unknown=['true structure and dimensions','doors behind rear screen','underdeck shed details','indoor circulation','ramp slope in metres'])

def main(out):
    for c in range(4):
        fold=out/f'cycle-{c}';fold.mkdir(parents=True,exist_ok=True)
        for stage in range(1,7):
            m=make(stage,c)
            (fold/f'phase-{stage}.json').write_text(json.dumps(m,indent=2,ensure_ascii=False))
            write_obj(m,fold/f'phase-{stage}.obj')
if __name__=='__main__':main(Path(sys.argv[1]))
