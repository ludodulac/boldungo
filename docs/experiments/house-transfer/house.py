"""Public architectural families and type-preserving edits. Units are relative, not surveyed."""
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw

@dataclass(frozen=True)
class Part:
    id:str
    role:str
    provenance:str
    color:tuple
    v:np.ndarray
    f:tuple

F=((3,2,1,0),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7))
def block(name,role,palette,ext,c='assumed'):
    x0,x1,y0,y1,z0,z1=ext
    if not (x0<x1 and y0<y1 and z0<z1):raise ValueError(name)
    return Part(name,role,c,palette,np.array([(x,y,z) for z in (z0,z1) for x,y in
      ((x0,y0),(x1,y0),(x1,y1),(x0,y1))],float),F)

def roof(name,role,palette,x0,x1,y0,y1,base,rise,hold='assumed',ridge='x',hip=0.):
    if ridge=='y':
        p=roof(name,role,palette,y0,y1,x0,x1,base,rise,hold,'x',hip)
        return Part(p.id,p.role,p.provenance,p.color,p.v[:,[1,0,2]],tuple(tuple(reversed(q)) for q in p.f))
    w=x1-x0; ym=.5*(y1+y0)
    v=np.array([(x0,y0,base),(x1,y0,base),(x1,y1,base),(x0,y1,base),
                (x0+w*hip,ym,base+rise),(x1-w*hip,ym,base+rise)],float)
    return Part(name,role,hold,palette,v,((3,2,1,0),(0,1,5,4),(1,2,5),(2,3,4,5),(3,0,4)))

def topology(parts):
    from collections import Counter
    result=[]
    for p in parts:
        e=Counter(tuple(sorted((i,j))) for f in p.f for i,j in zip(f,f[1:]+f[:1]))
        directed=Counter((i,j) for f in p.f for i,j in zip(f,f[1:]+f[:1]))
        volume=sum(float(p.v[q[0]]@np.cross(p.v[j],p.v[k]))/6. for q in p.f for j,k in zip(q[1:],q[2:]))
        result.append({'id':p.id,'role':p.role,'provenance':p.provenance,
                       'watertight_component':all(x==2 for x in e.values()) and all(directed[i,j]==directed[j,i] for i,j in e) and volume>0})
    return result

def write_obj(parts, dest):
    p=Path(dest);p.parent.mkdir(parents=True,exist_ok=True)
    obj=['# Model provisional; geometry in relative units','mtllib materials.mtl']; mtl=[]; offset=1
    for part in parts:
        obj += [f'o {part.id}__{part.provenance}',f'# role: {part.role}',f'usemtl {part.id}']
        obj += [f'v {x:.7g} {y:.7g} {z:.7g}' for x,y,z in part.v]
        obj += ['f '+' '.join(str(i+offset) for i in q) for q in part.f]
        mtl += [f'newmtl {part.id}','Kd '+' '.join(str(x/255.) for x in part.color),'']
        offset+=len(part.v)
    p.write_text('\n'.join(obj)+'\n');p.with_name('materials.mtl').write_text('\n'.join(mtl)+'\n')

def draw(parts,K,R,t,size,base=None,opacity=230,select=None):
    im=Image.new('RGB',size,'#1d2b37') if base is None else base.copy()
    d=ImageDraw.Draw(im,'RGBA')
    entries=[]
    for P in parts:
        if select and P.role not in select:continue
        X=P.v@R.T+t
        px=X@K.T;coords=px[:,:2]/px[:,2,None]
        for q in P.f:
            idx=np.asarray(q)
            if (X[idx,2]<1e-4).any():continue
            n=np.cross(X[idx[1]]-X[idx[0]],X[idx[2]]-X[idx[0]])
            if n@X[idx[0]]>=0:continue
            rgb=tuple(int(c*(.63+.37*abs(n@[.34,-.42,-.8])/max(1e-9,np.linalg.norm(n)))) for c in P.color)
            entries.append((float(X[idx,2].mean()),[tuple(v) for v in np.clip(coords[idx],-25000,25000)],rgb))
    for _,px,c in sorted(entries,reverse=True):
        d.polygon(px,fill=(*c,opacity),outline=(255,254,233,200) if base is not None else None)
    return im

def envelope(parts, roles, K,R,t,size):
    from PIL import Image,ImageDraw
    mask=Image.new('1',size);d=ImageDraw.Draw(mask)
    for p in parts:
        if p.role not in roles:continue
        x=p.v@R.T+t
        if (x[:,2]<1e-5).any():continue
        uv=x@K.T;uv=np.clip(uv[:,:2]/uv[:,2,None],-25000,25000)
        for q in p.f:d.polygon([tuple(uv[k]) for k in q],fill=1)
    return np.asarray(mask)

def prism_x(name,role,palette,a,b,yz,prov='assumed'):
    """Convex CCW y-z profile, swept through finite x."""
    n=len(yz)
    out=np.array([(x,y,z) for x in (a,b) for y,z in yz],float)
    f=(tuple(range(n-1,-1,-1)),tuple(range(n,2*n)),
       *( (i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)))
    return Part(name,role,prov,palette,out,f)

def roof_skin(name,palette,x0,x1,y0,y1,z,rise,thickness):
    mid=(y0+y1)/2.
    # Two independent roof solids. Lower/upper offsets are vertical.
    return [
     prism_x(name+'_front','roof',palette,x0,x1,
         [(y0,z-thickness),(mid,z+rise-thickness),(mid,z+rise),(y0,z)],'inferred'),
     prism_x(name+'_back','roof',palette,x0,x1,
         [(mid,z+rise-thickness),(y1,z-thickness),(y1,z),(mid,z+rise)],'inferred')]

def ring(name,role,c,x,y,lo,hi,r0,r1,provenance='inferred',n=16):
    ze=[(lo,r0),(hi,r1)];theta=np.arange(n)*np.pi*2/n
    vv=np.array([(x+r*np.cos(a),y+r*np.sin(a),z) for z,r in ze for a in theta])
    f=[tuple(range(n-1,-1,-1)),tuple(range(n,2*n))]
    f += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    return Part(name,role,provenance,c,vv,tuple(f))

A=(218,203,177); WOOD=(87,64,49); THATCH=(115,95,75); ROOF=(91,103,112)
GLASS=(149,183,181); WHITE=(230,229,220); STONE=(154,145,132); RED=(155,97,77)
def make(scene, detailed=True):
    p=[]
    def b(n,r,c,e,s='inferred'):p.append(block(n,r,c,e,s))
    def g(n,r,c,*e,**kw):p.append(roof(n,r,c,*e,**kw))
    def win(n,x,z,w,h,y=-.04,kind='window'):
        b(n,kind,GLASS,(x-w/2,x+w/2,y-.025,y,z,z+h),'observed_location')
    def ground(x,y):
        b('ground_context','ground',(109,124,96),x+y+(-.28,0),'assumed')
    if scene=='thatch':
        w,d,h=12.,4.8,2.1
        b('wing_wall','walls',A,(0,w,0,d,.50,h))
        b('wing_socle','base',STONE,(0,w,0,d,0,.50))
        if not detailed:
            b('block_roof_proxy','roof',THATCH,(0,w,0,d,h,h+2.55),'baseline')
            return p
        p.extend(roof_skin('long_thatch',THATCH,-.35,w+.35,-.32,d+.32,h+.11,2.55,.18))
        p.append(prism_x('visible_gable','walls',RED,w-.06,w,[(0,h),(d,h),(d/2,h+2.31)],'inferred'))
        b('left_older_wing','walls',A,(-5.1,.10,.55,4.9,0,2.25))
        p.extend(roof_skin('older_wing_thatch',THATCH,-5.4,.15,.25,5.15,2.37,2.20,.17))
        win('right_wing_window_a',1.80,.82,.95,.75)
        win('right_wing_window_b',6.82,.85,1.14,.77)
        win('low_door',3.5,.48,.7,1.3,kind='door')
        win('left_window_a',-3.74,.65,.82,.70,y=.52)
        win('left_window_b',-1.65,.78,.85,.67,y=.52)
        for i,x in enumerate((.66,6.08,10.18)):
            b(f'brick_chimney_{i+1}','chimney',RED,(x-.28,x+.28,2.30,2.82,4.06,5.30),'observed_location')
        for i,x in enumerate((.50,2.7,4.49,7.53,9.18,11.50)):
            b(f'timber_front_{i+1}','joinery',WOOD,(x-.038,x+.038,-.045,0,.52,h),'assumed')
        b('front_timber_beam','joinery',WOOD,(0,12,-.06,0,1.97,2.08),'assumed')
        ground((-6.4,14),(-1.3,6.5))
    elif scene=='gable':
        w,d,h=6.4,7.6,6.3
        b('house_two_storeys','walls',A,(0,w,0,d,.65,h))
        b('foundation_masonry','base',STONE,(0,w,0,d,0,.65))
        if not detailed:
            b('brick_proxy_roof','roof',ROOF,(0,w,0,d,h,h+2.3),'baseline')
            return p
        g('main_roof','roof',ROOF,-.18,w+.17,-.22,d+.20,h,2.,hold='inferred',ridge='x',hip=.12)
        g('front_cross_gable','roof',(178,180,167),2.1,w+.09,-.25,2.6,h+.04,2.29,hold='inferred',ridge='y')
        p.append(ring('round_front_turret','turret',(208,204,182),1.02,-.05,3.8,8.15,.99,.99))
        p.append(ring('conical_turret_roof','roof',ROOF,1.02,-.05,8.15,10.4,1.18,.082))
        win('upper_turret_opening',1.02,6.52,.40,.96,y=-1.05)
        win('upper_wall_window',3.18,4.26,.68,1.48)
        win('upper_wall_pair',5.04,4.27,1.02,1.52)
        win('gable_window',4.22,6.60,.62,.9,y=-.28)
        win('ground_window',2.93,1.34,.9,1.95)
        win('entry_door',4.72,.87,.96,2.60,kind='door')
        b('porch_plinth','platform',STONE,(-.87,w+.85,-2.36,.15,.0,.90))
        b('porch_roof','porch_roof',(84,99,102),(-1.,w+.96,-2.40,.17,3.82,4.02))
        for i,x in enumerate((-.77,.51,2.15,3.80,6.13,7.07)):
            b(f'porch_post_{i+1}','post',WHITE,(x-.065,x+.065,-2.24,-2.11,.90,3.82),'observed_location')
        for i in range(5):
            b(f'entry_tread_{i+1}','step',STONE,(3.7,6.04,-3.22+i*.2,-3.02+i*.2,0,(i+1)*.178),'inferred')
        ground((-1.4,8.2),(-3.73,9.5))
    elif scene=='glass':
        w,d,h=14.5,6.7,3.72
        if not detailed:
            b('opaque_house_proxy','walls',WHITE,(0,w,0,d,0,h),'baseline')
            return p
        b('thin_roof_slab','roof',WHITE,(-.12,w+.12,-.11,d+.1,h-.14,h))
        b('living_floor_elevated','platform',WHITE,(0,w,0,d,1.03,1.17))
        b('lower_terrace_slab','platform',WHITE,(-2.70,7.2,-4.40,-.15,.47,.66))
        b('vertical_service_core','service',(159,132,108),(5.15,8.9,2.2,4.7,1.17,h-.14),'assumed')
        for side,y in [('front',.12),('back',d-.12)]:
            for i,(l,r) in enumerate(zip((2.72,4.9,7.2,9.5,11.8),(4.9,7.2,9.5,11.8,14.4))):
                b(f'{side}_glazed_bay_{i+1}','glass',GLASS,(l+.02,r-.02,y-.02,y+.02,1.19,h-.15),'inferred' if side=='front' else 'assumed')
            for i,x in enumerate((.74,4.95,9.31,13.61)):
                b(f'{side}_column_{i+1}','post',WHITE,(x-.055,x+.055,y-.08,y+.035,-.01,h-.14),'observed_location' if side=='front' else 'assumed')
        for x,side in [(2.72,'entrance'),(14.4,'east')]:
            b(side+'_glazed_return','glass',GLASS,(x-.018,x+.018,.12,d-.12,1.19,h-.15),'inferred')
        for i,x in enumerate((-2.5,2.2,6.98)):
            b(f'terrace_pier_{i+1}','post',WHITE,(x-.08,x+.08,-4.30,-4.14,-.01,.47),'assumed')
        for i in range(4):
            b(f'middle_stair_tread_{i+1}','step',WHITE,(.8,4.3,-1.30+i*.31,-.99+i*.31,.65,.65+.13*(i+1)),'inferred')
        for i in range(4):
            b(f'bottom_stair_tread_{i+1}','step',WHITE,(2.75,6.88,-5.79+i*.348,-5.442+i*.348,0,.165*(i+1)),'inferred')
        ground((-3.9,w+1.0),(-6.60,d+.79))
    else: raise KeyError(scene)
    return p
