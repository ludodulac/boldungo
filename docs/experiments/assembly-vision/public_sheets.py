"""Reproduce the two public photo/render contact sheets (Pillow)."""
from pathlib import Path
import argparse
from PIL import Image, ImageOps, ImageDraw, ImageFont

FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def contact(out,title,subtitle,tiles,footer):
    W,H=1800,1020
    im=Image.new("RGB",(W,H),(234,240,244));d=ImageDraw.Draw(im)
    d.text((24,17),title,font=ImageFont.truetype(BOLD,39),fill=(28,43,56))
    d.text((26,68),subtitle,font=ImageFont.truetype(FONT,22),fill=(41,75,84))
    for k,(label,image) in enumerate(tiles):
        x,y=26+(k%3)*586,108+(k//3)*419
        d.text((x,y),label,font=ImageFont.truetype(BOLD,23),fill=(28,43,56))
        with Image.open(image) as o:
            v=ImageOps.contain(ImageOps.exif_transpose(o).convert("RGB"),(568,369))
        im.paste(v,(x+(566-v.width)//2,y+36+(369-v.height)//2))
    d.text((26,964),footer,font=ImageFont.truetype(FONT,18),fill=(41,75,84))
    im.save(out,quality=88,optimize=True)


def freiwald(out,work,rgb):
    contact(out,"Freiwald · la tourelle, le porche et le fronton",
            "Lire les fonctions, puis reconstruire l’ensemble sans modifier le corps principal.",
            [
            ("P1 · photographie d’entrée",rgb/"1.jpg"),
            ("Automatique · volume schématique",work/"automatic/model-1.png"),
            ("Lecture dirigée · assemblages refaits",work/"reassembled/model-1.png"),
            ("P6 · poteaux jumelés et retrait",rgb/"6.jpg"),
            ("Contre-exemple · vide bouché",work/"solid-control/model-2.png"),
            ("Assemblage ouvert · autre angle",work/"reassembled/model-2.png")],
            "Photographies : crédits et licences dans SOURCES. La perspective des rendus n’est pas calibrée sur les photos.")


def wall_house(out,work,rgb):
    contact(out,"Wall House 2 · décomposer une maison contemporaine",
            "L’écran n’est pas un bloc habité. Les pièces débordent, se séparent et laissent de l’air entre elles.",
            [
            ("P1 · façade des volumes colorés",rgb/"1.jpg"),
            ("Automatique · enveloppe générique",work/"automatic/model-1.png"),
            ("Guidé · écran et trois volumes",work/"guided/model-1.png"),
            ("P4 · volume suspendu et accès",rgb/"4.jpg"),
            ("Guidé · côté accès",work/"guided/model-2.png"),
            ("Guidé · pont et vide sous le volume",work/"guided/model-3.png")],
            "Photographies : crédits et licences dans SOURCES. Les appuis et les circulations internes restent des hypothèses.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",choices=("freiwald","wall","all-wall-photos"))
    p.add_argument("out",type=Path);p.add_argument("work",type=Path);p.add_argument("rgb",type=Path)
    a=p.parse_args()
    if a.case=="freiwald":
        freiwald(a.out,a.work,a.rgb)
    elif a.case=="wall":
        wall_house(a.out,a.work,a.rgb)
    else:
        contact(a.out,"Wall House 2 · contrôle des hypothèses photographiques",
            "Les photos sont un contrôle de composition visible, non une source de cotes.",
            [(label,a.rgb/f"{i}.jpg") for i,label in enumerate(
                ("P1 · écran et façades galbées","P2 · séparation des trois niveaux","P3 · accès et vide sous aile",
                 "P4 · pavillon suspendu","P5 · liaison entre les ensembles","P6 · détail réservé au contrôle"),1)],
            "Sources : Dage - Looking For Europe (CC BY 2.0) ; Wutsje et Wenkbrauwalbatros (CC BY-SA 3.0).")
