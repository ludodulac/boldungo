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
out = Path(output)
out.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
palette = {
    "enduit": (.85,.84,.78), "mitoyen": (.36,.38,.35), "béton": (.69,.65,.57),
    "soubassement": (.46,.46,.39), "bois": (.75,.50,.29), "structure": (.44,.31,.21),
    "vitrage": (.15,.23,.26), "verre diffus": (.29,.40,.44), "encadrement": (.69,.62,.48),
    "châssis": (.86,.86,.81), "zinc": (.22,.25,.28), "parvis": (.47,.48,.47),
    "cour": (.52,.48,.41), "enduit sous abri": (.48,.46,.41), "trait de coupe": (.95,.47,.23),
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
wall_views = {k:r["view"].upper() for k,r in plan["facades"].items()}
mount = {
    "front": (D,lambda u,z,t:(L-t,u,z)),
    "side": (L,lambda u,z,t:(L-u,D-t,z)),
    "garden": (L,lambda u,z,t:(u,t,z)),
    "closure": (D,lambda u,z,t:(t,D-u,z)),
}
wall_openings={}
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
    zz=sorted({foot,.32,H,*((shade_cap,) if k=="garden" else ()),*(v for _,_,c,d,_ in apertures for v in (c,d))})
    for a,b in zip(xx,xx[1:]):
        for c,d in zip(zz,zz[1:]):
            if any(l<(a+b)/2<r and low<(c+d)/2<hi for l,r,low,hi,_ in apertures):
                continue
            cover=k=="garden" and shadow_min<=(a+b)/2<=shadow_max and d<=shade_cap
            mat="enduit sous abri" if cover else "soubassement" if d<=.32 else "enduit"
            tile(panel_name[k],a,b,c,d,0,.19,mat,"déduit" if views else "supposé")
    for a,b,c,d,role in apertures:
        tile(role,a,b,c,d,.115,.143,"verre diffus" if role=="pavés de verre" else "vitrage","observé")
        for u,v,w,t in ((a-.055,b+.055,c-.05,c+.02),(a-.055,b+.055,d-.02,d+.06),
                        (a-.06,a+.025,c,d),(b-.025,b+.06,c,d)):
            tile("tableau",u,v,w,t,-.03,.10,"encadrement","déduit")
        if role=="pavés de verre":
            for j in range(1,5):
                x=a+(b-a)*j/5
                tile("joint vertical",x-.012,x+.012,c,d,.070,.101,"encadrement","déduit")
                z=c+(d-c)*j/5
                tile("joint horizontal",a,b,z-.012,z+.012,.070,.101,"encadrement","déduit")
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
        views="P2",note="signe visuellement plausible, pente non mesurée")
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
    box("Retour vers mur",x1-.36,x1,y0,0,bay_bottom,slab_lo,"béton",
        note="fin du volume couvert inconnue")
    mouth=(1,0,x0,(y0+.39)/2)
    lintel=((x0,-.19,slab_lo),(x0,y0+.39,slab_lo))
box("Parapet du palier",x0+.02,x1,y0,y0+t,deck,deck+.83,"béton",
    evidence="déduit",views="P4 P5")
if variant!="frontale":
    turn_edge=min(-.05,max(y0+.46,local.get("stair_turn_y",-.78)+.025)) if variant=="hybride" else y0+.46
    box("Retour de parapet",x0,x0+t,y0,turn_edge,deck,deck+.83,"béton",
        evidence="déduit",views="P4 P5",note="ne traverse pas la volée haute")

collection("Escalier | deux volées, raccord intermédiaire provisoire")
xlow0,xlow1=-1.52,-.65
lower_far=y0-1.83
lower_near=y0+.045
turn_near=lower_near
upper_near=lower_near
if variant=="hybride":
    # Separate the pedestrian route to the doorway from the raised turn.
    xlow0=local.get("low_stair_x",-2.5)
    xlow1=xlow0+.91
    lower_far=y0-.23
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
extrude("Joue basse maçonnée",[(xlow0-off,y,z) for y,z in ring],[(xlow0,y,z) for y,z in ring],
        "béton",evidence="déduit",views="P5",note="prolongement vers le sol visible, géométrie cachée")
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
    extrude("Parapet haut continu",[(x,upper_near,z) for x,z in sr],
            [(x,upper_near+.12,z) for x,z in sr],"béton",evidence="déduit",views="P4 P5")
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
prism("Platelage continu",v,deck-.13,deck,"bois",evidence="déduit",views="P3 P4 P5",
      note="retour ou pan oblique : variantes, pas une certitude")
for v1,v2 in zip(v[1:-1],v[2:]):
    for h in (.06,.81):
        bar("Lisse",(*v1,deck+h),(*v2,deck+h),.073,"bois",evidence="observé",views="P3")
    n=max(1,math.ceil(math.dist(v1,v2)/.17))
    for j in range(n+1):
        u=j/n
        q=tuple((1-u)*a+u*b for a,b in zip(v1,v2))
        bar("Barreau",(*q,deck+.06),(*q,deck+.82),.047,"bois",evidence="observé",views="P3")
# Position is independent of the number of balusters and has positive contacts.
px,py = local.get("wood_post_along_facade",.76)*L,-d+.12
beam_bottom=deck-.33
box("Poutre du front",x1,x_end-(.54 if variant=="hybride" else 0),py-.08,py+.08,beam_bottom,deck-.13,"structure",evidence="déduit",views="P3")
box("Poteau décalé",px-.085,px+.085,py-.085,py+.085,foot,beam_bottom,"structure",
    evidence="observé",views="P3",note="coordonnées au sol non mesurées")
for sign in (-1,1):
    bar("Renfort Y",(px,py,beam_bottom-.53),(px+sign*.52,py,beam_bottom),.09,
        "structure",evidence="observé",views="P3")
collection("Contexte | voisin non modélisé")
box("Mitoyen, masse simplifiée",-3.25,0,.06,D-.08,foot,H-.68,"mitoyen",views="P3 P5")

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
    "shell_units":"relative, scale chosen only for drawing",
    "closure":"supposée", "variant":variant
}
(out/"checks.json").write_text(json.dumps(controls,indent=2,ensure_ascii=False))
scene["evaluation"]="Architecture provisoire, pas de cotes du propriétaire, ni métrique ni validée"
scene["variant"]=variant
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
