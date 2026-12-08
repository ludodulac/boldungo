"""Generate comparisons of public test scenes from photos already downloaded locally."""
import argparse
from pathlib import Path
import json
from itertools import combinations
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from cues import extract, overlay, cross_view
from models import make
from house import draw, topology, write_obj
from verify import audit as inspect_model

HERE=Path(__file__).parent
CONFIG={'red': {'name':'Red House · Bexleyheath','eye':(.51,-1.10,.26),'section':9.55,
                'reading':'Ailes perpendiculaires, toits étagés, baie maçonnée et ouverture visible.',
                'limit':'Arrière et destination de l’ouverture non résolus ; courbure et profondeur non mesurées.'},
        'gropius': {'name':'Gropius House · Lincoln','eye':(-.32,-1.12,.27),'section':7.78,
                'reading':'Toit plat, auvent incliné et escalier hélicoïdal menant à un palier.',
                'limit':'Rotation, nombre et profils des marches, courbure du garde-corps et pente du terrain non validés.'},
        'rietveld': {'name':'Maison Schröder · Utrecht','eye':(-.27,-1.12,.27),'section':1.51,
                'reading':'Plans décalés, porte-à-faux, balcon et volume bas en retrait du côté rue.',
                'limit':'Maison mitoyenne non modélisée ; sous-face et arrière hypothétiques, garde-corps simplifiés.'}}
SIZE=(490,346)
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
FONT_B='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'


def card(photo):
    x=photo.copy()
    x.thumbnail(SIZE)
    im=Image.new('RGB',SIZE,'#1d2b37')
    im.paste(x,((SIZE[0]-x.width)//2,(SIZE[1]-x.height)//2))
    return im


def render(p, eye, bounds, focal=435):
    ctr,diag=bounds
    camera=ctr+diag*np.asarray(eye)
    z=(ctr-camera)/np.linalg.norm(ctr-camera)
    x=np.cross(z,[0,0,1.]);x/=np.linalg.norm(x)
    R=np.stack([x,np.cross(z,x),z])
    K=np.array([[focal,0,SIZE[0]/2],[0,focal,SIZE[1]/2],[0,0,1.]])
    return draw(p,K,R,-R@camera,SIZE,opacity=255)


def bounds(parts):
    xyz=np.concatenate([p.v for p in parts if p.role!='ground'])
    lo,hi=xyz.min(0),xyz.max(0)
    return (lo+hi)*.5, np.linalg.norm(hi-lo)


def section(parts, axis, at, ids):
    image=Image.new('RGB',SIZE,'#d7e3e5'); d=ImageDraw.Draw(image)
    lo,hi=np.concatenate([p.v[:,ids] for p in parts]).min(0),np.concatenate([p.v[:,ids] for p in parts]).max(0)
    scale=min((SIZE[0]-36)/(hi[0]-lo[0]),(SIZE[1]-36)/(hi[1]-lo[1]))
    for p in parts:
        edges={tuple(sorted((i,j))) for f in p.f for i,j in zip(f,f[1:]+f[:1])}
        coords=[]
        for i,j in edges:
            a,b=p.v[i],p.v[j]
            if (a[axis]<=at<b[axis]) or (b[axis]<=at<a[axis]):
                xyz=a+(b-a)*((at-a[axis])/(b[axis]-a[axis]))
                coords.append(xyz[list(ids)])
        if len(coords)<3:
            continue
        coords=np.asarray(coords);uv=(coords-lo)*scale
        mid=uv.mean(0)
        order=np.argsort(np.arctan2(uv[:,1]-mid[1],uv[:,0]-mid[0]))
        d.polygon([(x+18,SIZE[1]-18-y) for x,y in uv[order]],fill=p.color,outline='#416673')
    return image


def save(name, photos, data, out):
    cfg=CONFIG[name]
    out.mkdir(parents=True,exist_ok=True)
    automatic={}
    images={}
    gray_images={}
    for photo in photos:
        id=photo['id']
        rgb=Image.open(data/name/(id+'.jpg')).convert('RGB')
        rgb.thumbnail((740,740),Image.Resampling.LANCZOS)
        raw=np.array(rgb)[:,:,::-1].copy();gray=cv2.cvtColor(raw,cv2.COLOR_BGR2GRAY)
        primary=extract(gray)
        gray_images[id]=gray
        equalized=extract(cv2.createCLAHE(clipLimit=2.,tileGridSize=(8,8)).apply(gray))
        raw2=gray[round(gray.shape[0]*.05):round(gray.shape[0]*.95),round(gray.shape[1]*.06):round(gray.shape[1]*.94)]
        cropped=extract(raw2)
        def summary(x):
            return {'segment_count':len(x['segments']),'corner_count':len(x['corners']),'axes':x['axes']}
        automatic[id]={'role':photo['role'],'original':summary(primary),'contrast':summary(equalized),'center_crop':summary(cropped)}
        images[id]=(rgb,Image.fromarray(overlay(raw,primary)[:,:,::-1]))
    old,new=make(name,False),make(name,True)
    audit=topology(new)
    v=bounds(new)
    write_obj(new,out/'editable.obj')
    canvas=Image.new('RGB',(1536,1237),'#182933');d=ImageDraw.Draw(canvas)
    title=ImageFont.truetype(FONT_B,29); font=ImageFont.truetype(FONT,17); small=ImageFont.truetype(FONT,13)
    d.text((20,13),cfg['name'],font=title,fill='#e8f4f3')
    primary=photos[0 if name=='rietveld' else 1 if name=='red' else 2]; reserved=photos[-1]
    d.text((20,53),cfg['reading'],font=font,fill='#daf3ef')
    d.text((20,76),cfg['limit'],font=font,fill='#ffc484')
    def item(i,im,label):
        x=20+(i%3)*503;y=111+(i//3)*375
        canvas.paste(im,(x,y));d.text((x+1,y+349),label,font=small,fill='#e5f1f3')
    item(0,card(images[primary['id']][0]),f"Vue de travail · {primary['author']} / {primary['license']}")
    item(1,render(old,cfg['eye'],v),"Premier assemblage · caméra illustrative, non calée")
    item(2,render(new,cfg['eye'],v),"Assemblage corrigé · même caméra")
    item(3,card(images[primary['id']][1]),f"Indices automatiques, vue de travail · {primary['author']} / {primary['license']}")
    item(4,section(new,2,1.53,(0,1)),"Plan de section illustratif · z = 1,53 u")
    item(5,section(new,0,cfg['section'],(1,2)),f"Coupe transversale · x = {cfg['section']:.2f} u")
    item(6,card(images[reserved['id']][0]),f"Vue de contrôle · {reserved['author']} / {reserved['license']}")
    item(7,render(new,(.61,-1.11,.22),v),"Perspective complémentaire")
    item(8,render(new,(-.55,.65,.82),v),"Arrière provisoire · ne constitue pas un relevé")
    canvas.save(out/'comparatif.jpg',quality=93)
    pair_diagnostics={}
    for a,b in combinations(photos,2):
        k,l=a['id'],b['id']
        pair_diagnostics[f'{k}/{l}']=cross_view(gray_images[k],gray_images[l])
    for p in photos:
        im1,im2=images[p['id']]
        im1.save(out/(p['id']+'-photo.jpg'),quality=92)
        im2.save(out/(p['id']+'-cues.jpg'),quality=92)
    return {'cues':automatic,'cross_view':pair_diagnostics,'assembly_check':inspect_model(name,new),'parts':len(new),'closed_manifold_parts':sum(a['watertight_component'] for a in audit),
            'manual_interpretation':cfg['reading'],'not_validated':cfg['limit']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images',type=Path);parser.add_argument('output',type=Path)
    p=parser.parse_args()
    photos=json.loads((HERE/'photos.json').read_text())
    rows={name:save(name,photos[name],p.images,p.output/name) for name in CONFIG}
    (p.output/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
