"""Public P3 stair plate; manual local marks, not metric measurements."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import sys
rt=Path(sys.argv[1])
img=Image.new('RGB',(1820,1060),'#f8f6ef')
d=ImageDraw.Draw(img)
F='/usr/share/fonts/truetype/dejavu'
b=ImageFont.truetype(F+'/DejaVuSans-Bold.ttf',31)
m=ImageFont.truetype(F+'/DejaVuSans.ttf',24)
s=ImageFont.truetype(F+'/DejaVuSans.ttf',21)
ink='#173345';teal='#20a599';orange='#e97d47'
d.text((39,28),'DOWELL / DÉPART LATÉRAL DE L’ANNEXE',fill=ink,font=b)
d.text((40,72),'Le garde-corps masque le côté droit. Les nez repérés ne donnent pas directement le giron ou la hauteur.',fill=ink,font=s)
p=Image.open(rt/'rgb/P3.jpg').convert('RGB').crop((135,610,483,852)).resize((760,528))
img.paste(p,(40,153))
def sxy(q):return (40+(q[0]-135)*760/348,153+(q[1]-610)*528/242)
for i,(px,py) in enumerate(((200,787),(218,765),(239,749)),1):
    x,y=sxy((px,py))
    d.ellipse((x-8,y-8,x+8,y+8),fill=orange,outline='#fff',width=2)
    d.text((x-31,y-20),f'{i}',fill='white',font=b,stroke_width=2,stroke_fill='#151517')
a=sxy((205,650));z=sxy((374,650));d.line([a,z],fill=teal,width=4)
d.text((48,117),'P3 : trois changements de plans probables',fill=ink,font=m)
d.text((880,117),'Rendu gelé : départ en retour, non confirmé',fill=ink,font=m)
q=Image.open(rt/'revised/phase-6-STAIRS.png').convert('RGB');q.thumbnail((880,528));img.paste(q,(880,153))
d.text((45,727),'Coupe du scénario (unités de maquette)',fill=ink,font=m)
x0=70;y0=1012;scale=220;run=.265;h=.1775
pts=[(x0,y0)]
for j in range(1,5):
    q=(x0+scale*run*(j-1),y0-scale*h*j)
    pts+= [q,(q[0]+scale*(run if j<4 else .60),q[1])]
d.line(pts,fill=ink,width=5)
for j in range(1,5):
    px,py=pts[j*2-1]
    d.text((px+6,py-26),str(j) if j<4 else 'palier',fill=ink,font=s)
d.multiline_text((600,767),'Hauteurs dans le modèle : 0,1775 / 0,3550 / 0,5325 / 0,7100\nGiron de la variante : 0,265 ; pente de son tronçon : ≈ 34°.\nLigne verte = lisse, pas une marche.\nAucun de ces chiffres n’est une mesure de la maison.',fill=ink,font=s,spacing=15)
img.save(rt/'dowell-escalier.jpg',quality=93,optimize=True)
