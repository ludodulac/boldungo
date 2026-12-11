"""Generate the private comparison book; photographs remain on publisher server."""
from __future__ import annotations

import base64
import html
import io
import json
from pathlib import Path
import sys
import zipfile
from PIL import Image,ImageOps
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3,landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from replay_labels import CAPTIONS

W,H=landscape(A3)
ROOT=Path(sys.argv[1])
SOURCES={s['id']:s['uri'] for s in json.loads((Path(__file__).resolve().parents[1]/'sources.json').read_text())['images']}
FROZEN=ROOT/'frozen'
AFTER=ROOT/'assisted'
OUT=ROOT/'livraison';OUT.mkdir(exist_ok=True)
pdfmetrics.registerFont(TTFont('D','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('DB','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))
NAVY='#1C3040'
TEAL='#077B74'
MUTED='#486373'
PALE='#E6F3F0'

def t(c,x,y,v,n=13,ch=NAVY,b=False):
    c.setFont('DB' if b else 'D',n); c.setFillColor(colors.HexColor(ch)); c.drawString(x,y,v)

def line(c,x,y,title,detail,w=1050):
    t(c,x,y,title,16,TEAL,True)
    p=Paragraph(html.escape(detail),ParagraphStyle('Note',fontName='D',fontSize=13.7,
                     leading=20,textColor=colors.HexColor(NAVY)))
    _,h=p.wrap(w,100)
    p.drawOn(c,x,y-9-h)

def box(c,x,y,w,h,fill):
    c.setFillColor(colors.HexColor(fill));c.roundRect(x,y,w,h,10,stroke=0,fill=1)

def jpg(f,wm=2100):
    i=Image.open(f).convert('RGB');i.thumbnail((wm,wm))
    s=io.BytesIO();i.save(s,format='JPEG',quality=90);return s.getvalue()

def pic(c,fn,x,y,w,h):
    i=ImageReader(io.BytesIO(jpg(fn)))
    c.drawImage(i,x,y,width=w,height=h,preserveAspectRatio=True,anchor='c')

def frame(c,num,title,sub):
    c.setFillColor(colors.HexColor('#F7F9F9'));c.rect(0,0,W,H,fill=1,stroke=0)
    t(c,40,H-39,'BOLDÜNGO  /  BLIESGAU',12,TEAL,True)
    t(c,40,H-89,title,29,NAVY,True)
    t(c,40,H-116,sub,13,MUTED)
    t(c,40,28,'Maison de Roman Morschett  •  Maquette expérimentale  •  Aucune cote de propriétaire',10,MUTED)
    t(c,W-62,28,f'{num:02}',11,MUTED,True)

def photo_link(c,id,x,y,w):
    box(c,x,y,w,42,PALE);t(c,x+13,y+16,f'Ouvrir la photographie {id}  ·  © Rory Gardiner',12,TEAL,True)
    c.linkURL(SOURCES[id],(x,y,x+w,y+42),relative=0)

def poly_cut(m,x,roles):
    for mesh in m['meshes']:
        if mesh['role'] not in roles or mesh['id'].startswith(('timber-seam','upper-deck-seam','lower-deck-seam')):
            continue
        for face in mesh['faces']:
            pts=[mesh['vertices'][i] for i in face]
            hits=[]
            for a,b in zip(pts,pts[1:]+pts[:1]):
                if (a[0]<x<b[0]) or (b[0]<x<a[0]):
                    j=(x-a[0])/(b[0]-a[0])
                    hits.append((a[1]+j*(b[1]-a[1]),a[2]+j*(b[2]-a[2])))
            if len(hits)>=2:
                for a,b in zip(hits[::2],hits[1::2]):
                    yield mesh['role'],a,b

def draw_cut(c,m,x,l,b,caption):
    t(c,l,b+196,caption,12,NAVY,True)
    pal={'roof':'#078679','wall':'#8F7A64','gable':'#8F7A64','ground':'#9AAA63',
         'road':'#6F757A','deck':'#B16034','floor':'#536E9C','support':'#6F6F71'}
    c.setLineWidth(1.05)
    for k,(y,z),(yy,zz) in poly_cut(m,x,pal):
        if max(y,yy)>8.62 or min(y,yy)<-8.5:
            continue
        c.setStrokeColor(colors.HexColor(pal[k]))
        c.line(l+269-30*y,b+38+33*z,l+269-30*yy,b+38+33*zz)

a=ROOT/'Bliesgau-comparatif.pdf'
c=Canvas(str(a),pagesize=(W,H))
frame(c,1,'Même maison, géométrie revue','Les coupes du concepteur ont d’abord évalué le modèle photo seul, puis guidé une nouvelle version.')
pic(c,AFTER/'phase-6-1.png',39,282,1110,404)
line(c,47,251,'Une toiture, deux débords','Le faîtage est continu. Le versant côté jardin va plus loin sur le volume bas. La rupture de rive n’est pas une cassure de pente.')
line(c,47,174,'Deux niveaux réels','La galerie rejoint le plancher haut. Le salon rejoint la terrasse basse ; leurs escaliers relient ces niveaux plutôt que de masquer un décalage.')
line(c,47,97,'Une reconstruction assistée','J’ai identifié les volumes dans les photos et reporté les repères des coupes. Le logiciel mesure et compare les niveaux dans les maillages ; il ne sait pas encore lire seul les photos ni les plans.')
c.showPage()
for i,(id,(title,detail,lim)) in enumerate(CAPTIONS.items(),2):
    frame(c,i,f'{id} · {title}','Les deux rendus utilisent la même caméra. La photographie est accessible par le bouton qui ouvre sa source.')
    photo_link(c,id,42,H-182,386)
    for j,(root,tag) in enumerate([(FROZEN,'AVANT · maquette photo seule'),(AFTER,'APRÈS · maquette aidée par les coupes')]):
        x=42+j*558
        t(c,x,632,tag,13,TEAL,True)
        pic(c,root/f'{id}.png',x,203,545,409)
    line(c,43,173,'Ce qui change',detail)
    line(c,43,95,'Ce qui reste incertain',lim)
    c.showPage()
old,new=[json.loads((d/'phase-6.json').read_text()) for d in (FROZEN,AFTER)]
frame(c,6,'Deux coupes calculées dans les maillages','Aucune image des plans n’est copiée ici. Axes de coupe comparables ; unités relatives.')
for j,(x,lab) in enumerate([(8,'Volume du salon'),(-3,'Aile de la galerie')]):
    b=465-241*j
    draw_cut(c,old,x,43,b,lab+'  ·  avant')
    draw_cut(c,new,x,612,b,lab+'  ·  après')
t(c,46,170,'Toit en vert foncé · terrain en vert clair · dalles en bleu · terrasses en brun',12,MUTED)
line(c,46,129,'Contrôle automatique limité','La géométrie révisée remet les niveaux dans le bon ordre et conserve le passage galerie – terrasse dans le modèle. Le terrain réel, les assises cachées et les profondeurs photogrammétriques ne sont pas validés.')
box(c,45,48,450,28,PALE); t(c,53,57,'Ouvrir les plans et coupes publics du concepteur',11,TEAL,True)
c.linkURL('https://www.swiss-arc.ch/de/projekt/wohnhaus-im-bliesgau/13190380#download',(45,48,495,76),relative=0)
c.save()

def dst(f):
    return 'data:image/jpeg;base64,'+base64.b64encode(jpg(f,1180)).decode()

cards=[]
for id,(title,detail,lim) in CAPTIONS.items():
    u=html.escape(SOURCES[id])
    cards.append(f"""<section><h2>{id} · {title}</h2><p>{detail}</p><div class="grid">
    <figure><figcaption>Photo originale · © Rory Gardiner</figcaption><div class="source" data-src="{u}"><button>Afficher la photo depuis sa source</button><p><a href="{u}" target="_blank" rel="noopener noreferrer">Ouvrir la photo originale</a></p></div></figure>
    <figure><figcaption>Avant · photo seule</figcaption><img src="{dst(FROZEN/(id+'.png'))}" alt="Rendu de départ {id}"></figure>
    <figure><figcaption>Après · aidé par les coupes</figcaption><img src="{dst(AFTER/(id+'.png'))}" alt="Maquette révisée {id}"></figure>
    </div><small>{lim}</small></section>""")
css="""body{font:16px/1.5 system-ui;background:#f3f6f7;color:#152f3d;max-width:1450px;margin:auto;padding:16px}
section{margin:26px 0;padding:16px;background:white;border-radius:12px}
h1,h2{line-height:1.15}figure{margin:0}figcaption{font-weight:bold;margin:4px 0}img{width:100%;height:auto;display:block}
.grid{display:grid;grid-template-columns:repeat(3,minmax(210px,1fr));gap:10px;overflow:auto}button{padding:10px;cursor:pointer}
.source{background:#e5efee;min-height:120px;padding:4px}small{display:block;margin-top:8px}"""
js="""document.querySelectorAll('.source button').forEach(b=>b.onclick=()=>{
 const fig=b.parentElement,img=document.createElement('img');img.alt='Photographie extérieure originale';
 img.referrerPolicy='no-referrer';img.onload=()=>{b.remove();fig.prepend(img)};img.onerror=()=>{b.textContent='Image indisponible ici : utiliser le lien';
 };img.src=fig.dataset.src;
});"""
viewer=OUT/'Bliesgau-photos-et-rendus.html'
viewer.write_text('<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BOLDÜNGO · Bliesgau</title><style>'+css+'</style><h1>Bliesgau · Photographies et rendus</h1><p>Un clic charge la photo originale depuis son éditeur. Les rendus sont intégrés au fichier et fonctionnent hors ligne.</p>'+''.join(cards)+'<script>'+js+'</script></html>')
with zipfile.ZipFile(OUT/'Bliesgau-maquettes-et-comparaison.zip','w',zipfile.ZIP_DEFLATED) as z:
    z.write(viewer,viewer.name)
    z.write(ROOT/'audit.json','audit.json')
    z.write(ROOT/'framing.json','cadrage-G08.json')
    for p in AFTER.glob('phase-*.blend'):
        z.write(p,'Blender/'+p.name)
    z.write(AFTER/'Bliesgau.glb','Bliesgau.glb')
    z.write(AFTER/'geometry.sha256','sha256-geometrie.txt')
    z.write(AFTER/'phase-6.json','geometrie-editable.json')
    z.write(FROZEN/'phase-6.blend','avant-photo-seule.blend')
