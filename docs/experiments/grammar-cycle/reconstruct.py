"""Experimental, photo-guided parametric construction; no inherited house mesh.

blender -b -t 4 --python reconstruct.py -- cameras.json output l-side|l-front|u-side|l-return|l-final
Coordinates are relative modeling units. Observations and assumptions are logged separately.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

cameras, dest, style = sys.argv[sys.argv.index("--") + 1:]
if style not in {"l-side", "l-front", "u-side", "l-return", "l-final"}:
    raise ValueError(style)
out = Path(dest)
out.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
group = scene.collection
mats = {}
for k, rgb in {
    "enduit": (.80, .80, .75), "enduit rue": (.73, .75, .73),
    "soubassement": (.52, .48, .43), "béton": (.67, .67, .60),
    "marche": (.52, .51, .47), "couverture": (.18, .21, .24), "trait de coupe": (.86, .43, .22),
    "vitrage": (.12, .20, .24), "verre diffus": (.35, .43, .43),
    "cadre": (.66, .57, .47), "dormant": (.86, .86, .82),
    "bois": (.62, .43, .26), "structure bois": (.42, .34, .25),
    "cour": (.50, .47, .40), "rue": (.31, .33, .34),
    "trottoir": (.57, .55, .50), "contexte": (.48, .46, .42),
}.items():
    mats[k] = bpy.data.materials.new(k)
    mats[k].diffuse_color = (*rgb, 1)


def collection(name):
    global group
    group = bpy.data.collections.new(name)
    scene.collection.children.link(group)


def mesh(name, verts, faces, mat, label="assumed"):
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
    ob["geometry_provenance"] = label
    return ob


def extrude(name, lower, upper, mat, label="assumed"):
    n = len(lower)
    return mesh(name, lower + upper, [tuple(reversed(range(n))), tuple(range(n, 2*n))] +
                [(i, (i+1) % n, (i+1) % n+n, i+n) for i in range(n)], mat, label)


def prism(name, footprint, z0, z1, mat, label="assumed"):
    return extrude(name, [(*p, z0) for p in footprint], [(*p, z1) for p in footprint], mat, label)


def rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def box(n, x0, x1, y0, y1, z0, z1, mat, label="assumed"):
    return prism(n, rect(x0, x1, y0, y1), z0, z1, mat, label)


def bar(name, start, end, size, mat):
    a, b = Vector(start), Vector(end)
    rot = (b-a).to_track_quat("Z", "Y")
    s = size/2
    rings = [[tuple(c + rot@Vector((x, y, 0))) for x, y in rect(-s,s,-s,s)] for c in (a,b)]
    return extrude(name, *rings, mat, "inferred")


# Build in a shared orientation and nominal scale solely for comparison of cameras.
# Sizes and placements below are new hypotheses, not read from the prior model.
L, D, E, ridge = (8.50, 7.08, 6.52, .64) if style in {"l-return","l-final"} else (8.66, 7.30, 6.64, .62)
deck_z, turn_z = 2.73, 1.18
collection("01 | Enveloppe et baies")


def wall(name, length, holes, coords, mat):
    def tile(n, a, b, c, d, f, g, material, label="inferred"):
        ring = [(a,c), (b,c), (b,d), (a,d)]
        return extrude(name+" · "+n, [coords(u,z,f) for u,z in ring],
                       [coords(u,z,g) for u,z in ring], material, label)

    xx = sorted({0, length, *(k for hole in holes for k in hole[:2])})
    zz = sorted({-.24, .38, E, *(k for hole in holes for k in hole[2:4])})
    for a,b in zip(xx,xx[1:]):
        for c,d in zip(zz,zz[1:]):
            if any(x<(a+b)/2<y and h<(c+d)/2<i for x,y,h,i,_ in holes):
                continue
            tile("plein",a,b,c,d,0,.24,"soubassement" if d<=.38 else mat,
                 "assumed" if not holes else "inferred")
    for a,b,c,d,kind in holes:
        tile(kind,a,b,c,d,.135,.165,"verre diffus" if kind=="pavés de verre" else "vitrage")
        for A,B,C,F in [(a-.075,b+.075,c-.06,c+.04),(a-.075,b+.075,d-.04,d+.065),
                         (a-.075,a+.04,c,d),(b-.04,b+.075,c,d)]:
            tile("tableau",A,B,C,F,-.028,.07,"dormant" if kind=="porte" else "cadre")
        if kind == "pavés de verre":
            for j in range(1,5):
                x = a+j*(b-a)/5
                tile("joint vertical",x-.014,x+.014,c,d,.124,.134,"cadre")
            for j in range(1,6):
                z = c+j*(d-c)/6
                tile("joint horizontal",a,b,z-.012,z+.012,.124,.134,"cadre")
        else:
            x=(a+b)/2
            tile("montant",x-.035,x+.035,c,d,.069,.112,"dormant")
            if kind=="porte":
                z=c+.78
                tile("traverse",a,b,z-.038,z+.038,.069,.112,"dormant")


wall("Pignon rue",D,[(1.20,2.38,4.59,6.11,"fenêtre"),(4.62,5.91,4.65,6.15,"fenêtre"),
     (1.21,2.39,2.76,4.10,"fenêtre"),(4.63,5.94,2.76,4.10,"fenêtre"),
     (1.35,2.03,.47,1.58,"fenêtre"),(4.46,6.11,.03,2.06,"porte")],
     lambda u,z,t:(L-t,u,z),"enduit")
wall("Jardin",L,[(.94,1.84,4.88,6.25,"fenêtre"),(.95,1.83,deck_z,3.98,"porte"),
     (5.70,7.40,deck_z+.14,4.02,"baie")],lambda u,z,t:(u,t,z),"enduit")
wall("Rue latérale",L,[(2.37,3.27,4.42,5.92,"fenêtre"),
     (1.75,2.60,.90,1.97,"pavés de verre")],lambda u,z,t:(u,D-t,z),"enduit rue")
wall("Mur mitoyen non vu",D,[],lambda u,z,t:(t,u,z),"enduit")
collection("02 | Toiture et rives")
for x,t in ((0,.22),(L,-.22)):
    yz = [(0,E),(D,E),(D/2,E+ridge)]
    extrude("Pignon", [(x,y,z) for y,z in yz], [(x+t,y,z) for y,z in yz],"enduit","inferred")
for a,b in [(-.15,D/2),(D/2,D+.15)]:
    z=lambda y:E+ridge*(1-abs(y-D/2)/(D/2+.15))+.04
    ring=rect(-.19,L+.19,a,b)
    extrude("Pan de toiture",[(x,y,z(y)-.10) for x,y in ring],
            [(x,y,z(y)) for x,y in ring],"couverture","inferred")
box("Mitoyen, contexte non reconstruit",-4.6,0,.12,D-.17,-.26,E-.61,"contexte")
bar("Descente côté rue",(L+.04,D+.045,.07),(L+.04,D+.045,E),.078,"couverture")
# No flue assigned to this house: P2/P5 do not settle ownership.

collection("03 | Dalle, voiles, vide déduit")
west,east,lip,slab = -.85,1.97,-2.62,.24
bottom=deck_z-slab
dalle=box("Dalle minérale",west,east,lip,0,bottom,deck_z,"béton","inferred")
if style in {"l-return","l-final"}:
    # Rebuild the bay with two offset wall starts. Topologically it is a
    # supported slab over a one-ended pocket, not a cut placed in its face.
    # The portal's oblique lip is a photo hypothesis, not a recovered plan.
    a=box("Voile gauche sous la rampe",west,west+.27,-2.16,0,-.055,bottom,"béton","inferred")
    b=prism("Voile droit et retour plein",[(.72 if style=="l-return" else .89,lip),(east,lip),(east,0),(1.37,0)],
            -.055,bottom,"béton","inferred")
    axis, mouth, path_y=0,lip,-1.62
elif style=="l-front":
    a=box("Voile gauche",west,west+.26,lip,0,-.055,bottom,"béton","inferred")
    b=box("Voile droit",east-.26,east,lip,0,-.055,bottom,"béton","inferred")
    axis, mouth, path_y = 0, lip, -.9
else:
    a=box("Voile sur cour",west,east,lip,lip+.28,-.055,bottom,"béton","inferred")
    b=box("Face maison (échantillon de contact)",west,0,0,.24,-.055,bottom,"béton")
    axis, mouth, path_y = 1, west, (lip+.28)/2
stop=box("Retour maçonné vers bois",east-.24,east,lip,0,-.055,bottom,"béton","inferred") if axis==1 else None
box("Parapet de dalle sur cour",west,east,lip,lip+.17,deck_z,deck_z+.90,"béton","inferred")
box("Retour court du parapet",west,west+.16,lip,-2.08,deck_z,deck_z+.90,"béton","inferred")

collection("04 | Circulation et parapets")


def flight(name, origin, end, width, lo, hi, n, sides):
    ax,ay=origin
    dx,dy=end[0]-ax,end[1]-ay
    ln=math.hypot(dx,dy)
    nx,ny=-dy/ln,dx/ln

    def p(t,u):
        return ax+t*dx+u*nx,ay+t*dy+u*ny

    for j in range(n):
        t,f=j/n,(j+1)/n
        prism(f"{name} · marche {j+1:02d}",[p(t,-width/2),p(f,-width/2),
              p(f,width/2),p(t,width/2)],-.055,lo+(hi-lo)*f,"marche","inferred")
    for side in sides:
        w=side*width/2
        ring=[p(0,w),p(1,w),p(1,w+side*.17),p(0,w+side*.17)]
        extrude(name+" · joue maçonnée", [(*xy,-.055) for xy in ring],
                [(*xy,z+.82) for xy,z in zip(ring,[lo,hi,hi,lo])],"béton","inferred")
    return {"start":origin,"end":end,"length":ln,"width":width,"top":hi,"bottom":lo,"steps":n}


if style=="l-return":
    low=flight("Volée basse",(-4.18,-4.88),(-3.72,-2.98),1.02,-.055,turn_z,7,(1,-1))
    tx=(-4.31,-3.18)
elif style=="l-final":
    low=flight("Volée basse",(-4.18,-4.95),(-4.18,-3.04),1.05,-.055,turn_z,7,(1,-1))
    tx=(-4.73,-3.59)
elif style=="u-side":
    low=flight("Volée basse",(-1.35,-3.69),(-3.65,-3.69),.99,-.055,turn_z,7,(1,-1))
    tx=(-4.73,-3.65)
else:
    low=flight("Volée basse",(-4.18,-5.30),(-4.18,-3.04),1.05,-.055,turn_z,7,(1,-1))
    tx=(-4.73,-3.60)
if style=="l-return":
    # Landing uses the outer and inner tread endpoints as shared edges.
    landing=prism("Palier tournant",[tuple(p) for p in [(-4.22,-2.86),(-3.22,-3.10),
          (-3.18,-2.32),(-3.18,-1.34),(-4.39,-1.34)]],-.055,turn_z,"béton","inferred")
else:
    landing=box("Palier tournant",*tx,-4.20 if style=="u-side" else -3.04,-1.34,-.055,turn_z,"béton","inferred")
if style=="l-final":
    # Connect the flight cheek to the slab parapet with a short, oriented return.
    box("Retour garde-corps haut",west-.19,west+.16,-2.62,-2.32,deck_z,deck_z+.82,"béton","inferred")
high=flight("Volée haute",(tx[1],-1.86),(west,-1.86),.92,turn_z,deck_z,9,
            (1,) if axis else (1,-1))
if axis and style!="u-side":
    # Separate the stair and pedestrian space: leave clearance below the eastern
    # edge of the upper approach, rather than trying to cut a hole in the slab.
    # Going up the flight stays above the corridor; its last treads have an apron
    # supported by the outer cheek and a lintel/beam, not a solid prism to ground.
    for obj in tuple(group.objects):
        if not obj.name.startswith("Volée haute · marche"):
            continue
        xs=[v.co.x for v in obj.data.vertices]
        if max(xs)>west-.63:
            z=max(v.co.z for v in obj.data.vertices)
            for v in obj.data.vertices:
                if v.co.z<0:
                    v.co.z=z-.19
            obj["geometry_provenance"]="assumed upper tread spanning clear approach"
    box("Poutre de bord d’accès",west-.72,west+.035,-2.324,-2.22,deck_z-.48,deck_z-.19,"béton")

collection("05 | Platelage, poutres, appuis")
A=(east,0); B=(east,lip); C=(L-.36,lip+.23); F=(L-.15,0)
poly=[A,B,C,F] if style!="l-return" else [A,B,(L-.94,lip),(L-.15,lip+.68),F]
deck=prism("Platelage continu",poly,deck_z-.15,deck_z,"structure bois","inferred")
rail_edges=list(zip(poly[1:-1],poly[2:]))
for a0,b0 in rail_edges:
    for z in (deck_z+.09,deck_z+.92):
        bar("Lisse",(*a0,z),(*b0,z),.088,"bois")
    n=math.ceil(math.dist(a0,b0)/.19)
    for j in range(n+1):
        if j==0 and a0!=B:
            continue
        q=j/n
        p=tuple((1-q)*a0[i]+q*b0[i] for i in range(2))
        bar("Barreau",(*p,deck_z+.09),(*p,deck_z+.92),.053,"bois")
# Span and post inferred from P3 as visibly offset, independent of exact plan.
px, py = 6.93, -2.25
beam=box("Poutre du front",east-.04,L-.39,py-.085,py+.085,deck_z-.40,deck_z-.15,
         "structure bois","inferred")
post=box("Poteau décalé",px-.105,px+.105,py-.105,py+.105,-.055,deck_z-.40,"structure bois","inferred")
for d in (-.81,.81):
    bar("Renfort oblique", (px,py,deck_z-1.15),(px+d,py,deck_z-.40),.105,"structure bois")

collection("06 | Sol et raccords provisoires")
ground=box("Cour", -5.7,L+4,-7.2,0,-.40,-.055,"cour")
floor=box("Sol sous ouvrage",west,east,lip,0,-.40,-.055,"cour")
box("Seuil du jardin",.95,1.83,-.06,.15,deck_z-.08,deck_z,"béton")
box("Seuil rue",L-.04,L+.15,4.46,6.11,-.055,.03,"béton")
box("Parvis",L,L+4,0,D,-.40,-.055,"trottoir")
for j,(y0,y1) in enumerate(((D,D+.56),(D+.56,D+4.4))):
    ring=rect(0,L+4,y0,y1)
    extrude("Bordure" if j==0 else "Rue en pente",[(x,y,-.4) for x,y in ring],
        [(x,y,-.055-.044*j+.071*max(0,L-x)) for x,y in ring],"trottoir" if j==0 else "rue")

bpy.context.view_layer.update()
geometry=[o for o in scene.objects if o.type=="MESH"]
bpy.ops.export_scene.gltf(filepath=str(out/"BOLDUNGO-grammaire.glb"),export_format="GLB",
                          export_extras=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out/"BOLDUNGO-grammaire.blend"))

# Rays from openings enter the *same* mesh used for the rendered result.
def probe(origin,direction,max_dist):
    o=Vector(origin); d=Vector(direction)
    result=[]
    for ob in geometry:
        inv=ob.matrix_world.inverted()
        hit,p,_,_=ob.ray_cast(inv@o,inv.to_3x3()@d)
        if hit:
            t=(ob.matrix_world@p-o).dot(d)
            if 1e-5<t<=max_dist:
                result.append((t,ob.name))
    return min(result) if result else None


rays=[]
for z in (.27,.86,1.42,1.90):
    for lateral in (.16,.5,.84):
        if axis==1:
            y=(lip+.28)+(0-(lip+.28))*lateral
            # Start just outside the side mouth. Near approach is tested separately.
            o=(mouth-.02,y,z); d=(1,0,0)
        else:
            x=(west+.29)+(1.27 if style in {"l-return","l-final"} else east-west-.55)*lateral
            o=(x,mouth-.02,z);d=(0,1,0)
        rays.append(dict(origin=o,direction=d,first_2_units=probe(o,d,2.0),stop_4_units=probe(o,d,4.0)))
approach=([probe((west-1.03,y,z),(1,0,0),1.) for y in (-2.15,-1.46,-.72) for z in (.27,1.42,1.90)]
          if axis else [probe((x,lip-1.03,z),(0,1,0),1.) for x in (-.41,.03,.44) for z in (.27,1.42,1.90)])
seams={
    "turn_gap": abs(low["top"]-high["bottom"]),
    "stair_deck_gap": abs(high["top"]-deck_z),
    "foundation_ray": probe((px,py,.08),(0,0,-1),.6),
    "post_to_beam": probe((px,py,deck_z-.4+.035),(0,0,1),.6),
}
def part(name,role,lo,hi):
    return dict(id=name,role=role,lo=tuple(lo),hi=tuple(hi),evidence="inferred")


def bounds(ob,role):
    vertices=[ob.matrix_world@Vector(v) for v in ob.bound_box]
    return part(ob.name,role,[min(v[i] for v in vertices) for i in range(3)],
                             [max(v[i] for v in vertices) for i in range(3)])


def patch(name, role, location, z, s=.08):
    x,y=location
    return part(name,role,(x-s,y-s,z),(x+s,y+s,z+.025))


def end_for(name, flight_data, end):
    return patch(name,"stair_upper_endpoint" if end else "stair_lower_endpoint",
        flight_data["end"] if end else flight_data["start"],flight_data["top" if end else "bottom"])


# Use an actual solid subbox for the oblique wall rather than its outer bounds.
bay_right=(part("Inscribed right wall","wall",(1.40,lip,-.055),(east,0,bottom))
           if style in {"l-return","l-final"} else bounds(b,"wall"))
landing_witness = (part("Local landing slab","landing",(-4.18,-2.75,-.055),(-3.23,-1.37,turn_z))
       if style=="l-return" else bounds(landing,"landing"))
parts={
    "covered_bay":dict(left=bounds(a,"wall"),right=bay_right,cover=bounds(dalle,"slab"),
                       base=bounds(floor,"ground")),
    "deck_timber":dict(post=bounds(post,"post"),beam=bounds(beam,"beam"),
        deck=part("Local solid deck at post","deck",(px-.15,py-.085,deck_z-.15),(px+.15,py+.085,deck_z)),
        ground=bounds(ground,"ground")),
    "stair_turning":dict(lower=end_for("Low departure",low,False),lower_level=bounds(ground,"ground"),
        upper=end_for("Upper arrival",high,True),upper_level=bounds(dalle,"landing"),
        first_flight=part("Low stair envelope","stair_flight",(-4.73,-5.7,-.055),(-.78,-2.9,turn_z)),
        last_flight=part("High stair envelope","stair_flight",(tx[1],-2.32,-.055),(west,-1.4,deck_z)),
        landing=landing_witness,first_arrival=end_for("Low arrival",low,True),
        last_departure=end_for("Upper departure",high,False))}
(out/"witnesses.json").write_text(json.dumps({
    "candidate":style,"opening_entry":"x_increasing" if axis else "y_increasing",
    "low_flight":low,"high_flight":high,"seams":seams,"rays":rays,"approach":approach,
    "part_witnesses":parts,"bay_axis":0 if axis else 1,
    "part_count":len(geometry),"slab_thickness_assumed":slab,
    "house_prior":"none; common orientation and approximate framing only",
},indent=2))

scene.render.engine="BLENDER_WORKBENCH"
shade=scene.display.shading
shade.light="STUDIO";shade.color_type="MATERIAL";shade.show_shadows=False
shade.show_shadows=False;shade.show_cavity=True;shade.cavity_type="BOTH";shade.background_type="WORLD"
scene.world.color=(.20,.24,.31)
cam_data=bpy.data.cameras.new("Vue"); cam=bpy.data.objects.new("Vue",cam_data)
scene.collection.objects.link(cam);scene.camera=cam;cam_data.sensor_fit="HORIZONTAL"
views=json.loads(Path(cameras).read_text())
views={n:views[n] for n in ("p1","p2","p3","p4","p5","entier","plan")}
views["plan"]={"look":[[3.0,.4,29],[3.0,.4,0],19.5],"image_size":[1120,830],"ortho":True}
views["coupe"]={"look":[[.5,-18,3.3],[.5,0,3.3],12.3],"image_size":[1120,700],"ortho":True}
views["travers"]={"look":[[-18,-1.35,2.1],[-.7,-1.35,2.1],7.7],"image_size":[1120,700],"ortho":True}
views["accès"]={"look":[[-5.7,-6.8,1.57],[.9,-1.0,2.00],34],"image_size":[1050,770]}
# Looking into x-positive side; longitudinal cross-section through the passage.
for name,p in views.items():
    cuts=[]
    if name in {"coupe","travers"}:
        for ob in geometry:
            dup=ob.copy();dup.data=ob.data.copy();scene.collection.objects.link(dup);ob.hide_render=True
            bm=bmesh.new();bm.from_mesh(dup.data)
            cutter=bmesh.ops.bisect_plane(bm, geom=[*bm.verts,*bm.edges,*bm.faces],dist=.0001,
                plane_co=(0,path_y,0) if name=="coupe" else (.06,0,0),
                plane_no=(0,-1,0) if name=="coupe" else (-1,0,0),clear_outer=True)
            edges=[e for e in cutter["geom_cut"] if isinstance(e,bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
            if edges:
                dup.data.materials.append(mats["trait de coupe"])
                for face in bmesh.ops.holes_fill(bm,edges=edges,sides=0)["faces"]:
                    face.material_index=len(dup.data.materials)-1
            bm.to_mesh(dup.data);bm.free();cuts.append((ob,dup))
    cam_data.clip_end=19.15 if name=="travers" else 1000.0
    w,h=p["image_size"]
    if "look" in p:
        pos, target, lens=p["look"]
        cam.location=pos;cam.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat("-Z","Y").to_euler()
        cam_data.type="ORTHO" if p.get("ortho") else "PERSP"
        cam_data.ortho_scale=lens;cam_data.lens=lens;cam_data.shift_x=cam_data.shift_y=0
    else:
        mx,my=p["principal"]
        cam.matrix_world=(Matrix(p["rotation_rows"]).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        cam.location=p["center"];cam_data.type="PERSP";cam_data.lens=p["focal_px"]*cam_data.sensor_width/w
        cam_data.shift_x=(w/2-mx)/w;cam_data.shift_y=(my-h/2)/w
    scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/(name+".png"))
    bpy.ops.render.render(write_still=True)
    for ob,dup in cuts:
        ob.hide_render=False;bpy.data.objects.remove(dup,do_unlink=True)
