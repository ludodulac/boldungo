"""Fit moulded LEGO silhouettes on explicitly witnessed, rotatable mount families.

The solver sees curve samples and LDraw meshes. Studs are rear mounts, never
pixels to colour. A result is a digital experiment, not a physical clutch test.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import itertools
from functools import lru_cache
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contour_workshop import trace
from platungo import ROOT, Placement, SHAPES, ROT, load_catalogue, audit
from verify_ldraw import LDrawLibrary, audit_part

UNIT = np.eye(3)
EPS = 1.e-5
PEGS = (0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150, 165, 180,
        195, 210, 225, 240, 255, 270, 285, 300, 315, 330, 345)


@dataclass(frozen=True)
class Piece:
    part: str
    colour: int
    position: tuple
    rotation: tuple = tuple(float(i) for i in UNIT.ravel())


def spin(deg):
    c,s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c,0,s],[0,1,0],[-s,0,c]])


def transfer(part, colour, origin, rotation, loc=(0,0,0), rot=UNIT):
    return Piece(part, colour, tuple(origin+rotation@loc), tuple((rotation@rot).ravel()))


def line(piece):
    fmt=lambda f:f'{f:.8f}'.rstrip('0').rstrip('.') if abs(f)>EPS else '0'
    return ' '.join(('1',str(piece.colour),*(fmt(f) for f in (*piece.position,*piece.rotation)),piece.part+'.dat'))


def export(path, pieces):
    path.write_text('0 PLATUNGO - sculpture experiment\n0 !LDRAW_ORG Unofficial_Model\n'+'\n'.join(map(line,pieces))+'\n')
    read=[]
    for ln in path.read_text().splitlines()[2:]:
        _,col,*f,p=ln.split()
        assert len(f)==12
        xyz,m=np.array(f[:3],float),np.array(f[3:],float).reshape(3,3)
        if not np.all(np.isfinite(xyz)) or not np.allclose(m.T@m,UNIT,atol=2.e-8) or abs(np.linalg.det(m)-1)>2.e-8:
            raise ValueError(f'not a rigid LDraw transform: {ln}')
        read.append((p[:-4],int(col)))
    want=Counter((p.part,p.colour) for p in pieces)
    if Counter(read)!=want:
        raise ValueError('inventaire différent du LDraw')
    with path.with_suffix('.csv').open('w',newline='') as f:
        out=csv.writer(f);out.writerow(('ldraw','color','quantity'))
        out.writerows((p,c,n) for (p,c),n in sorted(want.items()))


@lru_cache(maxsize=256)
def mesh_local(lib, part):
    return np.array(lib.load_part(part+'.dat').triangles)

def triangles(lib, piece):
    return mesh_local(lib,piece.part)@np.reshape(piece.rotation,(3,3)).T+piece.position


def bbox_mesh(lib, piece):
    p=lib.load_part(piece.part+'.dat')
    v=np.array(list(itertools.product(*zip(p.bbox.minimum,p.bbox.maximum))))
    v=v@np.reshape(piece.rotation,(3,3)).T+piece.position
    return np.array((v.min(0),v.max(0)))


def overlap(a,b):
    return np.all(np.minimum(a[1],b[1])-np.maximum(a[0],b[0])>EPS)


def polar_probe(mesh, _nominal_radius, levels, point=(0.,0.,0.), axis=1, start=0.):
    """Count transverse first intersections along 12 offset rays per band.

    Results show the modelled bearing envelope, not load or friction.
    """
    from lego_geometry_engine.core import _ray_triangle_distance
    axes=[k for k in range(3) if k!=axis]
    answer=[]
    origin_center=np.array(point,dtype=float)
    for h in levels:
        ds=[]
        for a in np.arange(12)*math.pi/6+.061:
            d=np.zeros(3);d[axes]=[math.cos(a),math.sin(a)]
            q=origin_center+d*start;q[axis]+=h
            ds.append(start+min((t for tri in mesh if (t:=_ray_triangle_distance(q,d,tri)) is not None),default=float('inf')))
        answer.append([round(x,3) if math.isfinite(x) else None for x in ds])
    return answer


def peg_contract(lib):
    # 20482 peg occupies y=-8..0; flipped underside recess isn't used.
    # Mounted 35480 bottom lies at y=0, with wall at y=-7 mod 8.
    peg=triangles(lib,Piece('20482',0,(0,0,0)))
    carrier=triangles(lib,Piece('35480',15,(10,-8,0)))
    inner=polar_probe(peg,2,[-7.41,-5.66,-4.59])
    outer=polar_probe(peg,4,[-7.41,-5.66,-4.59],start=2.5)
    hole=polar_probe(carrier,4,[-7.41,-5.66,-4.59])
    # The internal hole is 2 LDU, and the exterior lies at 4 LDU.
    a=polar_probe(carrier,4,[-7.41],point=(2,0,0))[0]
    if not all(3.90<=x<=4.05 for seq in hole+outer for x in seq if x is not None) or any(x is None for seq in hole+outer for x in seq):
        raise ValueError(f'carrier bore differs: {hole}')
    if not all(1.90<=x<=2.05 for seq in inner for x in seq if x is not None) or any(x is None for seq in inner for x in seq):
        raise ValueError(f'peg inner ring differs: {inner}')
    if min(x for x in a if x is not None)>=2.2:
        raise ValueError('offset control did not lose coaxial bearing')
    return {'bearing_bore_ldu':hole,'peg_inner_ring_ldu':inner,'peg_outer_ring_ldu':outer,'offset_two_ldu_fails':True}


# Real surface pieces, with origin offset relative to the pair of studs on
# the carrier and depth to the moulded base, from their LDraw meshes.
CAPS={
    '1126':(0,-8,0), '11477':(0,0,0), '29119':(0,0,0),'29120':(0,0,0),
    '63864':(10,-8,0), '50950':(10,-24,0),'2431':(0,-8,0),
    '93273':(0,0,0),'66857':(0,-8,10),'4081b':(10,-8,0),'3068b':(0,-8,10),
    '3069b':(0,-8,0), '24246':(10,-8,0), '3070b':(10,-8,0),
    '98138':(-10,-8,0),'25269':(10,-8,0),
}


QUARTER={'11477','29119','29120','50950','93273','66857'}
ALIGNED_X=np.array([[0,1,0],[-1,0,0],[0,0,1]],float)

def candidate(origin, angle, colour, cap, pegcol, eye=False, reverse=False):

    a=spin(angle)
    o=np.asarray(origin,float)
    bridge=transfer('35480',colour,o+np.array((0,-16,0)),a,(-10,0,0))
    peg=Piece('20482',pegcol,tuple(o+np.array((0,-8,0))))
    if cap=='bar':
        bo=np.asarray(bridge.position)
        sleeve=transfer('4081b',pegcol,bo,a,(10,-8,0))
        bar=transfer('87994',colour,np.asarray(sleeve.position),a,(-30,2,-20),ALIGNED_X)
        return (peg,bridge,sleeve,bar)
    if cap=='oval':
        # The curved top quarters cap a common 3×2 chassis, not raster pixels.
        # Rotate the entire oval as one unit. Arm angles remain physically seated.
        bo=np.asarray(bridge.position)
        span=transfer('3021',pegcol,bo,a,(10,-8,10))
        rim=np.asarray(span.position)
        radii=[(-20,-10,90),(20,-10,0),(-20,10,180),(20,10,270)]
        quarters=tuple(transfer('25269',colour,rim,a,(x,-8,z),spin(q)) for x,z,q in radii)
        zz=-10 if not reverse else 10
        eye_base=transfer('3024',colour,rim,a,(0,-8,zz))
        pupil=transfer('98138',0,rim,a,(0,-16,zz))
        centre=transfer('3070b',colour,rim,a,(0,-8,-zz))
        return (peg,bridge,span,*quarters,eye_base,pupil,centre)
    shift=CAPS[cap]
    if eye and cap!='66857':
        # Distinct moulded pupil and polar-rounded white cap, each on one stud.
        left,right=(('98138',0,(-10,-8,0)),(cap,colour,(10,-8,0))) if not reverse else (
            (cap,colour,(-10,-8,0)),('98138',0,(10,-8,0)))
        pieces=tuple(transfer(k,c,np.asarray(bridge.position),a,v) for k,c,v in [left,right])
    else:
        pieces=(transfer(cap,colour,np.asarray(bridge.position),a,shift,spin(90) if cap in QUARTER else UNIT),)
    return (peg,bridge,*pieces)


@lru_cache(maxsize=256)
def cap_contract(lib, cap, eye=False, reverse=False):
    """Map two physical carrier studs to candidate sockets, rejecting no-seat.
    A cap may cantilever from one seat; no force/load claim is made.
    """
    from lego_geometry_engine.core import _ray_triangle_distance
    geom=mesh_local(lib,cap) @ (spin(90).T if cap in QUARTER else UNIT)
    dx,dy,dz=CAPS[cap]
    if eye: dx=-10 if reverse else 10
    body=geom.reshape(-1,3)
    y=-dy
    if cap != '4081b' and abs(y-float(body[:,1].max()))>EPS:
        return []
    valid=[]
    for x in (-10-dx,10-dx):
        if not body[:,0].min()+5.0<=x<=body[:,0].max()-5.0:continue
        samples=[]
        for dx_,dz_ in ((.1,.2),(3.1,.2),(-2.9,.2),(.1,3.2),(.1,-2.8)):
            q=(x+dx_,y+.05,dz_-dz)
            samples.append(min((v for t in geom if (v:=_ray_triangle_distance(q,(0.,-1.,0.),t)) is not None),default=float('inf')))
        if min(samples)>=4.049: valid.append(x)
        else:return []
    return valid


def role_polygon(path, origin, scale):
    return [((x-origin[0])*scale*20-10,(z-origin[1])*scale*20-10) for x,z in trace(path)]


class Mask:
    """Sampling only to integrate an LDraw mesh's orthographic silhouette."""
    def __init__(self, poly, step=1.5, margin=87):
        p=np.array(poly,float)
        if len(p)<3 or not np.isfinite(p).all():raise ValueError('invalid polygon')
        self.scale=step;self.min=p.min(0)-margin
        self.shape=tuple((np.ceil((p.max(0)+margin-self.min)/step)+1).astype(int))
        self.target=self.poly(p)

    def xy(self,p):
        return [tuple(x) for x in np.rint((np.asarray(p)-self.min)/self.scale).astype(int)]

    def poly(self,poly):
        out=Image.new('1',self.shape,0);ImageDraw.Draw(out).polygon(self.xy(poly),fill=1)
        return np.asarray(out,dtype=bool)

    def mesh_samples(self,meshes):
        # Sparse exact screen samples: a local tile prevents thousands of
        # padded candidates from each allocating the target's full raster.
        pts=np.concatenate(meshes,axis=0)
        u=np.rint((pts[:,:,(0,2)]-self.min)/self.scale).astype(int)
        lo=np.maximum(u.min(axis=(0,1)),0)
        hi=np.minimum(u.max(axis=(0,1)),np.asarray(self.shape)-1)
        if np.any(hi<lo):return np.array([],dtype=int)
        out=Image.new('1',tuple(hi-lo+1),0)
        d=ImageDraw.Draw(out)
        for a,b,c in u-lo:
            if (b[0]-a[0])*(c[1]-a[1])!=(b[1]-a[1])*(c[0]-a[0]):
                d.polygon([tuple(a),tuple(b),tuple(c)],fill=1)
        jj,ii=np.nonzero(np.asarray(out,dtype=bool))
        return (jj+lo[1])*self.shape[0]+ii+lo[0]


def attest_carrier(lib):
    cert=peg_contract(lib)
    # Certify base socket and two carrier studs independently rather than
    # trusting the colour or the procedural role.
    from lego_geometry_engine.core import _ray_triangle_distance
    body=np.array(lib.load_part('20482.dat').triangles)
    samples=[(0.2,0.3),(3.1,0.2),(-2.8,0.2),(0.1,3.0),(0.1,-3.0)]
    floors=[min((v for t in body if (v:=_ray_triangle_distance((x,8.05,z),(0.,-1.,0.),t)) is not None),default=100) for x,z in samples]
    if min(floors)<4.04:
        raise ValueError('peg tile underside is not compatible with a standard stud')
    # Two seats on the oval chassis at z=-10 (the other rim pieces sit over
    # their own stud). This witnesses the regular stud/anti-stud stack.
    oval_shape=type(SHAPES['3024'])(3,2,1,'chassis ovale',True,8)
    audit_part(lib.load_part('3021.dat'),oval_shape)
    for name in ('25269','98138','3070b','3024'):
        audit_part(lib.load_part(name+'.dat'),SHAPES[name])
    collar=polar_probe(mesh_local(lib,'4081b'),4,[-2.8,-1.7,1.3,2.4],point=(0,2,-20),axis=0)
    bar=polar_probe(mesh_local(lib,'87994'),4,[3.1,29.3,58.4])
    shift=polar_probe(mesh_local(lib,'4081b'),4,[-2.8],point=(0,4,-20),axis=0)
    if any(v is None or not 3.90<=v<=4.05 for seq in collar+bar for v in seq) or min(shift[0])>2.2:
        raise ValueError('sleeve and bar geometry changed')
    return cert|{'peg_base_socket_depth_ldu':min(floors),'cap_sockets':{p:cap_contract(lib,p) for p in CAPS},
                 'oval':True,'bar_sleeve_diameter_ldu':8,'bar_offset_two_fails':True}



def pick_project(poly, mounts, caps, lib, colour, peg_colour, obstacles, combo, stages, certificates, eye=False, point=None, stroke=False):
    """Greedy cover with rigid compatible variants; every accepted pose is rechecked.
    Two projections can merit different variants; orientation is not a deformation.
    """
    mask=Mask(poly); want=mask.target.ravel()
    sols={}
    for name,angles,limit in stages:
        modules=[]
        used=set()
        cover=np.zeros_like(want)
        p0,p1=np.array(poly).min(0),np.array(poly).max(0)
        centre=(p0+p1)*.5
        static_lo,static_hi=obstacles
        extra=[]
        options=[]
        count=0
        for anchor in mounts:
            x,y,z=anchor
            if np.linalg.norm(np.maximum(p0-(x,z),(x,z)-p1).clip(0))>48: continue
            for ang,cap,rev in itertools.product(angles,caps,(False,True) if eye else (False,)):
                if cap=='bar':
                    if ('87994',colour) not in combo or ('4081b',peg_colour) not in combo or not certificates.get('4081b'):continue
                elif cap=='oval':
                    if ('3021',peg_colour) not in combo or not all((p,colour) in combo for p in ('25269','3070b','3024')) or ('98138',0) not in combo:continue
                elif (cap,colour) not in combo or not certificates.get(cap):continue
                ps=candidate(anchor,ang,colour,cap,peg_colour,eye,rev)
                count+=1
                # Loose transformed mesh boxes reserve real space.
                boxes=[bbox_mesh(lib,p) for p in ps]
                # Global partition: no body can overlap an already occupied
                # external body except the witnessed exact mount-stud recess.
                bad=False
                for q,(lo,hi) in enumerate(boxes):
                    hits=np.all(np.minimum(static_hi,hi)-np.maximum(static_lo,lo)>EPS,axis=1)
                    if q==0:
                        # Only the exact witnessed seat within its host's top
                        # stud slab is exempt, never a depth or body overlap.
                        host=mounts[anchor]
                        if abs(static_lo[host,1]-(y-4))<EPS and min(static_hi[host,1],hi[1])-max(static_lo[host,1],lo[1])<4+EPS:
                            hits[host]=False
                    if hits.any():bad=True;break
                if bad:continue
                if eye and cap not in ('oval','66857'):
                    if not cap_contract(lib,cap,True,rev) or not cap_contract(lib,'98138',True,not rev):continue
                visible = ps[-1:] if cap=='bar' else (ps[3:] if cap=='oval' else ps[1:])
                mb=mask.mesh_samples([triangles(lib,p) for p in visible])
                benefit=int(np.count_nonzero(want[mb]))
                if benefit<7: continue
                excess=len(mb)-benefit
                pv=None if not eye else next((q for q in ps if q.part=='98138'),None)
                penalty=10000.0 if point is not None and pv is None else (0.0 if point is None else .9*np.linalg.norm(np.array(pv.position)[[0,2]]-point))
                lo=np.min([b[0] for b in boxes],axis=0); hi=np.max([b[1] for b in boxes],axis=0)
                options.append((ps,mb,benefit,excess,penalty,anchor,ang,boxes))
        joint_scores=[]
        for _ in range(limit):
            best=None
            for ps,mb,benefit,excess,penalty,anchor,ang,boxes in options:
                if anchor in used or any(overlap(b,c) for b in boxes for c in extra):continue
                near=int(np.count_nonzero(want[mb]&~cover[mb]))
                score=near-(.52 if stroke else 1.22)*excess-penalty
                if score<=0:continue
                if best is None or score>best[0]: best=(score,ps,mb,anchor,ang,boxes)
            if best is None:break
            score,ps,mb,anchor,ang,boxes=best
            used.add(anchor);cover[mb]=True;modules.append(ps);extra.extend(boxes)
            joint_scores.append({'angle':ang,'at':anchor,'parts':[p.part for p in ps],'gain':round(score,2)})
        u=np.count_nonzero(want|cover)
        sols[name]=(modules,extra,{'tested':count,'feasible':len(options),'sections':joint_scores,
            'target_covered':round(np.count_nonzero(want&cover)/np.count_nonzero(want),4),
            'projection_iou':round(np.count_nonzero(want&cover)/u,4) if u else 0})
    return sols




def evidence(lib, input_file, guide, profile, dest):
    deck=json.loads(input_file.read_text())
    _, base_combo, _=load_catalogue(ROOT/'data/raw')
    base=[Placement(**p) for p in deck['parts']]
    ck=audit(base,base_combo,deck['dims'])
    if not ck['passed']:raise ValueError('base disconnected')
    combo=set()
    with (ROOT/'data/raw/elements.csv').open() as f:
        for row in csv.DictReader(f):combo.add((row['part_num'],int(row['color_id'])))
    cert=attest_carrier(lib)
    for p in set(b.part for b in base):audit_part(lib.load_part(p+'.dat'),SHAPES[p])
    scenes=[Piece(p.part,p.color,p.center(),tuple(ROT[p.q])) for p in base]
    keep=list(scenes)
    # Exposed top studs recorded independently of projected front artwork.
    cols={}
    for b in base:
        s=SHAPES[b.part]
        nx,nz=s.extent(b.q)
        for xx in range(b.x,b.x+nx):
            for zz in range(b.z,b.z+nz):
                key=xx,zz
                if key not in cols or cols[key][0]<b.layer+s.layers:
                    cols[key]=(b.layer+s.layers,b)
    mount={}
    scene_indices={p:i for i,p in enumerate(base)}
    # Conserve the seat of the original cap and replace it with a same-size
    # plate only when its stud is selected. Catalogue aliases stay distinct.
    tile_to_plate={'3070b':'3024','3069b':'3023b','3068b':'3022',
                   '87079':'3020','2431':'3710','6636':'3666'}
    replacement={}
    converted={}
    verified_shapes=set()
    for (x,z),(h,b) in cols.items():
        s=SHAPES[b.part]
        key=(20*x,-8*h,20*z)
        idx=scene_indices[b]
        if s.upper_studs and s.x*s.z==len(tuple(s.contacts(b.q))):
            mount[key]=idx
        target=tile_to_plate.get(b.part)
        if target is None or target not in SHAPES:continue
        target_shape=SHAPES[target]
        if (target_shape.catalogue_id or target,b.color) not in combo:continue
        if s.extent(b.q)!=target_shape.extent(b.q) or s.layers!=target_shape.layers:continue
        if idx not in converted:
            repl=Placement(target,b.color,b.x,b.z,b.layer,b.q,b.role)
            if repl.center()!=b.center():continue
            if target not in verified_shapes:
                audit_part(lib.load_part(target+'.dat'),target_shape)
                verified_shapes.add(target)
            converted[idx]=Piece(target,b.color,repl.center(),tuple(ROT[b.q]))
        replacement[key]=(idx,converted[idx])
        mount[key]=idx
    stationary=np.asarray([bbox_mesh(lib,converted.get(i,q)) for i,q in enumerate(scenes)])
    # Actual geometry separates the old surface Y from the peg's contact.
    # Add virtual-top boxes only for candidates; the tile replaces a single
    # surface piece when selected, not the underlying stud column.
    results={}
    pools={}
    cache=(stationary[:,0,:],stationary[:,1,:])
    if not math.isfinite(profile['scale']) or not 0 < profile['scale'] <= 2:
        raise ValueError('invalid profile scale')
    for f in profile['features']:
        name=f['id'];colour=f['color'];peg=f.get('peg_color',0)
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,40}', name) or name in results:
            raise ValueError('invalid or duplicate feature ID')
        if not isinstance(f['limit'],int) or not 1<=f['limit']<=32:
            raise ValueError('unsupported number of sections')
        if any(cap not in {*CAPS,'oval','bar'} for cap in f['caps']):
            raise ValueError('unsupported moulded section')
        if ('20482',peg) not in combo or ('35480',colour) not in combo:
            raise ValueError(f'invalid catalogue mount: {name}')
        poly=role_polygon(f['path'],guide['origin'],profile['scale'])
        ll=np.array(f['pupil'],float) if 'pupil' in f else None
        if ll is not None:ll=(ll-guide['origin'])*profile['scale']*20-10
        out=pick_project(poly,mount,f['caps'],lib,colour,peg,cache,combo,
                         [('axe',(0,90,180,270),f['limit']),('libre',PEGS,f['limit'])],cert['cap_sockets'],
                         f.get('eye',False),ll,f.get('stroke',False))
        results[name]={k:v[-1] for k,v in out.items()}
        pools[name]=out
        for k,(units,_,_) in out.items():
            if not units:continue
            base_units=[]
            for g in units:
                xyz=(g[0].position[0],g[0].position[1]+8,g[0].position[2])
                idx_r=replacement.get(xyz)
                if idx_r is None:
                    # For a bench, reposition its own stand along each mount.
                    tile=Piece('3024',f.get('stand_color',0),(xyz[0],xyz[1],xyz[2]))
                else:tile=Piece('3024',idx_r[1].colour,(xyz[0],xyz[1],xyz[2]))
                base_units.extend((tile,*g))
            export(dest/f'{name}-{k}.ldr',base_units)
    added=[];occupied=[];changes={}
    for f in profile['features']:
        name=f['id']
        lg=pools[name]['libre'];ax=pools[name]['axe']
        chosen=(lg if lg[-1]['projection_iou']>=ax[-1]['projection_iou'] else ax)
        if not f.get('assemble',True):continue
        for g in chosen[0]:
            boxes=[bbox_mesh(lib,p) for p in g]
            if any(overlap(a,b) for a in boxes for b in occupied):continue
            pos=(g[0].position[0],g[0].position[1]+8,g[0].position[2])
            if pos in replacement:
                idx,p=replacement[pos];changes[idx]=p
            added+=g;occupied+=boxes
        results[name]['selected']=sum(1 for g in chosen[0] if g[0] in added)
    for idx,p in changes.items(): keep[idx]=p
    # Check replaced plates in the complete stack of nominal mounts as well.
    repl_base=[Placement(p.part,base[i].color,base[i].x,base[i].z,base[i].layer,base[i].q,base[i].role)
               if (p:=changes.get(i)) is not None else base[i] for i in range(len(base))]
    if not audit(repl_base,base_combo,deck['dims'])['passed']:raise ValueError('replaced face lost a rear witness')
    export(dest/'visage-articule.ldr',keep+added)
    return {'features':results,'base':ck,'coupons':cert,'integrated_pieces':len(added),'replaced_caps':len(changes),
            'remaining_limit':'Digital geometry and support checks only. The contour foundation, voxel-less vector target and articulated face are distinct. Some backing remains visible.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('ldraw','base','guide','profile','out'):p.add_argument(name,type=Path)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    lib=LDrawLibrary(a.ldraw)
    res=evidence(lib,a.base,json.loads(a.guide.read_text()),json.loads(a.profile.read_text()),a.out)
    (a.out/'sculpt-audit.json').write_text(json.dumps(res,indent=2))
    print(json.dumps({k:v for k,v in res.items() if k!='base'},indent=2))
