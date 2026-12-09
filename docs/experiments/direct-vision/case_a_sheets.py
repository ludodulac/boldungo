import argparse
from PIL import Image,ImageOps,ImageDraw,ImageFont
from pathlib import Path
parser=argparse.ArgumentParser(); parser.add_argument('folder',type=Path); p=parser.parse_args().folder
font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',20)
bold=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',26)
def sheet(cols, rows, out,w=360,h=245):
 im=Image.new('RGB',(w*len(cols),80+h*len(rows)), '#f1efea'); d=ImageDraw.Draw(im)
 d.text((16,12),'BOLDÜNGO   |   QUARTERS P — lecture visuelle',font=bold,fill='#253e3c')
 for j, c in enumerate(cols): d.text((j*w+12,51),c,font=font,fill='#253e3c')
 for i,row in enumerate(rows):
  for j, cell in enumerate(row):
   f,label=cell
   if not f.exists(): continue
   pic=ImageOps.contain(Image.open(f).convert('RGB'),(w-12,h-32)); xx=j*w+(w-pic.width)//2; yy=80+i*h
   im.paste(pic,(xx,yy)); d.text((j*w+10,yy+h-29),label,font=font,fill='#253e3c')
 im.save(p/out,quality=95)
def cycle(c,phase,i):return p/f'cycle-{c}/phase-{phase:02}/model-{i}.png'
labels=['Contexte / côté droit','Façade avant','Façade arrière','Long pan opposé','Retour arrière']
sheet(['Photographie HABS','Cycle 1 : hypothèse initiale','Cycle 3 : révision'],[
 [(p/f'rgb/{i}.jpg',f'P{i} · {labels[i-1]}'),(cycle(1,6,i),'Maquette · pose indicative'),(cycle(3,6,i),'Maquette · pose indicative')] for i in range(1,6)],'comparatif.jpg',440,325)
sheet(['Façade avant','Façade arrière','Long pan'],[
 [(cycle(3,i,j if i<6 else j+1),f'Étape {i}') for j in (1,2,3)] for i in range(1,7)],'progression.jpg',440,260)
