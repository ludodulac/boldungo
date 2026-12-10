"""PLATÜNGO Studio: colour families, observed accents and three relief languages."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import math
import numpy as np
from PIL import Image,ImageOps
from scipy import ndimage as ndi

from platungo import (Placement,SHAPES,PLATES,BRICKS,TILES,ROOT,allowed,audit,
                      build,image_zones,ldraw,load_catalogue,open_crop,pack_mask,rotate_cell)

STYLES=('lisse','texture','sculpture')
BLUE=(1,73,212,272,321,322,323)
RED=(4,320)
LIGHT=(15,323,212)
WARM=(19,78,84,92)
LEATHER=(28,70,484)
INK=(0,70,72,272)


def trace_accents(rgb):
    """Trace compact dark islands in pale neighbourhoods with warm surrounds.

    Candidate pupil-like accents, not identity or anatomical detection. No
    coordinate, tuned rectangle or case-specific label is supplied to this path.
    """
    lum=rgb@np.array([.2126,.7152,.0722]); sat=rgb.max(2)-rgb.min(2)
    white=(lum>194)&(sat<37)
    warm=(rgb[:,:,0]-rgb[:,:,2]>34)&(lum>127)
    large=(max(lum.shape)/520)
    broad=np.maximum(ndi.gaussian_filter(lum,3*large),ndi.gaussian_filter(lum,6*large))
    labels,_=ndi.label((lum<121)&((broad-lum)>43),np.ones((3,3)))
    H,W=lum.shape
    ret=[]
    for i,window in enumerate(ndi.find_objects(labels),1):
        a=labels[window]==i
        n=int(a.sum()); h,w=a.shape
        if not (4*large**2<=n<=135*large**2 and .5<=h/w<=2 and n>=.42*h*w):continue
        z,x=np.argwhere(a).mean(axis=0)+[window[0].start,window[1].start]
        r=math.sqrt(n/math.pi)
        rad=(r+17*large)
        if x<rad or x>W-rad or z<rad or z>H-rad:continue
        xa,xb=int(x-rad),int(x+rad)+1; za,zb=int(z-rad),int(z+rad)+1
        zz,xx=np.ogrid[za:zb,xa:xb]
        ring=(zz-z)**2+(xx-x)**2
        y=(ring<(r+6*large)**2)&(ring>r**2)
        y2=(ring<rad**2)&(ring>(r+6*large)**2)
        if not y.any() or not y2.any():continue
        halo=float(white[za:zb,xa:xb][y].mean()); context=float(warm[za:zb,xa:xb][y2].mean())
        if halo>.65 and context>.16:
            ret.append({'x':float(x/W),'z':float(z/H),'area':n,'white_halo':halo,
                        'warm_context':context,'relative_ink_darkness':float((broad-lum)[window][a].mean())})
    ret.sort(key=lambda t:(t['white_halo']*t['warm_context'],t['area']),reverse=True)
    return ret


def infer(source,w,h,C,A):
    c,zones,edges,error,rgb=image_zones(source,w,h,C,A)
    # Keep an integer number of fine samples per construction cell. Detect
    # compact details before the board grid can average their contrasts away.
    scale=max(6,math.ceil(512/max(w,h)))
    fine=np.asarray(ImageOps.fit(open_crop(source),(w*scale,h*scale),method=Image.Resampling.LANCZOS),dtype=float)
    lum=fine@np.array([.2126,.7152,.0722])
    white=(lum>194)&(fine.max(2)-fine.min(2)<37)
    wh=white.reshape(h,scale,w,scale).mean(axis=(1,3))
    events=trace_accents(fine)
    foreground=~np.isin(zones,('fond','nuage'))
    roles=np.full(c.shape,'fond-teinte',dtype='<U23')
    roles[zones=='nuage']='nuages-clairs'
    roles[foreground]='sujet-neutre'
    roles[foreground&np.isin(c,INK)]='traits-sombres'
    roles[foreground&np.isin(c,WARM)]='matiere-claire-chaude'
    roles[foreground&np.isin(c,LEATHER)]='matiere-brune'
    roles[foreground&np.isin(c,RED)]='matiere-rouge'
    roles[foreground&np.isin(c,LIGHT)&(wh>.42)]='incrustations-claires'
    eye_mask=np.zeros_like(foreground)
    highlights={}
    for event in events[:12]:
        cx,cz=min(w-1,int(event['x']*w)),min(h-1,int(event['z']*h))
        if not foreground[cz,cx] and not foreground[max(0,cz-1):cz+2,max(0,cx-1):cx+2].any():continue
        if (cx,cz) in highlights:continue
        # Restore neighboring pale samples only when independently visible
        # in the high-resolution raster, not an imposed cross shape.
        for dz,dx in [(0,1),(0,-1),(1,0),(-1,0),(-1,-1),(-1,1),(1,1),(1,-1)]:
            x,z=cx+dx,cz+dz
            if (0<=z<h and 0<=x<w and wh[z,x]>.27 and (x,z) not in highlights):
                c[z,x]=15; foreground[z,x]=True; eye_mask[z,x]=True; roles[z,x]='incrustations-claires'
        c[cz,cx]=0; foreground[cz,cx]=True; eye_mask[cz,cx]=True; roles[cz,cx]='accent-sombre'
        highlights[cx,cz]=event
    # The low-saturation source hair/hat overlap remains unsigned. Regions
    # carry evidence and adjacency but are not names learned from Luffy.
    palette=Counter(int(p) for p in c.flat)
    components=[]
    for role in sorted(set(roles.flat)):
        L,n=ndi.label(roles==role)
        for i,sl in enumerate(ndi.find_objects(L),1):
            area=int((L[sl]==i).sum())
            if area>=3:
                members=L==i
                border=ndi.binary_dilation(members)&~members
                contour=members ^ ndi.binary_erosion(members)
                components.append({'role':role,'cell_area':area,'bbox_cells':[sl[1].start,sl[0].start,sl[1].stop,sl[0].stop],
                    'palette':dict(Counter(int(q) for q in c[members])),'boundary_cells':int(contour.sum()),
                    'adjacent_roles':sorted(set(roles[border]))})
    components.sort(key=lambda row:row['cell_area'],reverse=True)
    return c,roles,eye_mask,highlights,foreground,edges,error,components,palette


def levels(style,roles,foreground,eye_mask):
    r=np.minimum(ndi.distance_transform_edt(foreground),12)
    d=np.maximum(1.,np.percentile(r[foreground],96)) if foreground.any() else 1.
    rr=np.clip(r/d,0,1)
    warm=roles=='matiere-claire-chaude'
    ink=np.isin(roles,('traits-sombres','accent-sombre'))
    trim=np.isin(roles,('matiere-brune','matiere-rouge'))
    bright=roles=='incrustations-claires'
    background=~foreground
    cloud=roles=='nuages-clairs'
    zz,xx=np.indices(roles.shape)
    if style=='lisse':
        height=np.where(foreground,1+(rr>.62),0).astype(int)
        height[cloud]=1
    elif style=='texture':
        height=np.where(foreground,np.floor(1.7+3.1*rr),0).astype(int)
        waves=(np.sin(xx*.66+zz*.48)+np.sin(zz*.71-xx*.26))*.5
        height[cloud]=np.where(waves[cloud]>.30,2,1)
        height[background&~cloud] = (waves[background&~cloud]>.69)
        height[trim]+=1
    elif style=='sculpture':
        # A broader position-independent bas-relief hill rises toward the
        # subject interior; separate relief by warm mass and dark seams.
        height=np.where(foreground,np.floor(2+7*rr**.82),0).astype(int)
        height[warm&foreground]+=1
        height[trim]+=1
        height[ink]=np.maximum(1,height[ink]-1)
        height[bright]=np.maximum(1,height[bright]-1)
        height[cloud]=1
    else: raise ValueError(style)
    # Restore a small flat seat around accents; their contrast is not a
    # reason to make a geometric hole through the corresponding eye.
    for z,x in np.argwhere(roles=='accent-sombre'):
        x0,x1=max(0,x-1),min(roles.shape[1],x+2); z0,z1=max(0,z-1),min(roles.shape[0],z+2)
        v=height[z0:z1,x0:x1]; s=eye_mask[z0:z1,x0:x1]
        anch=v[s].copy()
        if anch.size:v[s]=int(np.median(anch))
    return height


def orient(q):
    """Direction of fall on local -Z for the curved and cheese profiles."""
    return ((-1,0),(0,-1),(1,0),(0,1))[q]


def make_style(c,roles,eye_mask,accents,foreground,edges,combo,style):
    h,w=c.shape
    # Same fully-connected substrate and frame, not same image geometry.
    parts=[p for p in build(c,roles,edges,combo,'flat') if p.role!='surface']
    height=levels(style,roles,foreground,eye_mask)
    filled=np.zeros_like(c,dtype=bool)
    # Palette in sublayers may stay different at exposed half-cut cells.
    base_colour=c.copy()
    close_to_accent=ndi.distance_transform_edt(~eye_mask) if eye_mask.any() else np.full(c.shape,float('inf'))
    from_subject=ndi.distance_transform_edt(~foreground) if foreground.any() else np.full(c.shape,float('inf'))
    from_cloud=ndi.distance_transform_edt(roles!='nuages-clairs') if (roles=='nuages-clairs').any() else np.full(c.shape,float('inf'))
    logical_role={}
    def add(part,colour,x,z,q,role):
        nx,nz=SHAPES[part].extent(q)
        parts.append(Placement(part,int(colour),x+2,z+2,3+int(height[z,x]),q,role))
        filled[z:z+nz,x:x+nx]=True
        logical_role[(x,z)]=roles[z,x]
    for x,z in accents:
        add('98138',0,x,z,0,'incrustation')
    # Colour transitions: a real diagonal tile carries one roughly full and
    # two partial cells. At the fourth (open) corner the backing remains
    # the neighboring colour. Choosing equal shoulder levels avoids a bump.
    for z,x in np.ndindex(c.shape):
        if z+2>h or x+2>w:continue
        s=(slice(z,z+2),slice(x,x+2))
        if filled[s].any() or eye_mask[s].any() or not (height[s]==height[z,x]).all():continue
        counts=Counter(c[s].flat)
        if sorted(counts.values()) != [1,3]:continue
        colour=next(k for k,v in counts.items() if v==3)
        minor=next(k for k,v in counts.items() if v==1)
        if style=='lisse':
            # Leave subtle changes in skin and the eye vicinity quiet.
            # A large flat surface uses no more studs than necessary.
            if not foreground[s].any() or close_to_accent[s].min()<2.4:continue
            if len(set(roles[s].flat))==1 and foreground[s].all():continue
        m=tuple(reversed(np.argwhere(c[s]==minor)[0]))
        q=next(q for q in range(4) if rotate_cell(1,1,q,2,2)==m)
        angular='35787' if allowed(combo,'35787',int(colour)) else '14719'
        if not allowed(combo,angular,int(colour)):continue
        add(angular,colour,x,z,q,'forme-diagonale')
        if angular=='35787':
            # Avoid a same-colour blank behind the diagonal: where the
            # top surface cuts across two studs, a darker/lighter backing
            # continues the neighboring field.
            for xx,zz in ((1,0),(0,1)):
                dx,dz=rotate_cell(xx,zz,q,2,2)
                base_colour[z+dz,x+dx]=minor
    # Distinct geometric vocabularies; no "all styles are more pixels" shortcut.
    specs={
        'lisse':('15068','93273','11477','29119','29120','25269'),
        'texture':('85984','29119','29120','11477','2412b','35480','59900','85861','6141','98138','54200','25269'),
        'sculpture':('15068','93273','50950','11477','29119','29120','85984','54200','3062b','25269'),
    }[style]
    for part in specs:
        sh=SHAPES[part]
        for z,x in np.ndindex(c.shape):
            if filled[z,x] or eye_mask[z,x]:continue
            co=int(c[z,x]); ro=roles[z,x]; material=foreground[z,x]
            if not allowed(combo,part,co):continue
            phase=(x*5+z*7)%17
            if style=='lisse' and (not material or not edges[z,x] or phase>6 or close_to_accent[z,x]<2.4):continue
            if style=='texture':
                if part in ('85861','6141','59900','35480','98138'):
                    # Calm open sky, active texture runs only near the
                    # silhouette and the cloud shoulders.
                    df=min(from_subject[z,x],from_cloud[z,x])
                    if material or phase>=(7 if ro=='nuages-clairs' else 4) or df>3.0:continue
                if part=='2412b' and (ro not in ('matiere-brune','matiere-rouge') or phase>=5):continue
                if part in ('54200','85984','29119','29120','11477','25269') and (not edges[z,x] or phase>=7):continue
            if style=='sculpture':
                if not material and part not in ('25269','54200'):continue
                if part in ('3062b','54200','25269') and phase>=9:continue
                if not edges[z,x] and part not in ('15068','93273','50950'):continue
                if part in ('15068','93273','50950') and ro in ('incrustations-claires','accent-sombre'):continue
            possible=[]
            for q in range(4):
                nx,nz=sh.extent(q)
                if z+nz>h or x+nx>w:continue
                s=(slice(z,z+nz),slice(x,x+nx))
                if filled[s].any() or eye_mask[s].any() or not (c[s]==co).all() or not (height[s]==height[z,x]).all():continue
                dz,dx=orient(q)
                zz=z+(nz-1 if dz>0 else 0)+dz; xx=x+(nx-1 if dx>0 else 0)+dx
                at=int(height[zz,xx]) if 0<=zz<h and 0<=xx<w else 0
                contour=(c[zz,xx]!=co) if 0<=zz<h and 0<=xx<w else True
                # Choose the slope rather than a random rotation toward
                # the lower adjacent sample and then the facing boundary.
                score=int(height[z,x])-at+.55*contour
                possible.append((score,-q))
            if possible:
                best=max(possible)
                if style=='lisse' and best[0]<.50:continue
                add(part,co,x,z,-best[1],'texture')
    for col in sorted(set(base_colour.flat)):
        base=base_colour==col
        # Brick segmentation in each height run; never changes the top
        # and never bridges a hole without studs.
        covered=np.zeros_like(c,dtype=bool)
        for n in range(int(height.max())+1):
            if n%3==0:
                covered=pack_mask(base&(height>=n+2),BRICKS,combo,int(col),2+n,
                    'ossature-volume',parts,2,2,require_full=False)
            pack_mask(base&(height>=n)&~covered,PLATES,combo,int(col),2+n,'assise-couleur',parts,2,2)
    for col in sorted(set(c.flat)):
        for n in range(int(height.max())+1):
            for role in sorted(set(roles[(c==col)&(height==n)&~filled])):
                # Group according to separated image regions before packing:
                # white highlights cannot merge into a white cloud.
                pack_mask((c==col)&(height==n)&(roles==role)&~filled,TILES,combo,int(col),3+n,
                    'surface',parts,2,2)
    return parts,height


def generate(source,directory,width,height):
    C,A,T=load_catalogue(ROOT/'data'/'raw')
    c,roles,eye,accents,foreground,edges,error,components,palette=infer(source,width-4,height-4,C,A)
    directory.mkdir(parents=True,exist_ok=True)
    manifest={'art_grid':[width-4,height-4],'roles':roles.tolist(),'colours':c.tolist(),
              'accent_candidates':[{'cell':[x,z],**row} for (x,z),row in accents.items()],
              'components':components,'palette':palette,'mean_delta_e_cells_before_accent':error,
              'understanding':'RGB material-family hypotheses; no object labels asserted and no hand landmarks.'}
    (directory/'analyse.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    results={}
    for style in STYLES:
        parts,depth=make_style(c,roles,eye,accents,foreground,edges,A,style)
        proof=audit(parts,A,(width,height))
        if not proof['passed']:raise ValueError((style,proof))
        proof['frame_mm']=[width*8,height*8]
        proof['depth_levels']=Counter(map(int,depth.flat))
        results[style]=proof
        (directory/f'{style}.json').write_text(json.dumps({'parts':[p.__dict__ for p in parts],
             'colors':C,'audit':proof,'dims':[width,height]},ensure_ascii=False))
        (directory/f'{style}.ldr').write_text(ldraw(parts,'PLATUNGO STUDIO '+style))
        with (directory/f'{style}-inventaire.csv').open('w',newline='',encoding='utf-8-sig') as f:
            wr=csv.writer(f);wr.writerow(['ldraw','rebrickable','nom','couleur_id','couleur','quantite','elements_exemples'])
            for (p,col),q in sorted(Counter((p.part,p.color) for p in parts).items()):
                k=SHAPES[p].catalogue_id or p
                wr.writerow([p,k,T.get(k,''),col,C[col]['name'],q,' '.join(sorted(A[k,col])[:4])])
    print(json.dumps(results,ensure_ascii=False));return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('image',type=Path);p.add_argument('directory',type=Path)
    p.add_argument('--width',type=int,default=56);p.add_argument('--height',type=int,default=40)
    a=p.parse_args()
    if min(a.width,a.height)<8 or max(a.width,a.height)>160 or a.width%8 or a.height%8:p.error('exterior: multiples of 8')
    generate(a.image,a.directory,a.width,a.height)
