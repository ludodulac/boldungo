"""Portable photo/geometry comparison. Publisher images load only on request."""
import base64
import html
import io
import json
from pathlib import Path
import sys
from PIL import Image,ImageDraw,ImageFont

HERE=Path(__file__).parent
LABELS={"door":"Porte","window":"Fenêtre","post":"Poteau","beam":"Poutre",
        "steps":"Escalier","deck":"Terrasse","roof":"Toiture","wall":"Mur","ground":"Terrain"}

def photo_tag(uri,view):
    u=html.escape(uri,quote=True)
    return (f'<button onclick="const im=this.nextElementSibling; im.referrerPolicy=\'no-referrer\'; im.src=im.dataset.src; im.hidden=false; this.hidden=true">Afficher la photo depuis sa source</button>'
            f'<img hidden data-src="{u}" alt="Photo {view} © Rory Gardiner"><p><a href="{u}">Ouvrir l’original {view}</a> · © Rory Gardiner</p>')
def embedded(file):
    with Image.open(file) as im:
        im.thumbnail((1000,800))
        f=io.BytesIO()
        im.convert("RGB").save(f,"JPEG",quality=86,optimize=True)
    return "data:image/jpeg;base64,"+base64.b64encode(f.getvalue()).decode()

def main(data, destination):
    destination.mkdir(parents=True,exist_ok=True)
    originals={d["id"]:d["uri"] for d in json.loads((HERE.parent/"sources.json").read_text())["images"]}
    result=json.loads((data/"measured.json").read_text())
    bench=result["benchmarks"]
    sections=[]
    board=Image.new("RGB",(1220,1120),"#f3f0e9")
    draw=ImageDraw.Draw(board)
    font=ImageFont.truetype("DejaVuSans.ttf",25)
    titlefont=ImageFont.truetype("DejaVuSans.ttf",37)
    draw.text((40,27),"Bliesgau  /  revue visuelle",font=titlefont,fill="#1b2c26")
    for j,(v,desc,detail) in enumerate((
        ("G01","Jardin et volées extérieures","Marches séparées plutôt qu’un bloc et quatrième ouverture de galerie (type incertain). Le nombre de marches masquées et la forme des supports ne sont pas établis. La hauteur du soubassement et le bord droit ne concordent toujours pas."),
        ("G08","Rue, terrain et abri","Le terrain rejoint l’abri et la rue. Le niveau et la profondeur restent provisoires ; la profondeur de l’abri n’a pas été mesurée.")
    )):
        phases=[data/"before"/f"{v}-framing.png",data/"revision/after"/f"{v}-framing.png"]
        sections.append(f"<h2>{desc} · {v}</h2><p>{detail}</p><div class='row'>"
                        f"<figure><figcaption>Photo originale</figcaption>{photo_tag(originals[v],v)}</figure>"
                        +''.join(f'<figure><figcaption>{n}</figcaption><img src="{embedded(p)}" alt="Maquette {n}"></figure>'
                                 for n,p in zip(["Avant","Après · révision guidée"],phases))+"</div>")
        yy=100+j*510
        draw.text((40,yy),desc,font=font,fill="#1b2c26")
        for i,p in enumerate(phases):
            im=Image.open(p).convert("RGB")
            im.thumbnail((558,425))
            x=40+i*583
            board.paste(im,(x,yy+40))
            draw.text((x,yy+470),["Avant","Après (guidé)"][i],font=font,fill="#1b2c26")
    board.save(destination/"Bliesgau-avant-apres.jpg",quality=90,optimize=True)
    rows=[]
    for role, f in bench["fusion"]["by_role"].items():
        u=bench["union"]["by_role"][role]
        s=bench["detector_stable"]["by_role"][role]
        rows.append(f"<tr><th scope='row'>{LABELS[role]}</th><td>{u['right']}</td><td>{s['right']}</td><td>{f['right']}</td><td>{f['missed']}</td><td>{f['confused_regions']}</td></tr>")
    doc="""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bliesgau : des photos aux ouvrages</title><style>
*{box-sizing:border-box}body{max-width:1450px;margin:auto;padding:20px;font:1rem/1.5 system-ui;background:#f3f0e9;color:#1b2c26}
.row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}figure{margin:0;background:#fff;border-radius:12px;overflow:hidden;padding:.6rem}figcaption{font-weight:bold;margin-bottom:.6rem}img{width:100%;height:auto}button{font:inherit;padding:.6rem;min-height:44px;background:#d9e8d1;border:1px solid #485b43;border-radius:8px}a{color:#24523e}table{border-collapse:collapse;font-size:.88rem}td,th{border-bottom:1px solid #aeb8a9;text-align:center;padding:.5rem}th:first-child{text-align:left}@media(max-width:680px){.row{grid-template-columns:1fr}td,th{padding:.2rem}body{padding:10px}}</style>
<h1>Bliesgau : des photos aux ouvrages</h1>
<p>Rendus avant/après cadrés à l’identique. La nouvelle maquette est une révision guidée à partir des photos, pas une reconstruction automatique ni une prise de mesures.</p>
"""+"".join(sections)+"""<h2>Ce que le moteur reconnaît sans repères</h2>
<p>Audit sur des zones choisies, pas une mesure de précision sur toutes les photos. « Confusion » : au moins un autre nom placé dans la même zone. Le décompte peut chevaucher une bonne reconnaissance.</p>
<table><thead><tr><th>Ouvrage</th><th>Détecteur (union)</th><th>Stable</th><th>Fusion</th><th>Manqués</th><th>Confusions</th></tr></thead><tbody>"""+"".join(rows)+"""</tbody></table>
<h2>Les indices qui ont guidé l’inspection humaine</h2>
<ul><li><b>G08 :</b> le sol se prolonge derrière les montants jusqu’à un fond visible. Le fond sombre est en retrait, pas à l’aplomb des poteaux.</li>
<li><b>G09 :</b> le montant de gauche rejoint une pièce continue sous les chevrons. Le montant dans la vitre de droite est son reflet. La couleur seule ne permet pas de trancher.</li>
<li><b>G12 :</b> la descente d’eau se courbe et se raccorde à la gouttière ; le poteau rencontre la poutre et le platelage. Leur verticalité ne suffit pas.</li>
<li><b>G13 / G15 :</b> les lames du platelage convergent vers le fond ; le seuil est au voisinage des lames, et les arêtes successives de l’escalier donnent l’ordre des niveaux, pas leurs hauteurs réelles.</li></ul>
<p><a href="https://www.archdaily.com/1019811/bliesgau-house-roman-morschett">Galerie originale (Rory Gardiner / Roman Morschett)</a></p></html>"""
    (destination/"Bliesgau-comparatif.html").write_text(doc)

if __name__=="__main__":
    main(*(Path(x) for x in sys.argv[1:]))
