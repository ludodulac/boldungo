from PIL import Image,ImageOps,ImageDraw,ImageFont
from pathlib import Path
import sys
p=Path(sys.argv[1])
B=p/"before"; A=p/"after"
ft="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def board(name,title,rows,w=625,h=435):
 c=max(map(len,rows)); out=Image.new("RGB",(w*c+32,(h+40)*len(rows)+84),"#faf9f5")
 d=ImageDraw.Draw(out); d.text((24,16),title,font=ImageFont.truetype(ft,28),fill="#1e2f39")
 for i,row in enumerate(rows):
  y=64+i*(h+40)
  for j,(img,label) in enumerate(row):
   x=16+j*w; r=Image.open(img).convert("RGB")
   im=ImageOps.contain(r,(w-12,h)); out.paste(im,(x+(w-im.width)//2,y+(h-im.height)//2))
   d.text((x+10,y+h+3),label,font=ImageFont.truetype(ft,19),fill="#1e2f39")
 out.save(p/name,quality=93)
labels=["Égout et auvent principal","Pignon à trois baies hautes","Façade arrière dissymétrique"]
photos=(1,3,4)
board("jackson-comparatif.jpg","Jackson · photographies, première lecture et révision",[
 [(p/"rgb"/f"{k}.jpg",f"P{k} · {lab}"),(B/f"phase-6-{k}.png","Première lecture"),(A/f"phase-6-{k}.png","Révision visuelle")]
 for k,lab in zip(photos,labels)],610,435)
board("jackson-etapes.jpg","Jackson · six phases de reconstruction",[
 [(A/f"phase-{n}-1.png",f"{n}. {label}") for n,label in enumerate(["Masse et toiture","Façades et niveau","Baies","Ouvrages","Seuils et dégagement","Matériaux et détails"],1)][i:i+3] for i in (0,3)],575,405)
