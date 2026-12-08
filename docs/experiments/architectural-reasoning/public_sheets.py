"""Render readable fixed-view comparison boards, no camera calibration."""
from argparse import ArgumentParser
import json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps

FONTS="/usr/share/fonts/truetype/dejavu"
TITLE=ImageFont.truetype(f"{FONTS}/DejaVuSans-Bold.ttf",48)
LABEL=ImageFont.truetype(f"{FONTS}/DejaVuSans-Bold.ttf",24)
NOTE=ImageFont.truetype(f"{FONTS}/DejaVuSans.ttf",21)
CREDITS=ImageFont.truetype(f"{FONTS}/DejaVuSans.ttf",17)


def panel(canvas,x,y,w,h,path,title):
    d=ImageDraw.Draw(canvas)
    d.text((x,y),title,font=LABEL,fill="#18333a")
    if not Path(path).exists():
        d.text((x+14,y+80),"Rendu indisponible",font=NOTE,fill="#18333a")
        return
    with Image.open(path) as raw:
        im=ImageOps.exif_transpose(raw).convert("RGB")
        im.thumbnail((w,h-36))
        canvas.paste(im,(x+(w-im.width)//2,y+34+(h-36-im.height)//2))


def make(case, folder, source, additional):
    for k in ("comparatif","revision","apercu"):
        out=Image.new("RGB",(1760,1090),"#eef2ee")
        draw=ImageDraw.Draw(out)
        label={"jacobs":"Maison Jacobs · bois et jardin en L",
               "venturi":"Maison Venturi · le pignon n’est pas le toit"}[case]
        draw.text((40,27),label,font=TITLE,fill="#18333a")
        bases={"comparatif":[("Automatique",folder/"automatic"),("Lecture directe",folder/"guided")],
             "revision":[("Lecture directe · premier essai",folder/"guide-v1"),("Lecture directe · deuxième essai",folder/"guided")],
             "apercu":additional}
        photo_ids=[1,5 if case=="jacobs" else 2]
        labels=["Photo : entrée","Photo : jardin" if case=="jacobs" else "Photo : arrière"]
        for i,j in enumerate(photo_ids):
            panel(out,40,120+i*432,545,393,folder/"rgb"/f"{j}.jpg",labels[i])
        for col,(caption,dest) in enumerate(bases[k][:2],1):
            for r in range(2):
                panel(out,40+col*565,120+r*432,545,393,Path(dest)/f"model-{r+1}.png",caption)
        draw.text((40,1008),"Vues explicatives au même réglage nominal pour les maquettes, pas de poses photo calibrées.",fill="#3e555a",font=NOTE)
        credits=" ; ".join(f"{r['view']} {r['author']} ({r['license']})" for r in source[case] if int(r["view"][1:]) in photo_ids)
        draw.text((40,1044),credits+" · Wikimedia Commons",fill="#3e555a",font=CREDITS)
        if k!="apercu" or additional:
            out.save(folder/f"{k}-{case}.jpg",quality=88,optimize=True)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("case",choices=("jacobs","venturi"))
    p.add_argument("folder",type=Path)
    p.add_argument("--additional",nargs="*",help="Path entries label:path")
    a=p.parse_args()
    source=json.loads(Path(__file__).with_name("public_sources.json").read_text())
    make(a.case,a.folder,source,[x.split(":",1) for x in a.additional or []])
