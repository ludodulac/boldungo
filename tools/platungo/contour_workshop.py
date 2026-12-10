"""Guided vector contours -> layered, editable LDraw sculpture modules."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
import json
from pathlib import Path
import math
import re
from xml.etree import ElementTree as ET

import numpy as np
from platungo import (
    BRICKS, PLATES, ROOT, SHAPES, TILES, Placement, allowed, audit, ldraw,
    load_catalogue, pack_mask, rotate_cell,
)


def trace(commands, chord=2.0):
    """Sample lines and cubic Béziers in original image coordinates."""
    if len(commands) < 3 or len(commands[0]) != 2 or chord <= 0:
        raise ValueError("invalid closed outline")
    points = [tuple(commands[0])]
    for cmd in commands[1:]:
        if len(cmd) == 2:
            points.append(tuple(cmd))
        elif len(cmd) == 6:
            a = points[-1]
            b, c, d = (tuple(cmd[i:i+2]) for i in (0, 2, 4))
            n = max(4, math.ceil((math.dist(a,b)+math.dist(b,c)+math.dist(c,d))/chord))
            for j in range(1, n+1):
                t = j/n
                points.append(tuple((1-t)**3*a[i]+3*(1-t)**2*t*b[i]
                    +3*(1-t)*t*t*c[i]+t**3*d[i] for i in (0,1)))
        else:
            raise ValueError("expected line or cubic")
    if not all(math.isfinite(v) for p in points for v in p):
        raise ValueError("nonfinite path")
    return points


def clip(poly, axis, bound, sign):
    if not poly:
        return []
    out = []
    a = poly[-1]
    aa = (a[axis]-bound)*sign
    for b in poly:
        bb = (b[axis]-bound)*sign
        if (aa >= 0) != (bb >= 0):
            t = aa/(aa-bb)
            out.append((a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t))
        if bb >= 0:
            out.append(b)
        aa, a = bb, b
    return out


def coverage(poly, x, z, w=1, h=1):
    """Continuous clipped area, not a resampled source image."""
    for axis, bound, sign in ((0,x,1),(0,x+w,-1),(1,z,1),(1,z+h,-1)):
        poly = clip(poly, axis, bound, sign)
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1])))/2


def fields(regions, origin, scale, shape):
    h,w = shape
    result, corners = [], []
    for r in regions:
        poly = [((x-origin[0])*scale,(z-origin[1])*scale) for x,z in trace(r["path"])]
        xs,zs = zip(*poly)
        a = np.zeros(shape)
        cuts = np.full(shape,-1,dtype=int)
        for z in range(max(0,math.floor(min(zs))),min(h,math.ceil(max(zs)))):
            for x in range(max(0,math.floor(min(xs))),min(w,math.ceil(max(xs)))):
                a[z,x] = min(1.,coverage(poly,x,z))
                if .56 <= a[z,x] <= .95:
                    # 25269's arc center is (-10,+10) in LDraw XZ, so
                    # the missing corner is (+X,-Z) at orientation zero.
                    qs=[coverage(poly,x+.5*dx,z+.5*dz,.5,.5)
                        for dx,dz in (rotate_cell(1,0,q,2,2) for q in range(4))]
                    q=int(np.argmin(qs))
                    if qs[q]<.11 and sorted(qs)[1]>=.15 and sorted(qs)[-1]>=.21:
                        cuts[z,x]=q
        result.append(a)
        corners.append(cuts)
    return np.array(result),np.array(corners)


def make_patches(regions, areas, corners, under, combo, smooth):
    """Use whole curve sections then socket-aligned cap candidates and fills."""
    active = np.any(areas >= .45, axis=0)
    owners = np.full(active.shape,-1,int)
    for i,a in enumerate(areas):
        mask=(a>=.45)&active
        if regions[i].get("finish")=="round" and not mask.any() and (a*active).max()>=.12:
            mask.flat[int(np.argmax(a*active))]=True
        owners[mask] = i
    h,w = active.shape
    tops = np.zeros(active.shape,int)
    colors = np.zeros(active.shape,int)
    occupied = np.zeros(active.shape,bool)
    parts = []
    for i,r in enumerate(regions):
        colors[owners==i]=r.get("core_color",r["color"])
    # Highest active section first: reserve its full diagonal envelope
    # before laying a lower neighboring cap beneath the missing corner.
    for i in reversed(range(len(regions))):
        r = regions[i]
        a = areas[i]
        m = owners == i
        color, depth = r["color"],r["depth"]
        # Fit single continuous wedge to a 2×2 diagonal where one lower cell
        # can expose a ledge; lower mate is deliberately left at the cap seat.
        if smooth and r.get("edge", True):
            for part in ('35787','14719'):
                if not allowed(combo,part,color): continue
                shape = SHAPES[part]
                for z,x in np.argwhere(m):
                    if z+2>h or x+2>w or occupied[z:z+2,x:x+2].any(): continue
                    if not active[z:z+2,x:x+2].all(): continue
                    candidates=[]
                    for q in range(4):
                        contacts=set(shape.contacts(q))
                        gap=next(iter({(0,0),(0,1),(1,0),(1,1)}-contacts))
                        dx,dz=gap
                        j=owners[z+dz,x+dx]
                        if j>=i or regions[j]["depth"]>=depth or a[z+dz,x+dx]>.28: continue
                        cs=[a[z+tz,x+tx] for tx,tz in contacts]
                        if min(cs)<.53 or not all(m[z+tz,x+tx] for tx,tz in contacts): continue
                        candidates.append((sum(cs)-a[z+dz,x+dx],q,contacts))
                    if not candidates: continue
                    _,q,contacts=max(candidates,key=lambda c:(c[0],-c[1]))
                    parts.append(Placement(part,color,int(x),int(z),depth-1,q,'forme-diagonale'))
                    occupied[z:z+2,x:x+2]=True
                    tops[z:z+2,x:x+2]=depth-1  # lower matching seat under the full reservation
            # 3D slopes selected only beside a contour and rotated downhill.
            for part in ('15068','11477'):
                if depth < 4 or not r.get('curved', True) or not allowed(combo,part,color): continue
                shape=SHAPES[part]
                for z,x in np.argwhere(m):
                    options=[]
                    for q in range(4):
                        nx,nz=shape.extent(q)
                        if x+nx>w or z+nz>h: continue
                        s=(slice(z,z+nz),slice(x,x+nx))
                        if occupied[s].any() or not m[s].all(): continue
                        dx,dz=((0,1),(1,0),(0,-1),(-1,0))[q]
                        dzs=np.clip(np.arange(z,z+nz)+dz,0,h-1)
                        dxs=np.clip(np.arange(x,x+nx)+dx,0,w-1)
                        edge=np.mean(a[np.ix_(dzs,dxs)])
                        if edge < .78: options.append((edge,q,s))
                    if not options: continue
                    _,q,s=min(options,key=lambda k:(k[0],k[1]))
                    parts.append(Placement(part,color,int(x),int(z),depth-2,q,'surface'))
                    tops[s]=depth-2
                    occupied[s]=True
        if smooth and r.get("edge",True) and allowed(combo,'25269',color):
            for z,x in np.argwhere(m & ~occupied & (corners[i]>=0)):
                parts.append(Placement('25269',color,int(x),int(z),depth-1,int(corners[i,z,x]),'forme-diagonale'))
                tops[z,x]=depth-1
                occupied[z,x]=True
        # Distinct volume for a small round inset; pupils don't become squares.
        rem = m & ~occupied
        if smooth and r.get("finish")=="round":
            for z,x in np.argwhere(rem):
                parts.append(Placement('98138',color,int(x),int(z),depth-1,0,'incrustation'))
            if not allowed(combo,'98138',color) and rem.any(): raise ValueError("round color unavailable")
        else:
            pack_mask(rem,TILES,combo,color,depth-1,'surface',parts)
        tops[rem]=depth-1
        occupied[rem]=True

    # Core below all top caps. Large plates first; offset long seams by
    # switching traversal at successive layers. Build to exact cap depths.
    bottom = np.where(active,under,0)
    for plane in range(under,int(tops.max()) if tops.size else 0):
        for color in sorted(set(colors[active])):
            dst=(colors==color)&active
            bricks=(bottom==plane)&(tops>=plane+3)&dst&(plane>=under+2)
            if bricks.any():
                used=pack_mask(bricks,BRICKS,combo,int(color),plane,'noyau',parts,require_full=False)
                bottom[used]+=3
            layer=(bottom==plane)&(tops>plane)&dst
            pack_mask(layer,PLATES,combo,int(color),plane,'noyau',parts)
            bottom[layer]+=1
    return parts,active


def tied_bases(mask, combo, width, height, grid=4):
    # Small complete tiles at level 0. Overlay always bridges both seams with
    # a phase-shifted tiling plus perimeter; chosen support isn't rendered
    # as a colored face, and serves as a temporary test fixture.
    if not mask.any(): raise ValueError("empty module or scale too small")
    z0,x0=map(int,np.argwhere(mask).min(axis=0))
    z1,x1=map(int,np.argwhere(mask).max(axis=0)+1)
    parts=[]
    for layer,phase in ((0,0),(1,grid//2)):
        xs=[x0,*[x for x in range(x0+phase,x1,grid) if x0<x],x1]
        zs=[z0,*[z for z in range(z0+phase,z1,grid) if z0<z],z1]
        for za,zb in zip(zs,zs[1:]):
            for xa,xb in zip(xs,xs[1:]):
                pack_mask(np.ones((zb-za,xb-xa),bool),PLATES,combo,0,layer,
                          'base' if layer==0 else 'contreventement',parts,xa,za)
    # Thin modules can otherwise leave a small corner plate disconnected.
    if not audit(parts,combo,(width,height))["passed"]:
        if grid==2:raise ValueError('fixture seams do not connect')
        return tied_bases(mask,combo,width,height,grid=2)
    return parts


def emit(parts, name, out, dims, combo):
    result=audit(parts,combo,dims)
    if not result["passed"]:raise ValueError((name,result["errors"][:16]))
    (out/f'{name}.ldr').write_text(ldraw(parts,name),encoding='utf8')
    (out/f'{name}.json').write_text(json.dumps({"parts":[asdict(p) for p in parts],"dims":dims,"audit":result}),encoding='utf8')
    with (out/f'{name}-inventaire.csv').open('w',newline='',encoding='utf-8-sig') as file:
        w=csv.writer(file)
        w.writerow(('ldraw','couleur_id','quantite'))
        w.writerows((p,c,n) for (p,c),n in sorted(Counter((b.part,b.color) for b in parts).items()))
    return result


def vector_svg(guide, colors):
    """Editable SVG stays in source-pixel coordinates, independently of scale."""
    x,z=guide['origin']
    w,h=guide['extent']
    root=ET.Element('svg',{'xmlns':'http://www.w3.org/2000/svg','viewBox':f'{x} {z} {w} {h}'})
    for r in guide['regions']:
        trace(r['path'])  # validate coordinates before XML output
        a,*tail=r['path']
        vals=lambda seq:' '.join(map(str,seq))
        d='M '+vals(a)+' '+' '.join(('L ' if len(p)==2 else 'C ')+vals(p) for p in tail)+' Z'
        ET.SubElement(root,'path',{'d':d,'fill':'#'+colors[r['color']]['rgb'],'data-module':r['module'],
                                    'aria-label':r.get('name',r['module'])})
    return ET.tostring(root,encoding='unicode')


def build(guide, output, scale, props=True):
    if not math.isfinite(scale) or scale<=0:raise ValueError("scale must be positive and finite")
    if not guide['regions']:raise ValueError("no outlines")
    for r in guide['regions']:
        if not isinstance(r["depth"],int) or not 3<=r["depth"]<=80:raise ValueError("cap layer out of range")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*",r["module"]) or r["module"].startswith("faces-"):
            raise ValueError("invalid module name")
    origin=guide['origin']
    w,h=(math.ceil(n*scale)+1 for n in guide['extent'])
    if min(w,h)<2 or max(w,h)>180:raise ValueError("model dimensions unsupported")
    colors,combo,_=load_catalogue(ROOT/'data/raw')
    for r in guide['regions']: colors[r["color"]]
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    regions=guide['regions']; a,corners=fields(regions,origin,scale,(h,w))
    summary={}
    for name in ['faces-contours','faces-controle'] if props else ['faces-contours']:
        p,k=make_patches(regions,a,corners,2,combo,name.endswith('contours'))
        summary[name]=emit(tied_bases(k,combo,w,h)+p,name,out,(w,h),combo)
    for module in dict.fromkeys(r['module'] for r in regions):
        ids=[i for i,r in enumerate(regions) if r['module']==module]
        sel=[regions[i].copy() for i in ids]
        floor=max(0,min(r["depth"] for r in sel)-4)
        for r in sel:r["depth"]-=floor
        p,k=make_patches(sel,a[ids],corners[ids],2,combo,True)
        summary[module]=emit(tied_bases(k,combo,w,h)+p,module,out,(w,h),combo)
    (out/'contours.svg').write_text(vector_svg(guide,colors),encoding='utf8')
    (out/'results.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--studs-per-unit',type=float,default=.094)
    args=parser.parse_args()
    summary=build(json.loads(args.paths.read_text()),args.out,args.studs_per_unit)
    print({k:v['pieces'] for k,v in summary.items()})
