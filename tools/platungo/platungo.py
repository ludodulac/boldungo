"""Generate an upright-stud framed, editable LDraw relief from an RGB image."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
# Shared 1:1 Rebrickable-to-LDraw IDs in this tested subset only.
COLORS = (0, 1, 4, 15, 19, 28, 70, 71, 72, 73, 78, 84, 92, 212, 272, 320, 321, 322, 323, 484)


@dataclass(frozen=True)
class Shape:
    x: int
    z: int
    layers: int  # nominal layer budget, one plate is 8 LDraw units
    family: str
    upper_studs: bool
    # In some LDraw files the origin is at the underside, not the top.
    bottom_y: int
    catalogue_id: str | None = None
    origin_xz: tuple[int,int] = (0,0)
    absent: tuple[tuple[int,int],...] = () # local cell indices; conservatively reserve the full rectangle

    def extent(self, q: int):
        return (self.z, self.x) if q % 2 else (self.x, self.z)

    def contacts(self, q):
        for z in range(self.z):
            for x in range(self.x):
                if (x,z) not in self.absent:
                    yield rotate_cell(x,z,q,self.x,self.z)


SHAPES = {
    # All parts are full nominal rectangular footprints; nonrectangular caps
    # reserve the whole footprint for conservative collision checks.
    '41539': Shape(8, 8, 1, 'plaque', True, 8),
    '3031': Shape(4, 4, 1, 'plaque', True, 8),
    '3020': Shape(4, 2, 1, 'plaque', True, 8),
    '3021': Shape(3, 2, 1, 'plaque', True, 8),
    '3022': Shape(2, 2, 1, 'plaque', True, 8),
    '3023b': Shape(2, 1, 1, 'plaque', True, 8, '3023'),
    '3024': Shape(1, 1, 1, 'plaque', True, 8),
    '3666': Shape(6, 1, 1, 'plaque', True, 8),
    '3710': Shape(4, 1, 1, 'plaque', True, 8),
    '3001': Shape(4, 2, 3, 'brique', True, 24),
    '3003': Shape(2, 2, 3, 'brique', True, 24),
    '3010': Shape(4, 1, 3, 'brique', True, 24),
    '3622': Shape(3, 1, 3, 'brique', True, 24),
    '3004': Shape(2, 1, 3, 'brique', True, 24),
    '3005': Shape(1, 1, 3, 'brique', True, 24),
    '3062b': Shape(1, 1, 3, 'cylindre', True, 24),
    '87079': Shape(4, 2, 1, 'tuile', False, 8),
    '3068b': Shape(2, 2, 1, 'tuile', False, 8),
    '3069b': Shape(2, 1, 1, 'tuile', False, 8),
    '3070b': Shape(1, 1, 1, 'tuile', False, 8),
    '2431': Shape(4, 1, 1, 'tuile', False, 8),
    '6636': Shape(6, 1, 1, 'tuile', False, 8),
    '11477': Shape(1, 2, 2, 'pente courbe', False, 0),
    '15068': Shape(2, 2, 2, 'pente courbe', False, 0),
    '50950': Shape(1, 3, 3, 'pente courbe', False, 24),
    '93273': Shape(1, 4, 2, 'pente courbe', False, 0),
    '35480': Shape(2, 1, 1, 'plaque arrondie', True, 8),
    '25269': Shape(1, 1, 1, 'tuile quart ronde', False, 8),
    '98138': Shape(1, 1, 1, 'tuile ronde', False, 8),
    '54200': Shape(1,1,2,'pente angulaire',False,0),
    '85984': Shape(2,1,2,'pente angulaire',False,0),
    '29119': Shape(1,2,2,'courbe échancrée',False,0),
    '29120': Shape(1,2,2,'courbe échancrée',False,0),
    '35787': Shape(2,2,1,'tuile diagonale',False,8,absent=((1,1),)),
    '14719': Shape(2,2,1,'tuile angulaire',False,8,origin_xz=(10,10),absent=((1,1),)),
    '85861': Shape(1,1,1,'anneau',True,8),
    '6141': Shape(1,1,1,'plateau rond',True,8),
    '59900': Shape(1,1,4,'cône',False,24),
    '2877': Shape(2,1,4,'brique striée',False,24),
    '2412b': Shape(2, 1, 1, 'tuile grille', False, 8),
}
PLATES = ('3031', '3020', '3021', '3022', '3666', '3710', '3023b', '3024')
BRICKS = ('3001', '3003', '3010', '3622', '3004', '3005')
TILES = ('87079', '3068b', '6636', '2431', '3069b', '3070b')
SPECIALS = ('15068', '93273', '50950', '11477', '35480', '25269', '98138', '2412b', '3062b')
# canonical rotation around LDraw Y: (x,z) -> (z,-x)
ROT = ((1,0,0,0,1,0,0,0,1), (0,0,1,0,1,0,-1,0,0),
       (-1,0,0,0,1,0,0,0,-1), (0,0,-1,0,1,0,1,0,0))


def rotate_cell(x,z,q,w,h):
    return ((x,z),(z,w-1-x),(w-1-x,h-1-z),(h-1-z,x))[q]


@dataclass(frozen=True)
class Placement:
    part: str
    color: int
    x: int
    z: int
    layer: int
    q: int
    role: str

    def size(self):
        return SHAPES[self.part].extent(self.q)

    def center(self):
        nx, nz = self.size()
        spec=SHAPES[self.part]; ox,oz=spec.origin_xz; t=ROT[self.q]
        return (20*self.x + 10*(nx-1)-t[0]*ox-t[2]*oz,-8*self.layer-spec.bottom_y,
                20*self.z + 10*(nz-1)-t[6]*ox-t[8]*oz)


def load_catalogue(path: Path):
    with (path / 'colors.csv').open(newline='', encoding='utf-8-sig') as file:
        colors = {int(r['id']): r for r in csv.DictReader(file) if int(r['id']) in COLORS}
    wanted={s.catalogue_id or k for k,s in SHAPES.items()}
    combo = {}
    with (path / 'elements.csv').open(newline='', encoding='utf-8-sig') as file:
        for r in csv.DictReader(file):
            if r['part_num'] in wanted and r['color_id'] and int(r['color_id']) in colors:
                combo.setdefault((r['part_num'],int(r['color_id'])),set()).add(r['element_id'])
    with (path / 'parts.csv').open(newline='', encoding='utf-8-sig') as file:
        titles={r['part_num']:r['name'] for r in csv.DictReader(file) if r['part_num'] in wanted}
    return colors, combo, titles


def allowed(combo, part, colour):
    return (SHAPES[part].catalogue_id or part, colour) in combo


def lab(rgb):
    rgb = np.asarray(rgb, dtype=np.float64) / 255.
    lin = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
    xyz = lin @ np.array([[.4124564,.2126729,.0193339],[.3575761,.7151522,.1191920],[.1804375,.0721750,.9503041]])
    xyz /= np.array([.95047,1.,1.08883])
    f=np.where(xyz > (6/29)**3, np.cbrt(xyz), xyz/(3*(6/29)**2)+4/29)
    return np.stack((116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])),axis=-1)


def rgb_tuple(h):
    return tuple(int(h[i:i+2],16) for i in [0,2,4])


def open_crop(source):
    with Image.open(source) as image:
        im=ImageOps.exif_transpose(image).convert('RGB')
        # Short dark horizontal bars, not broad valid dark backgrounds.
        arr = np.asarray(im,dtype=float)
        med = np.median(arr.reshape(arr.shape[0],-1),axis=1)
        low,high=0,len(med)
        while low < min(len(med)*.025,30) and med[low] < 105: low+=1
        while len(med)-high < min(len(med)*.025,30) and med[high-1]<105: high-=1
        if not (low and high<len(med) and med[low]>140 and med[high-1]>140):
            low,high=0,len(med)
        return im.crop((0,low,im.width,high))


def image_zones(source: Path, w: int, h: int, colors, combo, details=()):
    """Fixed palette, broad color classes, connected areas; no external inference.

    Small neutral islands surrounded by warm colors can be eyes/highlights rather
    than sky. This is a geometric/color heuristic, not learned object recognition.
    """
    scaled=ImageOps.fit(open_crop(source),(w,h),method=Image.Resampling.LANCZOS)
    rgb=np.asarray(scaled)
    candidates=[c for c in COLORS if allowed(combo,'3070b',c) and allowed(combo,'3024',c)]
    if not candidates:
        raise ValueError('catalogue has no common available face/backing colours')
    palette=np.array([rgb_tuple(colors[c]['rgb']) for c in candidates])
    dist=lab(rgb)[:,:,None,:]-lab(palette)[None,None,:,:]
    errors=np.sqrt(np.sum((dist*np.array([1.,.85,.85]))**2,axis=-1))
    idx=np.argmin(errors,axis=-1)
    c=np.array(candidates)[idx]
    for x,z,colour,_ in details: c[z,x]=colour
    cool=np.isin(c,(1,73,212,272,321,322,323))
    warm=np.isin(c,(4,19,28,70,78,84,92,320,484))
    dark=np.isin(c,(0,70,72,272,320))
    front=warm|(dark&~cool)
    # Flood-fill likely sky from frame edges. Warm edges remain foreground.
    visited=np.zeros(c.shape, dtype=bool)
    q=deque((r,s) for r in range(h) for s in range(w) if not front[r,s]
            and (r in (0,h-1) or s in (0,w-1)))
    while q:
        r,s=q.popleft()
        if visited[r,s]: continue
        visited[r,s]=True
        for dr,ds in ((0,1),(0,-1),(1,0),(-1,0)):
            y,x=r+dr,s+ds
            if 0<=y<h and 0<=x<w and not visited[y,x] and not front[y,x]:
                q.append((y,x))
    front |= ~visited
    zones=np.where(front, np.where(dark, 'contour', 'sujet'), np.where(cool,'fond','nuage'))
    # Curved detail only on color boundaries; smooth patches use larger tiles.
    edges=np.zeros(c.shape,dtype=bool)
    edges[1:] |= c[1:]!=c[:-1]; edges[:-1] |= c[1:]!=c[:-1]
    edges[:,1:] |= c[:,1:]!=c[:,:-1]; edges[:,:-1] |= c[:,1:]!=c[:,:-1]
    return c, zones, edges, float(errors.min(axis=-1).mean()), rgb


def pack_mask(mask, shapes, combo, color, layer, role, output, x0=0, z0=0, require_full=True):
    """Greedily cover a binary mask with matching physical part/colour pairs."""
    rem = mask.copy()
    H,W=rem.shape
    for part in shapes:
        if not allowed(combo,part,color): continue
        spec=SHAPES[part]
        for q in ([0,1] if spec.x!=spec.z else [0]):
            wx,hz=spec.extent(q)
            # Candidate placements require an occupied upper-left cell.
            # np.argwhere is row-major exactly like the old dense scan.
            for zz,xx in np.argwhere(rem):
                z,x=int(zz),int(xx)
                if z+hz>H or x+wx>W or not rem[z,x]:continue
                s=rem[z:z+hz,x:x+wx]
                if s.all():
                    output.append(Placement(part,color,x+x0,z+z0,layer,q,role))
                    s[:]=False
    if rem.any() and require_full:
        raise ValueError(f'Cannot cover {rem.sum()} cells with allowed {role} parts for colour {color}')
    return mask & ~rem


def build(c, zones, edges, combo, method: str, details=()):
    """Flat control, stepped shallow relief, or curved high relief."""
    if method not in ('flat','stepped','sculpted'):
        raise ValueError(method)
    h,w=c.shape
    W,H=w+4,h+4
    if W%8 or H%8:
        raise ValueError('finished width and height must be multiples of eight studs')
    out=[]
    # One 8x8 layer and a staggered seam-bridging second layer.
    for z in range(0,H,8):
        for x in range(0,W,8):
            out.append(Placement('41539',0,x,z,0,0,'fond-8x8'))
    bx=[0,*range(2,W,4),W]; bz=[0,*range(2,H,4),H]
    for z,Z in zip(bz,bz[1:]):
        for x,X in zip(bx,bx[1:]):
            p,q={(4,4):('3031',0),(4,2):('3020',0),(2,4):('3020',1),(2,2):('3022',0)}[X-x,Z-z]
            out.append(Placement(p,0,x,z,1,q,'contreventement'))
    # Stepped all-LEGO frame, including retainers on every side, with the
    # substrate seam bridging independent of the frame.
    for border,colour,height in ((0,0,4),(1,272,3)):
        mask=np.zeros((H,W),bool)
        mask[border,border:W-border]=mask[H-border-1,border:W-border]=True
        mask[border:H-border,border]=mask[border:H-border,W-border-1]=True
        if height==4:
            pack_mask(mask,('3666','3710','3023b','3024'),combo,colour,2,'cadre-entretoise',out)
        pack_mask(mask,BRICKS,combo,colour,2+(height-3),'cadre-corps',out)
        pack_mask(mask,TILES,combo,colour,2+height,'cadre-tuiles',out)
    if method=='flat':
        for z,x in np.ndindex(c.shape):
            out.append(Placement('3070b',int(c[z,x]),x+2,z+2,2,0,'surface'))
        return out
    # Lower seat under all coloured caps. No dark backing through seams.
    top=np.where(zones=='sujet',3 if method=='sculpted' else 2,
                 np.where(zones=='contour',2,np.where(zones=='nuage',1,0)))
    # Sculpted includes rounded caps and ridges chosen along interfaces.
    occupied=np.zeros_like(c,dtype=bool)
    if method=='sculpted':
        for x,z,colour,p in details:
            occupied[z,x]=True
            out.append(Placement(p,colour,x+2,z+2,3+int(top[z,x]),0,'repere-guide'))
        for p in SPECIALS:
            spec=SHAPES[p]
            for z,x in np.ndindex(c.shape):
                colour=int(c[z,x])
                if occupied[z,x] or not allowed(combo,p,colour):continue
                zone=zones[z,x]
                if p in ('15068','93273','50950','11477') and zone not in ('sujet','contour'):
                    continue
                if p in ('35480','98138') and zone not in ('fond','nuage'):
                    continue
                if p=='25269' and zone not in ('sujet','contour','nuage'):continue
                if p=='2412b' and colour not in (19,28,70,84):continue
                if p=='3062b' and (zone!='nuage' or (x*7+z*13)%11!=0):continue
                if p in ('35480','98138') and (x*5+z*7)%7 not in (0,1):continue
                if p=='25269' and (x*3+z*2)%5 not in (0,):continue
                if p=='2412b' and (x*5+z)%8!=0:continue
                if not edges[z,x] and p not in ('2412b','93273'):continue
                # Orient the high-to-low transition toward lower visible ground.
                # 11477/15068 descend toward local -Z; 93273 is symmetric.
                trials=[]
                for q in range(4):
                    nx,nz=spec.extent(q)
                    if z+nz>h or x+nx>w:continue
                    s=(slice(z,z+nz),slice(x,x+nx))
                    if occupied[s].any() or not (c[s]==colour).all() or not (top[s]==top[z,x]).all():continue
                    if p in ('11477','15068','25269'):
                        dz,dx=((-1,0),(0,-1),(1,0),(0,1))[q]
                        zz=z+(nz-1 if dz>0 else 0)+dz
                        xx=x+(nx-1 if dx>0 else 0)+dx
                        drop=int(top[z,x]-(top[zz,xx] if 0<=zz<h and 0<=xx<w else 0))
                    else:
                        drop=0
                    trials.append((drop,-q,s))
                if not trials:continue
                drop,negq,cut=max(trials,key=lambda t:t[:2])
                q=-negq
                out.append(Placement(p,colour,x+2,z+2,3+int(top[z,x]),q,'texture'))
                occupied[cut]=True
    for colour in sorted(set(c.flat)):
        cmask=c==colour
        # Optimize three consecutive support layers with real bricks without
        # adjusting the surface silhouette, depth, inventory restrictions.
        replaced=pack_mask(cmask&(top>=2),BRICKS,combo,int(colour),2,
                           'relief-brique-3-hauteurs',out,2,2,require_full=False)
        for n in range(int(top.max())+1):
            mask=cmask&(top>=n)
            if n<3: mask &= ~replaced
            pack_mask(mask,PLATES,combo,int(colour),2+n,'sous-couleur' if n==0 else 'relief-support',out,2,2)
            pack_mask(cmask&(top==n)&~occupied,TILES,combo,int(colour),3+n,'surface',out,2,2)
    return out


def audit(parts, combo, dims):
    """Conservative grid collision, full anti-stud footprint and root graph."""
    W,H=dims
    space={}
    errors=[]
    above=defaultdict(set)
    interfaces=0
    for i,p in enumerate(parts):
        shape=SHAPES[p.part]; wx,hz=p.size()
        if not 0<=p.q<=3 or p.x<0 or p.z<0 or p.layer<0 or p.x+wx>W or p.z+hz>H:
            errors.append(f'{i} hors limites')
        if not allowed(combo,p.part,p.color):
            errors.append(f'{i} combinaison inconnue: {p.part} {p.color}')
        for t in range(p.layer,p.layer+shape.layers):
            for z in range(p.z,p.z+hz):
                for x in range(p.x,p.x+wx):
                    k=(x,z,t)
                    if k in space: errors.append(f'{i} chevauche {space[k]}: {k}')
                    space[k]=i
    below=defaultdict(set)
    roots=[]
    for i,p in enumerate(parts):
        wx,hz=p.size()
        if p.layer==0:
            roots.append(i)
            continue
        for xx,zz in SHAPES[p.part].contacts(p.q):
            x,z=p.x+xx,p.z+zz
            j=space.get((x,z,p.layer-1))
            if j is None or not SHAPES[parts[j].part].upper_studs or parts[j].layer+SHAPES[parts[j].part].layers != p.layer:
                errors.append(f'{i} sans tenon sous {(x,z,p.layer)}')
                continue
            interfaces+=1
            above[j].add(i);below[i].add(j)
    seen=set()
    todo=[roots[0]] if roots else []
    while todo:
        n=todo.pop()
        if n in seen:continue
        seen.add(n)
        todo.extend((above[n]|below[n])-seen)
    if len(seen)!=len(parts):errors.append(f'{len(parts)-len(seen)} pièces hors composant solidaire')
    cap_depths=[p.layer+SHAPES[p.part].layers for p in parts if p.role in ('surface','texture','repere-guide','incrustation','forme-diagonale')]
    return {'passed':not errors,'errors':errors,'pieces':len(parts),'unique_parts':len({p.part for p in parts}),
            'part_colour_pairs':len({(p.part,p.color) for p in parts}),
            'stud_positions_supported':interfaces,'connected':len(seen),
            'seam_bridges':sum(p.role=='contreventement' and len(below[i])>1 for i,p in enumerate(parts)),
            'nominal_depth_mm':round(max((p.layer+SHAPES[p.part].layers)*3.2 for p in parts),1),
            'art_above_backing_mm':round((max(cap_depths)-2)*3.2,1) if cap_depths else None,
            'art_relief_span_mm':round((max(cap_depths)-min(cap_depths))*3.2,1) if cap_depths else None,
            'families':dict(Counter(SHAPES[p.part].family for p in parts)),
            'uncertainty':'Pas de test réel de tenue du cadre, de clutch, de fatigue ni de fixation murale.'}


def ldraw(parts, title):
    lines=['0 '+title,'0 Name: PLATUNGO.ldr','0 Author: PLATUNGO / BOLDUNGO']
    previous=None
    for p in sorted(parts,key=lambda p:(p.layer,p.role,p.z,p.x)):
        group=(p.layer,p.role)
        if previous is not None and previous!=group:
            lines.append('0 STEP')
        if group!=previous:
            lines.append(f'0 // Couche {p.layer}, {p.role} (pas de notice verifiee)')
        previous=group
        transform=[*p.center(),*ROT[p.q]]
        lines.append(' '.join(map(str,[1,p.color,*transform,p.part+'.dat'])))
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--width',type=int,default=56)
    parser.add_argument('--height',type=int,default=40)
    parser.add_argument('--catalogue',type=Path,default=ROOT/'data'/'raw')
    parser.add_argument('--details',type=Path,help='Optional JSON rows [x,z,colour,cap] for observed focal details; adds separate guided variant')
    args=parser.parse_args()
    W,H=args.width,args.height
    if min(W,H)<8 or max(W,H)>160 or W%8 or H%8:
        parser.error('dimensions extérieures : multiples de 8 entre 8 et 160 tenons')
    C,A,T=load_catalogue(args.catalogue)
    c,z,e,error,rgb=image_zones(args.image,W-4,H-4,C,A)
    edits=json.loads(args.details.read_text()) if args.details else []
    unique=set()
    for x,z0,col,part in edits:
        if ((x,z0) in unique or not 0<=x<W-4 or not 0<=z0<H-4 or
            col not in COLORS or part not in ('98138','3070b') or not allowed(A,part,col) or not allowed(A,'3024',col)):
            parser.error('invalid, duplicate or unproducible detail')
        unique.add((x,z0))
    c2,z2,e2,_,_=image_zones(args.image,W-4,H-4,C,A,edits) if edits else (None,None,None,None,None)
    out=args.out;out.mkdir(parents=True,exist_ok=True)
    colors={str(i):row for i,row in C.items()}
    (out/'palette-grid.json').write_text(json.dumps({'colours':c.tolist(),'zones':z.tolist(),'edge_pixel':e.tolist()}))
    for method in ('flat','stepped','sculpted')+(('sculpted-guided',) if edits else ()):
        model=build(c2,z2,e2,A,'sculpted',edits) if method=='sculpted-guided' else build(c,z,e,A,method)
        report=audit(model,A,(W,H)); report['mean_palette_delta_e_approx']=error
        report['frame_mm']=[W*8,H*8]
        print(method, json.dumps(report,ensure_ascii=False))
        if not report['passed']:raise SystemExit(2)
        (out/f'{method}.ldr').write_text(ldraw(model,'PLATUNGO '+method))
        (out/f'{method}.json').write_text(json.dumps({'parts':[asdict(p) for p in model],'colors':colors,'audit':report,'dims':[W,H]},ensure_ascii=False))
        with (out/f'{method}-inventaire.csv').open('w',newline='',encoding='utf-8-sig') as f:
            wr=csv.writer(f); wr.writerow(['ldraw','rebrickable','nom','couleur_id','couleur','quantite','elements_references_exemples'])
            for (p,col),qty in sorted(Counter((p.part,p.color) for p in model).items()):
                k=SHAPES[p].catalogue_id or p
                wr.writerow([p,k,T.get(k,''),col,C[col]['name'],qty,' '.join(sorted(A[k,col])[:4])])

if __name__=='__main__':
    main()
