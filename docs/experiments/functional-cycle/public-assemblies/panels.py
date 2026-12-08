"""Public photos for local analysis; never copies them into source staging."""
import json
from pathlib import Path
import sys
from PIL import Image,ImageDraw,ImageFont
from held import PHOTO_REGION, contains, summarize

root=Path(sys.argv[1])
font="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def face(n=22):
    return ImageFont.truetype(bold if n>21 else font,n)

for key,name,alt in (("entry","entry-P10 • Portique sous le balcon",3),
                     ("herz","Herz-Jesu-P8 • Porche central",5)):
    A=json.loads((root/f"{key}-functional-results.json").read_text())
    audit=summarize(key,A)
    sheet=Image.new("RGB",(1566,1072),"#132332")
    d=ImageDraw.Draw(sheet)
    edge=208
    d.text((24,16),name,font=face(35),fill="white")
    d.text((25,68),A["question"],font=face(23),fill="#8dd1ce")
    for row,i in enumerate((4,alt)):
        for col,(caption,img) in enumerate((
            (f"EPFL {i:04d} · photo réservée",f"{key}-photo{i}.jpg"),
            ("Contrôle négatif · remplissage imposé",f"{key}-unknown_filled-held-{i}.jpg"),
            ("Réponse rejouée · volume laissé libre",f"{key}-resolved-held-{i}.jpg"),
        )):
            im=Image.open(root/img).convert("RGB")
            factor=496/760
            im=im.resize((496,331),Image.Resampling.LANCZOS)
            p=ImageDraw.Draw(im)
            for h in A["resolved"]["reserved"][str(i)]:
                x,y=[z*factor for z in h["pixel"]]
                valid=contains(PHOTO_REGION[key][str(i)],h["pixel"])
                c="#ff8d8a" if col==1 else "#9be9dd"
                if not valid:
                    c="#ffd66b"
                p.ellipse((x-3,y-3,x+3,y+3),outline=c,width=2)
            x=24+col*516;y=127+row*410
            d.text((x,y-26),caption,font=face(20),fill="white")
            sheet.paste(im,(x,y))
            if col:
                rep=audit["unknown_filled" if col==1 else "resolved"][str(i)]
                msg=f"{rep['hits_door_or_leaf']}/{rep['inside_photo_door']} rayons retenus atteignent la porte"
                d.text((x,y+341),msg,font=face(18),fill="#ff997e" if col==1 else "#9be9dd")
    d.text((24,965),"Les repères jaunes tombent hors de l’ouverture marquée dans la photo. Lecture 2D, pas une mesure de profondeur.",
           font=face(19),fill="#c9dbeb")
    d.text((24,1015),"Caméras EPFL fournies. C. Strecha et al., CVPR 2008. Aucun résultat sur les espaces non visibles.",
           font=face(19),fill="#c9dbeb")
    sheet.save(root/f"{key}-functional-comparatif.jpg",quality=92,optimize=True)
