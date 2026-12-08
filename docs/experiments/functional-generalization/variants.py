"""Generate offline architectural alternatives and editable OBJ assemblies.

These are sketches of the options, not reconstructed/metric components. The
same geometry is used to export OBJ and draw the orthographic previews.
"""
from argparse import ArgumentParser
from base64 import b64encode
from io import BytesIO
from math import ceil, floor
from dataclasses import dataclass
from html import escape
import json
from pathlib import Path
import re

Vec = tuple[float, float, float]

@dataclass(frozen=True)
class Piece:
    name: str
    color: str
    vertices: tuple[Vec, ...]
    faces: tuple[tuple[int, ...], ...]

GRAY = "#9cabb8"
WOOD = "#bf8250"
GROUND = "#81987c"
GLASS = "#68bbe1"
DOOR = "#4d716d"
METAL = "#677989"
UNKNOWN = "#b29bd4"


def prism(name, color, outline, bottom, top):
    n = len(outline)
    if n < 3 or not bottom < top:
        raise ValueError("invalid closed prism")
    # Use CCW outline so OBJ exports consistently outward faces.
    if sum(x * outline[(i+1) % n][1] - y * outline[(i+1) % n][0]
           for i, (x, y) in enumerate(outline)) < 0:
        outline = tuple(reversed(outline))
    return Piece(name, color, tuple((x, y, z) for z in (bottom, top) for x, y in outline),
                 (tuple(reversed(range(n))), tuple(range(n, 2*n))) +
                 tuple((i, (i+1) % n, (i+1) % n+n, i+n) for i in range(n)))


def box(name, color, x0, x1, y0, y1, z0, z1):
    if not x0 < x1 or not y0 < y1:
        raise ValueError("invalid box")
    return prism(name, color, ((x0,y0),(x1,y0),(x1,y1),(x0,y1)), z0,z1)


def beam(name, color, a, b, w=.12):
    """Square beam on arbitrary XYZ axis (e.g. actual Y braces)."""
    from math import sqrt
    def unit(v):
        length = sqrt(sum(x*x for x in v))
        return tuple(x/length for x in v)
    def cross(a, b):
        return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
    d = unit(tuple(y-x for x,y in zip(a,b)))
    u = unit(cross((0,0,1) if abs(d[2]) < .9 else (0,1,0),d))
    v = cross(d,u)
    offsets = tuple(tuple(w*(sign_u*x+sign_v*y)/2 for x,y in zip(u,v))
                    for sign_u, sign_v in ((-1,-1),(1,-1),(1,1),(-1,1)))
    vertices = tuple(tuple(x+y for x,y in zip(p,o)) for p in (a,b) for o in offsets)
    faces = ((3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))
    return Piece(name,color,vertices,faces)


def opening(role):
    def wall(name,x0,x1,z0,z1):
        return box(name,GRAY,x0,x1,.13,.35,z0,z1)
    sill = .88 if role == "window" else .05
    thick = .065
    result = [box("sol",GROUND,-.25,2.65,-.75,.65,-.13,0),
              wall("jambage_gauche",0,.66,0,2.7), wall("jambage_droit",1.82,2.4,0,2.7),
              wall("linteau",.66,1.82,2.15,2.7),wall("partie_sous_ouverture",.66,1.82,0,sill),
              box("cadre_gauche",METAL,.66,.72,.035,.15,sill,2.15),
              box("cadre_droit",METAL,1.76,1.82,.035,.15,sill,2.15),
              box("traverse_haute",METAL,.72,1.76,.035,.15,2.15-thick,2.15)]
    if role == "door":
        result.append(box("porte_pleine",DOOR,.72,1.76,.06,.10,sill,2.15-thick))
        result.append(box("poignee",METAL,1.55,1.67,-.025,.06,1.02,1.07))
    else:
        result += [box("vitrage_gauche",GLASS,.72,1.21,.06,.08,sill,2.15-thick),
                   box("vitrage_droit",GLASS,1.27,1.76,.06,.08,sill,2.15-thick),
                   box("montant_central",METAL,1.21,1.27,.035,.15,sill,2.15-thick)]
    return result


def _transform(p, rotate, dx, dy, dz):
    return Piece(p.name,p.color,tuple((rotate(x,y)[0]+dx,rotate(x,y)[1]+dy,z+dz)
                                       for x,y,z in p.vertices),p.faces)


def stair(layout="L", reaches=True, complete=True):
    step, rise = .30,.18
    identity = lambda x,y:(x,y)
    turn = {"straight":identity,"L":lambda x,y:(-y,x),"U":lambda x,y:(-x,-y)}[layout]
    landing_depth = {"straight":.75,"L":1.02,"U":1.64}[layout]
    second = {"straight":(2.55,0),"L":(2.55,landing_depth),"U":(1.5,landing_depth)}[layout]
    result = [box("terrain",GROUND,-.45,4.35,-.65,2.85,-.12,0),
              box("palier",GRAY,1.5,2.55,0,landing_depth,.72,.90)]
    for f, (r,dx,dy,z_base) in enumerate(((identity,0,0,0),(turn,*second,.9))):
        for i in range(5):
            z1 = (i+1)*rise
            z0 = -z_base if reaches else z1-.12
            obj = box(f"volee_{f+1}_marche_{i+1}",GRAY,i*step,(i+1)*step,0,.75,z0,z1)
            result.append(_transform(obj,r,dx,dy,z_base))
            if complete or f == 0:
                rail = box(f"parapet_{f+1}_{i+1}",GRAY,i*step,(i+1)*step,-.15,0,z0,z1+.55)
                result.append(_transform(rail,r,dx,dy,z_base))
    if complete:
        result.append(box("parapet_palier_avant",GRAY,1.5,2.55,-.15,0,.72,1.45))
        if layout != "straight":
            result.append(box("parapet_palier_angle",GRAY,2.55,2.70,-.15,landing_depth,.72,1.45))
        if layout == "U":
            result.append(box("parapet_palier_retour",GRAY,1.5,2.70,landing_depth,landing_depth+.15,.72,1.45))
    if not reaches:
        result.append(box("poteau_palier",METAL,1.74,1.9,.05,.22,0,.72))
    return result


def terrace(edge="square", support="near_corner", underside="clear", guardrail="continuous"):
    poly = {"square":((0,0),(3,0),(3,1.85),(0,1.85)),
            "oblique":((0,0),(3,0),(2.65,1.85),(0,1.85)),
            "chamfer":((0,0),(3,0),(3,1.32),(2.45,1.85),(0,1.85))}[edge]
    result = [box("terrain",GROUND,-.3,3.35,-.55,2.25,-.14,0),
              box("mur_hote",GRAY,0,3,-.25,0,0,3.55),
              prism("platelage",WOOD,poly,2.09,2.25)]
    rails = list(zip(poly[1:],(*poly[2:],poly[0])))
    for i, (a,b) in enumerate(rails):
        result.append(beam(f"poutre_rive_{i}",WOOD,(*a,2.01),(*b,2.01),w=.16))
        if guardrail == "continuous" or i == 0:
            result.append(beam(f"garde_corps_{i}",METAL,(*a,3.02),(*b,3.02),w=.07))
            result.append(beam(f"montant_{i}",METAL,(*a,2.24),(*a,3.02),w=.07))
            result.append(beam(f"montant_terminal_{i}",METAL,(*b,2.24),(*b,3.02),w=.07))
    front_corner = poly[-2]
    x,y = (front_corner[0]-.21,1.67) if support == "near_corner" else (1.45,1.45)
    result.append(box("poteau",WOOD,x-.08,x+.08,y-.08,y+.08,0,2.09))
    result.append(beam("renfort_Y_gauche",WOOD,(x,y,1.43),(x-.52,1.85,2.0)))
    result.append(beam("renfort_Y_droit",WOOD,(x,y,1.43),(min(x+.45,poly[-2][0]),1.85,2.0)))
    if underside == "enclosed":
        result.append(box("remplissage_sous_terrasse",GRAY,.15,2.4,.15,1.66,0,2.09))
    return result


def volume(state):
    result = [box("sol",GROUND,-.25,3.3,-1,2.1,-.12,0),
              box("mur_lateral",GRAY,0,.23,0,1.85,0,1.75),
              box("mur_lateral_oppose",GRAY,2.75,3,0,1.85,0,1.75),
              box("dalle",GRAY,0,3,0,1.85,1.75,1.92)]
    if state == "solid":
        result.append(box("volume_plein",GRAY,.23,2.75,.1,1.85,0,1.75))
    elif state == "occluded":
        # Separate foreground proxy intentionally outside the unknown volume.
        result.append(box("masque_avant_plan_volume_non_construit",UNKNOWN,1.15,1.9,-.72,-.55,0,1.45))
    elif state == "neighbor":
        result.append(box("construction_voisine_contexte_separe",UNKNOWN,2.95,3.30,1.74,2.05,0,1.9))
    return result


def option_value(q, choice):
    prop = q.get("property")
    patch = choice.get("changes",{}).get(q.get("object_id"),{})
    if prop in patch:
        return patch[prop]
    if len(patch) == 1:
        return next(iter(patch.values()))
    return choice["id"]


def geometry(q, choice):
    family = q.get("family")
    prop = q.get("property")
    val = option_value(q,choice)
    current = q.get("context", {})
    if family == "opening" and val in ("door","french_door","window"):
        return opening(val)
    if family == "stair":
        spec = {"layout":current.get("layout") if current.get("layout") in ("straight","L","U") else "L",
                "reaches":current.get("reaches_ground") is not False,
                "complete":current.get("parapet") != "partial"}
        if prop == "layout" and val in ("straight","L","U"):
            spec["layout"] = val
        elif prop == "reaches_ground" and type(val) is bool:
            spec["reaches"] = val
        elif prop == "parapet" and val in ("continuous","partial"):
            spec["complete"] = val == "continuous"
        else:
            return []
        return stair(**spec)
    if family == "terrace":
        keys = {"edge": ("square","oblique","chamfer"),"support":("near_corner","estimated"),
                "underside":("clear","enclosed"),"guardrail":("continuous","partial")}
        if prop in keys and val in keys[prop]:
            spec = {key:current[key] for key,options in keys.items() if current.get(key) in options}
            return terrace(**{**spec,prop:val})
    if family == "volume" and val in ("solid","void","occluded","unknown","neighbor"):
        return volume(val)
    return [] # No invented geometry for unsupported hypotheses.


def obj_text(pieces):
    lines = ["# BOLDUNGO: illustrative option, unitless, Z-up"]
    count = 0
    for p in pieces:
        lines += [f"o {p.name}"]
        lines += ["v {:.6f} {:.6f} {:.6f}".format(*v) for v in p.vertices]
        lines += ["f "+" ".join(str(count+i+1) for i in face) for face in p.faces]
        count += len(p.vertices)
    return "\n".join(lines)+"\n"


VIEWS = ("Perspective", "Dessus", "Face")

def _project(xyz, view):
    x,y,z = xyz
    if view == 1:
        return x,-y,-z
    if view == 2:
        return x,-z,y
    return .84*x+.54*y, .27*x-.42*y-.86*z, -.46*x+.72*y-.50*z


def projection(pieces, view, bounds):
    def coords(xyz):
        a,b,d = _project(xyz,view)
        lo_x,lo_y,hi_x,hi_y = bounds
        size = min(296/(hi_x-lo_x),168/(hi_y-lo_y))
        return 160+(a-(lo_x+hi_x)/2)*size,95+(b-(lo_y+hi_y)/2)*size,d
    faces = []
    for p in pieces:
        pr = [coords(xyz) for xyz in p.vertices]
        for face in p.faces:
            points = [pr[i] for i in face]
            depth = sum(i[2] for i in points)/len(points)
            vertices = " ".join(f"{x:.2f},{y:.2f}" for x,y,_ in points)
            faces.append((depth,f'<polygon points="{vertices}" fill="{p.color}" stroke="#253447" stroke-width=".65"/>'))
    return "".join(p for _,p in sorted(faces,reverse=True))


def _bounds(all_pieces, view):
    samples = [_project(xyz,view) for p in all_pieces for xyz in p.vertices]
    if not samples:
        return 0,0,1,1
    return (min(x for x,_,_ in samples),min(y for _,y,_ in samples),
            max(x for x,_,_ in samples),max(y for _,y,_ in samples))


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}",value):
        raise ValueError(f"invalid replay ID: {value!r}")
    return value


def selected_questions(report):
    """Keep ranking order but resolve exact option patches from ambiguities."""
    ambiguities = {q["id"]: q for q in report.get("ambiguities",[])}
    ranked = report.get("questions", report.get("ranked",{}).get("questions"))
    if ranked is None:
        ranked = report.get("ambiguities",[])
    current = {work["object_id"]: {prop: evidence.get("current")
                                  for prop,evidence in work.get("properties",{}).items()}
               for work in report.get("works",[])}
    return [{**q, **ambiguities.get(q["id"],{}), **({"prompt":q["prompt"]} if "prompt" in q else {}),
             "context":current.get(q.get("object_id"),{})}
            for q in ranked]


PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
<title>BOLDÜNGO · Choisir la forme d’un ouvrage</title><style>
:root{color-scheme:light;font:17px/1.45 system-ui;color:#17283d;background:#eef3f8}
body{margin:auto;max-width:70rem;padding:1.2rem} h1{font-size:clamp(1.45rem,6vw,2.25rem);line-height:1.15}
h2{font-size:1.2rem} p{max-width:64ch} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:.8rem} fieldset{border:1px solid #aebac7;padding:1rem;margin:1.2rem 0;border-radius:.8rem;background:#fff;min-width:0}
legend{font-weight:bold;padding:.3rem}.card{background:#e8eff7;border:1px solid #a5b2c2;border-radius:.6rem;padding:.65rem;overflow-wrap:anywhere}
.card:has(input:checked){outline:3px solid #057e79;border-color:transparent}.card label{display:block;cursor:pointer;font-weight:bold;min-height:44px}
svg{display:block;width:100%;height:auto;background:#d7e4f0;border-radius:.4rem;margin-bottom:.3rem} .view[hidden]{display:none}
button,select{font:inherit;padding:.45rem .7rem;min-height:44px;border-radius:.4rem} input[type=radio]{width:1.2rem;height:1.2rem;accent-color:#057e79}
button{color:#fff;background:#086862;border:0;cursor:pointer} a{color:#03578c}.photo{max-width:min(100%,420px);height:auto;max-height:300px}
.location{display:inline-block;width:4rem;height:2.5rem;vertical-align:middle;margin-left:.4rem}
@media(max-width:500px){body{padding:.75rem}fieldset{padding:.65rem}.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:.5rem}.card{padding:.4rem;font-size:.875rem}}
</style></head><body>
<h1>Quel ouvrage ressemble à la réalité ?</h1>
<p>Ces maquettes montrent des hypothèses, pas des relevés. Compare leurs formes et leurs accès, pas leurs dimensions. Tu peux choisir « Je ne sais pas ».</p>
<label for="view">Angle</label> <select id="view">__VIEWS__</select>
<form id="choices">__CARDS__<button id="save" type="submit">Enregistrer les réponses</button></form>
<p id="status" role="status"></p><script>
"use strict";
document.querySelector("#view").addEventListener("change", (e) => {
  for (const s of document.querySelectorAll(".view")) s.hidden = s.dataset.view !== e.target.value;
});
document.querySelector("#choices").addEventListener("submit", (event) => {
  event.preventDefault();
  const answers = Object.fromEntries([...new FormData(event.currentTarget)].map(([key,value]) => [key, value === "unknown" ? null : value]));
  const file = new Blob([JSON.stringify(answers, null, 2)+"\n"], {type:"application/json"});
  const url = URL.createObjectURL(file);
  const a = document.createElement("a");
  a.href = url; a.download = "reponses-boldungo.json"; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  document.querySelector("#status").textContent = Object.keys(answers).length ? "Fichier de réponses préparé." : "Aucune sélection. Le fichier ne modifie pas la maquette.";
});
</script></body></html>"""


def crop_photo(region, photos):
    """Only embed the indicated pixels from an explicitly provided local file."""
    view = _id(region["view"])
    if view not in photos or "bbox" not in region:
        return ""
    from PIL import Image, ImageOps
    x0,y0,x1,y1 = region["bbox"]
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("invalid normalized photo crop")
    with Image.open(Path(photos[view])) as source:
        raster = ImageOps.exif_transpose(source)
        w,h = raster.size
        patch = raster.crop((floor(x0*w),floor(y0*h),ceil(x1*w),ceil(y1*h))).convert("RGB")
        patch.thumbnail((640,420))
        buf = BytesIO()
        patch.save(buf,format="JPEG",quality=88)
    return '<img class="photo" alt="Zone de la photo indiquée par le moteur" src="data:image/jpeg;base64,' + b64encode(buf.getvalue()).decode("ascii") + '">'


def render(report, output, *, photos=None):
    output = Path(output)
    output.mkdir(parents=True,exist_ok=True)
    cards, files = [], []
    ids = set()
    for q in selected_questions(report):
        qid = _id(q["id"])
        if qid in ids:
            raise ValueError("duplicate question")
        ids.add(qid)
        models = [(h,geometry(q,h)) for h in q["hypotheses"]]
        all_pieces = [p for _,model in models for p in model]
        bounds = [_bounds(all_pieces,i) for i in range(len(VIEWS))]
        options = []
        choices = set()
        for h,model in models:
            oid = _id(h["id"])
            if oid == "unknown" or oid in choices:
                raise ValueError("reserved or repeated option ID")
            choices.add(oid)
            label = escape(h["label"])
            previews, link = "", ""
            if model:
                # The unknown state gets a distinct caption without creating a fictitious solid.
                previews = "".join(
                    f'<div class="view" data-view="{i}"'+(" hidden" if i else "")+
                    f'><svg viewBox="0 0 320 190" role="img" aria-label="{label} · {name}">'
                    + projection(model,i,bounds[i])+"</svg></div>" for i,name in enumerate(VIEWS))
                name = f"variante-{len(cards)+1}-{len(options)+1}.obj"
                (output/name).write_text(obj_text(model),encoding="utf-8")
                files.append(name)
                link = f'<a href="{name}" download>Télécharger la maquette OBJ</a>'
                if q.get("family") == "volume" and option_value(q,h) == "unknown":
                    link += "<p>Espace non construit : son état reste inconnu.</p>"
            else:
                previews = "<p>Pas de miniature pour cette hypothèse.</p>"
            options.append(f'<div class="card"><label>{previews}<input type="radio" name="{qid}" value="{oid}"> {label}</label>{link}</div>')
        region = q.get("photo_region")
        locus = ""
        if isinstance(region,dict) and region.get("view"):
            view = escape(str(region["view"]))
            photo = crop_photo(region, photos or {})
            locus = f'<p>Repère : photo <strong>{view}</strong>'
            if not photo and region.get("bbox"):
                x0,y0,x1,y1 = region["bbox"]
                locus += (
                    '<svg class="location" viewBox="0 0 100 70" role="img" aria-label="Position de la zone dans la photo">'
                    f'<rect x="{100*x0:.2f}" y="{70*y0:.2f}" width="{100*(x1-x0):.2f}" '
                    f'height="{70*(y1-y0):.2f}" fill="#00867d" stroke="#243649" stroke-width="2"/></svg>')
            locus += "</p>" + photo
        prompt = q.get("prompt") or q.get("label") or qid
        label = q.get("label",qid)
        detail = f"<h2>{escape(label)}</h2>" if label != prompt else ""
        cards.append(f'<fieldset><legend>{escape(prompt)}</legend>{detail}{locus}<div class="grid">'+"".join(options)+
                      f'</div><p><label><input type="radio" name="{qid}" value="unknown"> Je ne sais pas</label></p></fieldset>')
    page = PAGE.replace("__VIEWS__", "".join(f'<option value="{i}">{name}</option>' for i,name in enumerate(VIEWS)))
    page = page.replace("__CARDS__","".join(cards) or "<p>Aucune question à poser à partir des indices disponibles.</p>")
    (output/"index.html").write_text(page,encoding="utf-8")
    return files


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--photos", type=Path, help="optional JSON map from view IDs to local image files; HTML will contain private crops if inputs are private")
    args = cli.parse_args()
    photos = json.loads(args.photos.read_text(encoding="utf-8")) if args.photos else {}
    if args.photos:
        photos = {view: args.photos.parent / path for view,path in photos.items()}
    files = render(json.loads(args.report.read_text(encoding="utf-8")), args.output, photos=photos)
    print(f"{len(files)} OBJ, {args.output/'index.html'}")
