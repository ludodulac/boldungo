"""Public comparison and six-stage plates, without image warping."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
import sys
rt=Path(sys.argv[1])
FONT='/usr/share/fonts/truetype/dejavu'
b=ImageFont.truetype(FONT+'/DejaVuSans-Bold.ttf',31)
m=ImageFont.truetype(FONT+'/DejaVuSans.ttf',26)
sm=ImageFont.truetype(FONT+'/DejaVuSans.ttf',20)
ink='#142939'
bg='#f7f5ef'
def base(w,h,title,small):
    a=Image.new('RGB',(w,h),bg);d=ImageDraw.Draw(a);d.text((42,25),title,font=b,fill=ink)
    d.text((43,71),small,font=sm,fill='#496067');return a,d
def tile(a,p,x,y,w,h,cut=None):
    im=Image.open(p).convert('RGB')
    if cut: im=im.crop(cut)
    im.thumbnail((w,h),Image.Resampling.LANCZOS)
    a.paste(im,(x+(w-im.width)//2,y+(h-im.height)//2))

rows=[
 ('P1 · façade en biais, proche de la rue', 'P1-pose.png',None,'Pose ajustée à chaque variante; arbres et clôture exclus.'),
 ('P2 · mur gouttereau et retour bas', 'phase-6-SIDE.png',None,'Vue de présentation; profondeur du retour non mesurée.'),
 ('P3 · escalier en bois et seuil latéral', 'phase-6-STAIRS.png',None,'Vue de présentation; emmarchement en retour provisoire.'),
 ('P4 · façade et entrée', 'P4-pose.png',None,'Pose réestimée mais instable: le rendu reste trop plongeant.'),
 ('P5 · angle opposé, façade sud masquée', 'phase-6-NR.png',None,'Vue de présentation; l’annexe arrière n’est pas clairement visible sur ce cliché.'),
 ('P6 · entrée ouverte après le gel','phase-6-F.png',(0,0,740,1024),'Contrôle distinct: quatre croix visibles, cinq modélisées.'),
]
a,d=base(2160,3350,'DOWELL / COMPARAISON PHOTOGRAPHIQUE','5 clichés publics d’entrée + P6 non consulté avant le gel. Aucun plan ni dimension d’archive.')
for i,(t,r,cut,caption) in enumerate(rows):
    y=117+i*535
    d.line((38,y,2118,y),fill='#bfc9c7',width=2)
    d.text((42,y+9),t,font=m,fill=ink)
    for j,k in enumerate(('Photographie','Cycle 1','Cycle 2 — version gelée')):
        x=42+j*706
        d.text((x,y+52),k,font=sm,fill=ink)
        pic=rt/'rgb'/f'P{i+1}.jpg' if j==0 else rt/('initial' if j==1 else 'revised')/r
        tile(a,pic,x,y+81,666,396,cut if j==0 else None)
    d.text((43,y+486),caption,font=sm,fill='#496067')
a.save(rt/'dowell-comparatif.jpg',quality=93,optimize=True)
a,d=base(2160,1810,'DOWELL / SIX ÉTAPES','Mêmes deux cadrages dans chaque étape. Les couleurs servent à distinguer les ouvrages; le cliché d’archive est monochrome.')
labels=['Volume et couverture','Façades et niveaux','Ouvertures','Ouvrages secondaires','Raccordements et vide','Détails et matériaux']
for i,t in enumerate(labels):
    x=39+(i%3)*706;y=117+(i//3)*833
    d.text((x,y),f'{i+1} · {t}',font=m,fill=ink)
    for j,u in enumerate(('F','SIDE')):
        tile(a,rt/'revised'/f'phase-{i+1}-{u}.png',x,y+52+j*379,665,352)
a.save(rt/'dowell-etapes.jpg',quality=93,optimize=True)
