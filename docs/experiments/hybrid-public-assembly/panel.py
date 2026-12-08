from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
out=Path('out')
font=lambda n:ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',n)
cols=[('photo4','Photo de contrôle 0004'),('flat-held','Relief presque nul'),('refined-held','Assemblage corrigé'),
      ('control4','Repères comparés · même caméra'),('refined-oblique','Objets éditables · perspective'),
      ('refined-plan','Objets éditables · vue de dessus')]
for key,title,small in (
 ('entry','entry-P10 · Portique et balcon','Les deux angles homologues du garde-corps sont retrouvés par triangulation, sans inventer les ailes.'),
 ('herz','Herz-Jesu-P8 · Porches en retrait','Les trois vantaux ont des profondeurs distinctes ; les trumeaux, marches et archivoltes restent éditables.')):
 im=Image.new('RGB',(2340,1240),'#0c1826');d=ImageDraw.Draw(im)
 d.text((22,20),title,font=font(47),fill='#f4f7fa')
 d.text((22,83),small,font=font(26),fill='#b9ccdb')
 for i,(tag,label) in enumerate(cols):
  x=24+(i%3)*770;y=135+(i//3)*540
  im.paste(Image.open(out/f'{key}-{tag}.jpg'),(x,y+30))
  d.text((x,y),label,font=font(23),fill='#e1ecf5')
 # File for private R&D comparison only; don't publish benchmark images.
 im.save(out/f'{key}-comparatif.jpg',quality=93)
