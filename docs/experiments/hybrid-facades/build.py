"""Blender adapter for rectified facade panels with editable architectural objects.

blender -b --python build.py -- PLAN CAMERAS OUTPUT VARIANT
A camera file is read-only and affects renders only. No photo assets are packed.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

plan_file, camera_file, output, variant = sys.argv[sys.argv.index("--") + 1:]
if variant not in ("lateral", "frontale", "hybride"):
    raise ValueError(variant)
plan = json.loads(Path(plan_file).read_text())
functional = plan.get("functional_state")
F = functional["objects"] if functional else {}
if functional:
    from importlib.util import module_from_spec, spec_from_file_location
    path = Path(__file__).resolve().parents[3] / "backend/brickhouse/vision/functional_architecture.py"
    spec = spec_from_file_location("functional_architecture", path)
    rules = module_from_spec(spec)
    spec.loader.exec_module(rules)
    beam_and_post, deck_footprint = rules.beam_and_post, rules.deck_footprint
    developable_mass, opening_base, rake_profile = rules.developable_mass, rules.opening_base, rules.rake_profile

out = Path(output)
out.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
palette = {
    "enduit": (.85,.84,.78), "mitoyen": (.36,.38,.35), "béton": (.69,.65,.57),
    "soubassement": (.46,.46,.39), "enduit de soubassement": (.76,.75,.70), "bois": (.75,.50,.29), "structure": (.44,.31,.21),
    "vitrage": (.15,.23,.26), "verre diffus": (.29,.40,.44), "encadrement": (.69,.62,.48),
    "châssis": (.86,.86,.81), "zinc": (.22,.25,.28), "parvis": (.47,.48,.47),
    "cour": (.52,.48,.41), "vantail plein": (.29,.33,.32), "poignée": (.71,.69,.56), "enduit sous abri": (.48,.46,.41), "trait de coupe": (.95,.47,.23),
}
mats = {}
for k, rgb in palette.items():
    mats[k] = bpy.data.materials.new(k)
    mats[k].diffuse_color = (*rgb,1)
group = scene.collection


def collection(name):
    global group
    group = bpy.data.collections.new(name)
    scene.collection.children.link(group)


def shell_mesh(name, verts, faces, mat, evidence, views, note):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(data)
    bm.free()
    ob = bpy.data.objects.new(name, data)
    group.objects.link(ob)
    ob.data.materials.append(mats[mat])
    ob["provenance"] = evidence
    ob["views"] = views
    ob["inconnues"] = note
    return ob


def extrude(name, lower, upper, mat, evidence="supposé", views="", note="dimensions non mesurées"):
    n = len(lower)
    return shell_mesh(name, lower+upper, [tuple(reversed(range(n))),tuple(range(n,2*n))]+
        [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)], mat, evidence, views, note)


def rect(x0,x1,y0,y1):
    if not (x0<x1 and y0<y1):
        raise ValueError((x0,x1,y0,y1))
    return [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]


def prism(n,foot,z0,z1,mat,**kw):
    if z0>=z1:
        raise ValueError((z0,z1))
    return extrude(n,[(*p,z0) for p in foot],[(*p,z1) for p in foot],mat,**kw)


def box(n,x0,x1,y0,y1,z0,z1,mat,**kw):
    return prism(n,rect(x0,x1,y0,y1),z0,z1,mat,**kw)


def bar(name,a,b,size,mat,**kw):
    a,b=Vector(a),Vector(b)
    rot=(b-a).to_track_quat("Z","Y")
    r=rect(-size/2,size/2,-size/2,size/2)
    return extrude(name,*[[tuple(q+rot@Vector((x,y,0))) for x,y in r] for q in (a,b)],mat,**kw)


s = plan["shell"]
L,D,H = s["length"],s["depth"],s["eave"]
panel_name = {"front":"Pignon rue","side":"Façade latérale","garden":"Façade jardin","closure":"Fermeture non observée"}
if variant == "hybride":
    # Optionally use audited local observations for subassembly proportions only.
    local = plan.get("module",{})
else:
    local = {}
# Slope is independent from the common eave datum; positive when going uphill.
slope = local.get("slope_prior",.055)
deck = local.get("deck_height_over_eave",.355)*H
turn = deck*local.get("turn_over_deck",.48)
foot = -.12
def bounded_proportion(key, default, low, high):
    value = float(local.get(key, default))
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{key} must remain in [{low}, {high}]")
    return value


wall_views = {k:r["view"].upper() for k,r in plan["facades"].items()}
mount = {
    "front": (D,lambda u,z,t:(L-t,u,z)),
    "side": (L,lambda u,z,t:(L-u,D-t,z)),
    "garden": (L,lambda u,z,t:(u,t,z)),
    "closure": (D,lambda u,z,t:(t,D-u,z)),
}
wall_openings={}
opening_controls={}
for k,(length,coords) in mount.items():
    f=plan["facades"].get(k,{})
    views=wall_views.get(k,"")
    collection(panel_name[k] + (" | "+views if views else " | supposée"))
    def tile(n,a,b,c,d,dep0,dep1,material,status):
        ring=[(a,c),(b,c),(b,d),(a,d)]
        return extrude(n,[coords(u,z,dep0) for u,z in ring],[coords(u,z,dep1) for u,z in ring],
                       material,evidence=status,views=views,note="épaisseur non mesurée")
    apertures=[]
    for a,c,b,d,role in f.get("openings",[]):
        c,d=c*H,d*H
        if k=="garden" and functional and role in {"porte","baie"}:
            role_key="left" if role=="porte" else "right"
            role=F[role_key]["role"]
            c=opening_base(role,c,deck)
            if role in {"door","french_door"}:
                d=max(c+.25,d)
        else:
            if k=="garden" and role=="porte":
                c=deck
            if k=="garden" and role=="baie":
                c=max(c,deck+.11)
        apertures.append((a*length,b*length,c,d,role))
    wall_openings[k]=apertures
    shadow_min, shadow_max = local.get("mouth_x_over_eave",-.1/H)*H, .275*L
    wall_breaks = (max(0.,shadow_min),shadow_max) if k=="garden" else ()
    shade_cap=deck-local.get("slab_drop_over_eave",.125)*H
    xx=sorted({0,length,*wall_breaks,*(v for a,b,*_ in apertures for v in (a,b))})
    band = float(local.get("side_base_band_z", .32)) if k == "side" else .32
    if not foot < band < H:
        raise ValueError("side_base_band_z must lie between foot and eave")
    zz=sorted({foot,band,H,*((shade_cap,) if k=="garden" else ()),*(v for _,_,c,d,_ in apertures for v in (c,d))})
    for a,b in zip(xx,xx[1:]):
        for c,d in zip(zz,zz[1:]):
            if any(l<(a+b)/2<r and low<(c+d)/2<hi for l,r,low,hi,_ in apertures):
                continue
            cover=k=="garden" and shadow_min<=(a+b)/2<=shadow_max and d<=shade_cap
            mat = ("enduit sous abri" if cover else "soubassement" if d <= .32
                   else "enduit de soubassement" if k == "side" and d <= band else "enduit")
            tile(panel_name[k],a,b,c,d,0,.19,mat,"déduit" if views else "supposé")
    for a,b,c,d,role in apertures:
        style={"door":"Porte simple","french_door":"Porte-fenêtre","window":"Fenêtre",
               "unresolved_aperture":"Baie non tranchée"}.get(role,role)
        leaf=tile(style,a,b,c,d,.115,.143,
                  "vantail plein" if role=="door" else "verre diffus" if role=="pavés de verre" else "vitrage","observé")
        if functional:
            leaf["functional_role"]={"porte":"door","fenêtre":"window","baie":"unresolved_aperture"}.get(role,role)
            if k=="garden" and role in {"door","french_door","window","unresolved_aperture"}:
                slot="left" if (a+b)/2 < length/2 else "right"
                leaf["architecture_id"]=slot
                leaf["type_evidence"]="réponse du propriétaire" if slot in functional.get("owner_evidence",{}) else "lecture photographique provisoire"
                opening_controls[slot]={"position":[(a+b)/2,c,d],"object":leaf.name,"role":role}
        for u,v,w,t in ((a-.055,b+.055,c-.05,c+.02),(a-.055,b+.055,d-.02,d+.06),
                        (a-.06,a+.025,c,d),(b-.025,b+.06,c,d)):
            tile("tableau",u,v,w,t,-.03,.10,"encadrement","déduit")
        if role=="pavés de verre":
            for j in range(1,5):
                x=a+(b-a)*j/5
                tile("joint vertical",x-.012,x+.012,c,d,.070,.101,"encadrement","déduit")
                z=c+(d-c)*j/5
                tile("joint horizontal",a,b,z-.012,z+.012,.070,.101,"encadrement","déduit")
        elif role=="door":
            x=a+.85*(b-a)
            h=c+.46*(d-c)
            tile("Poignée du vantail unique",x-.020,x+.020,h-.024,h+.026,.048,.118,"poignée","supposé")
        else:
            tile("montant",(a+b)/2-.024,(a+b)/2+.024,c,d,.061,.118,"châssis","déduit")

collection("Toiture | rive observée, pans déduits")
u,z = plan["facades"]["front"]["ridge"][0]
peak=min(.60,max(.40,u))*D
ridge=max(.18,min(1.3,H*(z-1)))
for x,dx in ((0,.19),(L,-.19)):
    ring=[(0,H),(D,H),(peak,H+ridge)]
    extrude("Pignon",[(x,y,h) for y,h in ring],[(x+dx,y,h) for y,h in ring],
            "enduit",evidence="déduit" if x else "supposé",views="P1" if x else "")
for a,b in ((-.16,peak),(peak,D+.16)):
    f=lambda y:H+ridge*(1-abs(y-peak)/(peak+.16 if y<peak else D-peak+.16))
    poly=rect(-.19,L+.19,a,b)
    extrude("Pan de toiture",[(x,y,f(y)) for x,y in poly],[(x,y,f(y)+.10) for x,y in poly],
            "zinc",evidence="déduit",views="P1 P2 P3",note="zinc possible, pente du pan arrière supposée")

collection("Sol | niveaux et pente distincts de la toiture")
box("Jardin", -3.2,L+2.7,-5.7,0,-.31,foot,"cour")
box("Parvis",L,L+2.8,0,D,-.31,foot,"parvis")
poly=rect(0,L+2.8,D,D+3.1)
extrude("Rue en pente",[(x,y,-.31) for x,y in poly],
        [(x,y,foot+slope*max(0,L-x)) for x,y in poly],"parvis",
        views="P2",note="profil relatif, raccordements masqués extrapolés, pente physique inconnue")
bar("Descente", (L+.023,D+.023,foot),(L+.023,D+.023,H),.055,"zinc",
    evidence="observé",views="P2")

collection("Palier béton | hypothèses latérale / frontale")
x0,x1=local.get("mouth_x_over_eave",-.1/H)*H,.275*L
t=.19
if "mouth_span_to_visible_pier" in local:
    # Preserve the ratio, not the rejected absolute island-to-shell pose.
    # This point is on the jamb at 70% of its visible height, not on the ground.
    nominal_pier=deck+.83-(foot+.30*(deck-.32-foot))
    mouth_span=local["mouth_span_to_visible_pier"]*nominal_pier
    # Side-wall thickness .39; the left opening starts at the host reveal -.19.
    y0=-mouth_span-.58
else:
    y0=-local.get("landing_depth_over_eave",.31)*H
slab_lo=deck-local.get("slab_drop_over_eave",.125)*H
bay_bottom=foot
box("Dalle du palier",x0,x1,y0,.04,slab_lo,deck,"béton",
    evidence="déduit",views="P4 P5",note="épaisseur et profondeur non mesurées")
# The contrasted area is a void between solids; never draw a black door to fake it.
if variant=="frontale":
    box("Joue G",x0,x0+.37,y0,0,bay_bottom,slab_lo,"béton")
    box("Joue D",x1-.44,x1,y0,0,bay_bottom,slab_lo,"béton")
    mouth=(0,1, (x0+x1)/2,y0)
    lintel=((x0+.37,y0,slab_lo),(x1-.44,y0,slab_lo))
else:
    box("Voile côté jardin",x0,x1,y0,y0+.39,bay_bottom,slab_lo,"béton",
        evidence="déduit",views="P4 P5")
    if not functional or developable_mass(F.get("concrete_bay",{}).get("state","unknown")):
        box("Retour vers mur",x1-.36,x1,y0,0,bay_bottom,slab_lo,"béton",
            note="fin du volume couvert inconnue")
    mouth=(1,0,x0,(y0+.39)/2)
    lintel=((x0,-.19,slab_lo),(x0,y0+.39,slab_lo))
landing_rail=box("Parapet du palier",x0+.02,x1,y0,y0+t,deck,deck+.83,"béton",
    evidence="déduit",views="P4 P5")
landing_rail["functional_role"]="parapet"
if variant!="frontale":
    turn_edge=min(-.05,max(y0+.46,local.get("stair_turn_y",-.78)+.025)) if variant=="hybride" else y0+.46
    return_rail_obj=box("Retour de parapet",x0,x0+t,y0,turn_edge,deck,deck+.83,"béton",
        evidence="déduit",views="P4 P5",note="ne traverse pas la volée haute")
    return_rail_obj["functional_role"]="parapet"

collection("Escalier | deux volées, raccord intermédiaire provisoire")
xlow0,xlow1=-1.52,-.65
lower_far=y0-1.83
lower_near=y0+.045
turn_near=lower_near
upper_near=lower_near
if variant=="hybride":
    # Separate the pedestrian route to the doorway from the raised turn.
    xlow0=local.get("low_stair_x",-2.5)
    xlow1=xlow0+bounded_proportion("low_stair_width", .91, .55, 1.5)
    lower_far=y0-bounded_proportion("low_stair_foot_offset", .23, .04, 1.15)
    lower_near=local.get("stair_turn_y",-.78)
    turn_near=upper_near=lower_near
    turn_width=.77
    box("Repos au changement de direction",xlow0,xlow1,turn_near,turn_near+turn_width,foot,turn,"béton")
else:
    box("Repos au changement de direction",xlow0,x0,turn_near,turn_near+.77,foot,turn,"béton")
n1,n2=local.get("steps",(7,8))
for i in range(n1):
    ya=lower_far+(lower_near-lower_far)*i/n1
    yb=lower_far+(lower_near-lower_far)*(i+1)/n1
    z=foot+(turn-foot)*(i+1)/n1
    box("Marche basse",xlow0,xlow1,ya,yb,foot,z,"béton",evidence="déduit",views="P5",
        note="nombre exact et détail des marches occultés")
off=.135
ring=[(lower_far,foot),(lower_near,foot),(lower_near,turn+.79),(lower_far,foot+.79)]
lower_rail_obj=extrude("Joue basse maçonnée",[(xlow0-off,y,z) for y,z in ring],[(xlow0,y,z) for y,z in ring],
        "béton",evidence="déduit",views="P5",note="prolongement vers le sol visible, géométrie cachée")
lower_rail_obj["functional_role"]="parapet"
if functional:
    inner_rail=extrude("Deuxième joue de la volée basse",[(xlow1,y,z) for y,z in ring],
        [(xlow1+off,y,z) for y,z in ring],"béton",evidence="déduit",views="P5",
        note="deux rives inclinées visibles ; géométrie et fondations non mesurées")
    inner_rail["functional_role"]="parapet"
for i in range(n2):
    # Upper flight proceeds along the wall. It is not a solid obstruction.
    start=xlow1 if variant=="hybride" else xlow0
    a=start+(x0-start)*i/n2
    b=start+(x0-start)*(i+1)/n2
    z=turn+(deck-turn)*(i+1)/n2
    box("Marche haute",a,b,upper_near,upper_near+.69,max(foot,z-.14),z,"béton",
        evidence="déduit",views="P4 P5",note="support derrière l’ouvrage inconnu")
if variant=="hybride":
    sr=[(xlow1,turn-.12),(x0,deck-.12),(x0,deck+.81),(xlow1,turn+.81)]
    if functional and F["stairs"]["upper_to_ground"]:
        sr=rake_profile(xlow1,x0,turn,deck,.81,foot,True)
    upper_rail_obj=extrude("Joue haute au sol" if functional and F["stairs"]["upper_to_ground"] else "Parapet haut continu",
            [(x,upper_near,z) for x,z in sr],
            [(x,upper_near+.12,z) for x,z in sr],"béton",evidence="déduit",views="P4 P5",
            note="prolongement confirmé par le propriétaire ; profil et appuis hypothétiques" if functional and F["stairs"]["upper_to_ground"]
            else "bas masqué ; le support n’est pas établi")
    upper_rail_obj["functional_role"]="parapet"
    if functional and F["stairs"]["return_rail"]:
        # Opposite the upper-flight departure: enclosure continues on exposed edges only.
        rail_height=turn+.79
        tr=box("Parapet du repos, côté extérieur",xlow0-off,xlow0,turn_near,turn_near+.77,
               foot,rail_height,"béton",note="retour déduit, trajet ouvert")
        tr["functional_role"]="parapet"
        tr=box("Parapet en retour du repos",xlow0-off,xlow1+.06,turn_near+.67,turn_near+.77,
               foot,rail_height,"béton",note="ne traverse ni la volée ni l’arrivée")
        tr["functional_role"]="parapet"
        # Bridge the exposed inner cheek from the lower flight to the upper sloping wall.
        tr=box("Jonction des deux parapets",xlow1,xlow1+.135,turn_near-.035,turn_near+.124,
               foot,rail_height,"béton",note="assemblage au changement de direction, réglage provisoire")
        tr["functional_role"]="parapet"
else:
    bar("Ligne inclinée du parapet haut",(xlow0,lower_near,turn+.68),(x0,lower_near,deck+.69),
        .15,"béton",evidence="déduit",views="P4 P5")
# Lower masonry, turn and upper treads remain distinct objects.
# Whether this route occludes the mouth is evaluated below instead of hidden.

collection("Terrasse | platelage, garde-corps et renforts")
x_end=.96*L
d=local.get("timber_depth_over_eave",.33)*H
v=[(x1,0), (x1,-d), (x_end-.54,-d), (x_end,-d+.49), (x_end,0)] if variant=="hybride" else [
    (x1,0),(x1,-d),(x_end,-d),(x_end,0)]
if functional:
    edge=F["deck"]["edge"]
    v,outer_corner=deck_footprint(x1,x_end,d,edge,.24 if edge=="oblique" else .49)
prism("Platelage continu",v,deck-.13,deck,"bois",evidence="déduit",views="P3 P4 P5",
      note="côté oblique confirmé, décalage non mesuré" if functional and edge=="oblique"
      else "retour ou pan oblique : variantes, pas une certitude")
guard_height=bounded_proportion("timber_guard_height", .81, .55, 1.25)
post_setback=bounded_proportion("timber_post_setback", .32, .20, .75)
brace_extension=bounded_proportion("timber_brace_extension", .52, .31, 1.)
brace_drop=bounded_proportion("timber_brace_drop", .53, .30, .85)
for v1,v2 in zip(v[1:-1],v[2:]):
    for h in (.06,guard_height):
        bar("Lisse",(*v1,deck+h),(*v2,deck+h),.073,"bois",evidence="observé",views="P3")
    n=max(1,math.ceil(math.dist(v1,v2)/.17))
    for j in range(n+1):
        u=j/n
        q=tuple((1-u)*a+u*b for a,b in zip(v1,v2))
        bar("Barreau",(*q,deck+.06),(*q,deck+guard_height+.01),.047,"bois",evidence="observé",views="P3")
# Position is independent of the number of balusters and has positive contacts.
px,py = local.get("wood_post_along_facade",.76)*L,-d+.12
right=x_end-(.54 if variant=="hybride" else 0)
tips=[px-.52,px+.52]
if (functional and plan.get("functional_review", {}).get("shared_deck_guard_return")
        and F["deck"]["edge"] == "oblique"):
    # The wooden apron overhangs its adjoining concrete deck. Bridge only
    # their outside interruption, not the walkable interface behind it.
    gap = rules.exposed_edge_return(y0 + t / 2, -d)
    if gap:
        for h in (.06, guard_height):
            ob=bar("Lisse de raccord du garde-corps",
                   (x1,gap[0],deck+h),
                   (x1,gap[1]+.025,deck+h),.073,"bois",
                   evidence="supposé",views="P3 P4",
                   note="joint exact masqué ; retour plausible pour éviter une discontinuité")
            ob["functional_role"]="guardrail"
        count=max(1,math.ceil((gap[1]-gap[0])/.17))
        for j in range(count):
            y=gap[0]+(gap[1]-gap[0])*(j+.5)/count
            bar("Barreau de raccord",(x1,y,deck+.06),(x1,y,deck+guard_height),.047,
                "bois",evidence="supposé")["functional_role"]="guardrail"
if functional:
    right=outer_corner[0]
    (px,py),tips=beam_and_post((x1,right),outer_corner,F["post"]["mode"],inset=post_setback)
    if "timber_brace_extension" in local:
        tips=(max(x1+.035,px-brace_extension),min(right-.035,px+brace_extension))
beam_bottom=deck-.33
beam_ob=box("Poutre du front",x1,right,py-.08,py+.08,beam_bottom,deck-.13,"structure",evidence="déduit",views="P3")
beam_ob["functional_role"]="beam"
post_ob=box("Poteau en Y" if functional else "Poteau décalé",px-.085,px+.085,py-.085,py+.085,foot,beam_bottom,"structure",
    evidence="observé",views="P3",note="coordonnées au sol non mesurées")
post_ob["functional_role"]="support"
for target in tips:
    bar("Renfort Y",(px,py,beam_bottom-brace_drop),(target,py,beam_bottom),.09,
        "structure",evidence="observé",views="P3")["functional_role"]="brace"
if not functional or developable_mass(F["behind_stairs"]["state"]):
    collection("Contexte | voisin non modélisé")
    box("Mitoyen, masse simplifiée",-3.25,0,.06,D-.08,foot,H-.68,"mitoyen",views="P3 P5")["functional_role"]="context_mass"
if functional and developable_mass(F["below_deck"]["state"]):
    box("Hypothèse : clôture sous le bois",x1+.08,right-.05,py+.31,py+.45,foot,deck-.13,"béton",
        note="occultation et fermeture doivent rester distinctes")["functional_role"]="wall"

bpy.context.view_layer.update()
geometry=[o for o in scene.objects if o.type=="MESH"]


def ray(o,d,maxdist):
    o,d=Vector(o),Vector(d)
    best=maxdist+1
    what=None
    for ob in geometry:
        inv=ob.matrix_world.inverted()
        hit,p,_,_=ob.ray_cast(inv@o,inv.to_3x3()@d)
        if hit:
            t=(ob.matrix_world@p-o).dot(d)
            if 1e-5<t<=maxdist and t<best:
                best,what=t,ob.name
    return (best,what) if what else None


axis_x,axis_y,MX,MY=mouth
samples=[]
origins=[]
for j in (.23,.50,.77):
    for h in (.16,.42,.67,.85):
        lat=((x0+.37)+(x1-.44-x0-.37)*j) if axis_y else (y0+.39)*j
        if axis_x:
            o=(x0-.06,lat,foot+h*(slab_lo-foot))
        else:
            o=(lat,y0-.06,foot+h*(slab_lo-foot))
        origins.append(o)
        samples.append(ray(o,(axis_x,axis_y,0),.9))
controls={
    "parts":len(geometry),
    "covered_mouth_clear_within_relative_0_9":sum(x is None for x in samples),
    "mouth_hits":samples,
    "simulated_stops_within_2_5_units":[ray(o,(axis_x,axis_y,0),2.5) for o in origins],
    "approach_clear_count":[ray((o[0]-axis_x*.65,o[1]-axis_y*.65,o[2]),
                                (axis_x,axis_y,0),.65) is None for o in origins].count(True),
    "stair_turn_height_gap":abs((foot+(turn-foot))-turn),
    "stair_upper_height_gap":abs((turn+(deck-turn))-deck),
    "upper_landing_plan_join":bool(upper_near<.04 and upper_near+.69>y0),
    "post_ground":ray((px,py,foot+.014),(0,0,-1),.35),
    "post_beam":ray((px,py,beam_bottom-.014),(0,0,1),.35),
    "opening_axis":[axis_x,axis_y,0],
    "lintel_ends":lintel,
    "stairs_indicative":[n1,n2],
    "landing_depth_over_eave":-y0/H,
    "mouth_span_to_visible_pier":local.get("mouth_span_to_visible_pier"),
    "cheek_top_ends":[[xlow0-off,lower_near,turn+.79],[xlow0-off,lower_far,foot+.79]],
    "wall_shell":[L,D,H],
    "stair_runs":[lower_near-lower_far,x0-(xlow1 if variant=="hybride" else xlow0)],
    "functional": {
        "openings":opening_controls,"deck_outline":v,"corner_distance":math.hypot(right-px,-d-py),
        "walkable_lane_rays": [[y,z,ray((x0-.96,y,z),(1,0,0),1.88)] for y in (y0+.49,y0+.65,y0+.81)
                               for z in (.24,.73,1.30,1.69)],
        "under_timber_rays": [[q,z,ray((q,-d-.15,z),(0,1,0),d-.01)]
                               for q in (x1+.28,(x1+px)/2,px+.19) for z in (.28,.90,1.44)],
        "coordinates":{"left_edge":x0,"landing_out_y":y0,"upper_near":upper_near,"lower_start":lower_far,
                       "lower_stop":lower_near,"lower_outer_x":xlow0-off,"lower_inner_x":xlow1,
                       "post":[px,py],"beam_bottom":beam_bottom,"ground_z":foot},
    } if functional else None,
    "shell_units":"relative, scale chosen only for drawing",
    "closure":"supposée", "variant":variant, "street_slope_relative":slope,
    "side_render_band_z":local.get("side_base_band_z",.32)
}
(out/"checks.json").write_text(json.dumps(controls,indent=2,ensure_ascii=False))
scene["evaluation"]="Architecture provisoire, pas de cotes du propriétaire, ni métrique ni validée"
scene["variant"]=variant
if functional:
    scene["évidence_propriétaire"]=json.dumps(functional.get("owner_evidence",{}),ensure_ascii=False)
scene["local_view_islands"]=str(plan["view_islands"])
scene.render.engine="BLENDER_WORKBENCH"
shade=scene.display.shading
shade.light="STUDIO";shade.color_type="MATERIAL";shade.show_shadows=False
for light in ("paint.sl","studio.sl"):
    if any(s.name==light for s in bpy.context.preferences.studio_lights):
        shade.studiolight_rotate_z=0
        shade.studio_light=light
        break
shade.show_cavity=True;shade.cavity_type="BOTH";shade.background_type="WORLD"
scene.world.color=(.20,.24,.31)
cam_data=bpy.data.cameras.new("Vue"); cam=bpy.data.objects.new("Vue",cam_data)
scene.collection.objects.link(cam);scene.camera=cam;cam_data.sensor_fit="HORIZONTAL"
views=json.loads(Path(camera_file).read_text())
views.update({
    "entier":{"look":[[14,-16,10],[3,1,2.1],19.5],"image_size":[1250,890],"ortho":True},
    "rue":{"look":[[16,13,9],[3.1,3.8,2.5],17.9],"image_size":[1200,820],"ortho":True},
    "ouvrage":{"look":[[-6.6,-6.8,2.1],[.12,-1.23,1.65],8.3],"image_size":[1120,780],"ortho":True},
    "plan":{"look":[[3.0,1.3,29],[3.0,1.3,0],17.8],"image_size":[1120,830],"ortho":True},
    "coupe":{"look":[[-.4,-18,2.3],[-.4,0,2.3],9.2],"image_size":[1120,700],"ortho":True}
})
for label,p in views.items():
    if label not in {"p1","p2","p3","p4","p5","entier","rue","plan","coupe","ouvrage"}:
        continue
    cuts=[]
    if label=="coupe":
        for ob in geometry:
            dup=ob.copy();dup.data=ob.data.copy();scene.collection.objects.link(dup);ob.hide_render=True
            bm=bmesh.new();bm.from_mesh(dup.data)
            cutter=bmesh.ops.bisect_plane(bm,geom=[*bm.verts,*bm.edges,*bm.faces],dist=.0001,
                plane_co=(0,-1.31,0),plane_no=(0,-1,0),clear_outer=True)
            edges=[e for e in cutter["geom_cut"] if isinstance(e,bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
            if edges:
                dup.data.materials.append(mats["trait de coupe"])
                for face in bmesh.ops.holes_fill(bm,edges=edges,sides=0)["faces"]:
                    face.material_index=len(dup.data.materials)-1
            bm.to_mesh(dup.data);bm.free();cuts.append((ob,dup))
    cam_data.clip_end=20.25 if label=="coupe" else 1000
    w,h=p["image_size"]
    if "look" in p:
        pos,target,lens=p["look"]
        cam.location=pos;cam.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat("-Z","Y").to_euler()
        cam_data.type="ORTHO" if p.get("ortho") else "PERSP"
        cam_data.ortho_scale=lens;cam_data.lens=lens;cam_data.shift_x=cam_data.shift_y=0
    else:
        mx,my=p["principal"]
        cam.matrix_world=(Matrix(p["rotation_rows"]).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        cam.location=p["center"];cam_data.type="PERSP";cam_data.lens=p["focal_px"]*cam_data.sensor_width/w
        cam_data.shift_x=(w/2-mx)/w;cam_data.shift_y=(my-h/2)/w
    scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/(label+".png"))
    bpy.ops.render.render(write_still=True)
    for ob,dup in cuts:
        ob.hide_render=False;bpy.data.objects.remove(dup,do_unlink=True)

for ob in scene.objects:
    ob.hide_render=False
cam_data.clip_end=1000
cam.location=(14,-16,10)
cam.rotation_euler=(Vector((3,1,2.1))-cam.location).to_track_quat("-Z","Y").to_euler()
cam_data.type="ORTHO";cam_data.ortho_scale=19.5
scene.render.resolution_x=1250;scene.render.resolution_y=890
scene.render.filepath="//BOLDUNGO-rendu.png"
bpy.ops.export_scene.gltf(filepath=str(out/"BOLDUNGO.glb"),export_format="GLB",export_extras=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(out/"BOLDUNGO.blend"))
