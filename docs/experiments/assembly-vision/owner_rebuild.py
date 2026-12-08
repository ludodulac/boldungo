"""Experimental Blender adapter: rebuild exterior works around fixed host anchors.

Input is an existing editable .blend, camera manifest, and a geometry hypothesis
without proprietary measurements. Geometry, not textures, constitutes the voids.
The prescribed branch is a guided hypothesis, not a photograph detector.
"""
import argparse
import json
import math
from itertools import product
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def build(base, ref, spec, cams, out):
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(base))
    scene = bpy.context.scene
    mats = bpy.data.materials
    stage = [c for c in scene.collection.children
             if c.name.startswith(("Escalier |", "Palier béton |", "Terrasse |"))]
    if len(stage) != 3:
        raise ValueError("the editable source must identify the three work collections")
    groups = {c.name.split(" |")[0]:c for c in stage}
    removed_names = []
    for c in stage:
        for obj in tuple(c.objects):
            removed_names.append(obj.name)
            bpy.data.objects.remove(obj, do_unlink=True)
    fixed = {o.name: [tuple(o.matrix_world @ v.co) for v in o.data.vertices]
             for o in scene.objects if o.type == "MESH"}
    parts = {}

    def mesh(n, poly_a, poly_b, category, material, role, sources):
        if len(poly_a) != len(poly_b) or len(poly_a) < 3:
            raise ValueError(f"{n}: invalid profile")
        m = len(poly_a)
        geom = bpy.data.meshes.new(n)
        geom.from_pydata(poly_a + poly_b, [], [tuple(reversed(range(m))),tuple(range(m,2*m))]+
            [(i, (i+1)%m, (i+1)%m + m, i+m) for i in range(m)])
        geom.update()
        bm = bmesh.new()
        bm.from_mesh(geom)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(geom)
        bm.free()
        o = bpy.data.objects.new(n, geom)
        groups[category].objects.link(o)
        geom.materials.append(mats[material])
        o["chapter"] = category
        o["functional_role"] = role
        o["provenance"] = "déduit (type) / supposé (dimensions)"
        o["views"] = sources
        parts[n] = o
        return o

    def pr(n, poly, lo, hi, *attrs):
        if hi <= lo:
            raise ValueError(f"{n}: invalid vertical span")
        return mesh(n, [(x,y,lo) for x,y in poly], [(x,y,hi) for x,y in poly], *attrs)

    def xy(x0,x1,y0,y1):
        if x1 <= x0 or y1 <= y0:
            raise ValueError("invalid box")
        return [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]

    def box(n, x0, x1, y0, y1, lo, hi, *attrs):
        return pr(n,xy(x0,x1,y0,y1),lo,hi,*attrs)

    def bar(n,a,b,width,*attrs):
        qa,qb=Vector(a),Vector(b)
        tr=(qb-qa).to_track_quat("Z","Y")
        return mesh(n,*[[tuple(q+tr@Vector((x,y,0))) for x,y in
                         xy(-width/2,width/2,-width/2,width/2)] for q in (qa,qb)],*attrs)

    c = ref["functional"]["coordinates"]
    gx = c["left_edge"]
    gz = c["ground_z"]
    deck_z = ref["functional"]["openings"]["left"]["position"][1]
    wall_x, _, _ = ref["wall_shell"]
    tie_x, deck_y = ref["functional"]["deck_outline"][1]
    end_x = ref["functional"]["deck_outline"][-1][0]
    pier_y = c["landing_out_y"] + spec["plate_shift"]
    turn_y = c["upper_near"] + spec["turn_shift"]
    foot_y = c["lower_start"] - spec["foot_extension"]
    inner_x = c["lower_inner_x"] + spec["inner_shift"]
    width = spec["lane_width"]
    outer_x = inner_x-width
    landing_top = gz + spec["low_rise_fraction"]*(deck_z-gz)
    counts = spec["steps"]
    if len(counts) != 2 or any(type(n) is not int or not 1 <= n <= 30 for n in counts):
        raise ValueError("two positive finite stair counts required")
    if not 0 < spec["low_rise_fraction"] < 1:
        raise ValueError("turn height must be between grade and deck")
    t = spec["masonry_side"]
    guard = spec["rail_height"]
    timber_guard = spec.get("timber_rail_height",guard)
    landing_guard = spec.get("landing_guard_height",guard)
    if min(timber_guard,landing_guard) <= .14:
        raise ValueError("the timber guard must have a positive usable height")
    if not deck_y < pier_y or not foot_y < turn_y < -.04-width or not outer_x < inner_x < gx < tie_x < end_x <= wall_x:
        raise ValueError("inconsistent approach, width, or joint anchors")

    def stair_face(n,start,stop,lo,hi,nsteps,across,move_x=False):
        delta=(stop-start)/nsteps
        rise=(hi-lo)/nsteps
        # A continuous toothed masonry solid, not disconnected tread tiles.
        a=[(start,gz)]
        for i in range(nsteps):
            z=lo+(i+1)*rise
            a.extend(((start+i*delta,z),(start+(i+1)*delta,z)))
        a.append((stop,gz))
        cross=(lambda s,h,p:(s,p,h)) if move_x else (lambda s,h,p:(p,s,h))
        mesh(n,*[[cross(s,h,p) for s,h in a] for p in (across,across+width)],
             "Escalier","béton","flight","P3 P4 P5")
        return [(start+(i+.5)*delta,lo+(i+1)*rise) for i in range(nsteps)]

    steps1=stair_face("Volée basse · limon maçonné et marches",foot_y,turn_y,gz,landing_top,counts[0],outer_x)
    steps2=stair_face("Volée haute · limon maçonné et marches",inner_x,gx,landing_top,deck_z,counts[1],turn_y,True)
    box("Repos à angle droit",outer_x,inner_x,turn_y,turn_y+width,gz,landing_top,"Escalier","béton","landing","P3 P5")

    thickness_seam=.003
    def cheek(n, start, stop, lo, hi, cross, t, move_x=False):
        a,b=((lambda u,z,p:(u,p,z)) if move_x else (lambda u,z,p:(p,u,z))),             [(start,gz),(stop,gz),(stop,hi+guard),(start,lo+guard)]
        return mesh(n,*[[a(u,z,p) for u,z in b] for p in (cross,cross+t)],
                    "Escalier","béton","grounded_parapet","P3 P5")
    cheek("Joue basse extérieure jusqu’au sol",foot_y,turn_y,gz,landing_top,outer_x-t,t+thickness_seam)
    cheek("Joue basse intérieure jusqu’au sol",foot_y,turn_y,gz,landing_top,inner_x-thickness_seam,t+thickness_seam)
    cheek("Joue haute jusqu’au sol",inner_x,gx,landing_top,deck_z,turn_y-t,t+thickness_seam,True)
    box("Parapet du repos, côté extérieur",outer_x-t,outer_x,turn_y,turn_y+width,gz,landing_top+guard,"Escalier","béton","grounded_parapet","P5")
    box("Parapet du repos, retour mur",outer_x-t,inner_x,turn_y+width,turn_y+width+t,gz,landing_top+guard,"Escalier","béton","grounded_parapet","P5")

    slab_z=deck_z-spec["slab_thickness"]
    lintel_z=slab_z-spec["lintel_drop"]
    jamb_inner=pier_y+spec["jamb_width"]
    box("Dalle du palier béton",gx,tie_x,pier_y,.04,slab_z,deck_z,"Palier béton","béton","slab","P4 P5")
    box("Voile et piédroit côté jardin",gx,tie_x,pier_y,jamb_inner,gz,slab_z,"Palier béton","béton","bearing_jamb","P4 P5")
    if not pier_y < jamb_inner < turn_y-t or not gz < lintel_z <= slab_z:
        raise ValueError("the covered approach must have a positive width and height")
    if lintel_z < slab_z:
        box("Linteau rapporté côté bouche",gx,gx+spec["lintel_depth"],jamb_inner,-.19,lintel_z,slab_z,
             "Palier béton","béton","lintel","P4 P5")
    box("Parapet droit du palier",gx,tie_x,pier_y,pier_y+t,deck_z,deck_z+landing_guard,"Palier béton","béton","parapet","P4 P5")
    if turn_y-t>pier_y+t:
        box("Parapet en retour du palier",gx,gx+t,pier_y+t,turn_y-t,deck_z,deck_z+landing_guard,"Palier béton","béton","parapet","P4 P5")
    if spec.get("sealed_control"):
        box("CONTRE-EXEMPLE : vide condamné",gx+.015,gx+.14,jamb_inner,-.19,gz,slab_z,
            "Palier béton","béton","counterexample","aucune observation")

    corner = end_x-spec["east_bias"]
    rail_width = spec["rail_width"]
    profile = [(tie_x,0),(tie_x,deck_y),(corner,deck_y),(end_x,0)]
    deck_lo = deck_z-spec["board_thickness"]
    align = deck_y+spec["brace_inset"]
    post_x = corner-spec["post_setback"]
    beam_low = deck_lo-spec["beam_drop"]
    right_at_y=lambda y: corner+(end_x-corner)*(y-deck_y)/-deck_y
    # Structural underframing as actual separate members. No mass in the span.
    if not (tie_x+.25<post_x<corner-.08 and 0<spec["east_bias"] and deck_y+.08<align<-.2):
        raise ValueError("post, deck width, or east edge are invalid")
    split = math.ceil((corner-tie_x)/.16)
    for i in range(split):
        x1=tie_x+i*(corner-tie_x)/split
        x2=tie_x+(i+1)*(corner-tie_x)/split
        pr(f"Lame continue {i+1:02d}",xy(x1,x2,deck_y,0),deck_lo,deck_z,"Terrasse","bois","deck_board","P3")
    pr("Lame de rive est recoupée sur une arête",[(corner,deck_y),(end_x,0),(corner,0)],
       deck_lo,deck_z,"Terrasse","bois","deck_board","P3")
    if spec.get("timber_fascia"):
        fascia=float(spec["timber_fascia"])
        if not 0 < fascia < deck_z-beam_low:
            raise ValueError("fascia should not extend below the supported beam")
        for i,(a,b) in enumerate(zip(profile[1:],profile[2:])):
            ox,oy=tuple(Vector((b[1]-a[1],a[0]-b[0])).normalized()*.055)
            pr(f"Planche de rive extérieure {i+1}",[a,b,(b[0]+ox,b[1]+oy),(a[0]+ox,a[1]+oy)],
               deck_z-fascia,deck_z,"Terrasse","structure","rim_board","P3")
    for j in range(7):
        y=deck_y+.12+j*(-.24-deck_y)/6
        box(f"Solive {j+1:02d}",tie_x,right_at_y(y-.042)-.015,y-.042,y+.042,beam_low+.04,deck_lo,
             "Terrasse","structure","joist","supposé ; dessous occulté")
    box("Poutre de rive et tête d’appui",tie_x,corner-.01,align-.07,align+.07,beam_low,deck_lo,
        "Terrasse","structure","beam","P3")
    box("Poteau de rive ancré au jardin",post_x-.078,post_x+.078,align-.078,align+.078,gz,beam_low,
        "Terrasse","structure","post","P3 P4")
    brace_origin=(post_x,align,beam_low-spec["brace_drop"])
    for caption,target in (("gauche",post_x-spec["brace_span"]),("droit",min(corner-.065,post_x+spec["brace_span"]))):
        bar(f"Jambe du Y · {caption}",brace_origin,(target,align,beam_low),.090,
            "Terrasse","structure","brace","P3")

    rail_start=(tie_x,pier_y+t*.5)
    border=[rail_start,*profile[1:]]
    rail_heights=(.072,timber_guard)
    if spec.get("timber_midrail"):
        rail_heights=(.072,.53*timber_guard,timber_guard)
    for i,(a,b) in enumerate(zip(border,border[1:])):
        for j,h in enumerate(rail_heights):
            bar(f"Lisse {i+1}.{j+1}",(*a,deck_z+h),(*b,deck_z+h),rail_width,
                "Terrasse","bois","guardrail","P3")
        n=max(1,math.ceil(math.dist(a,b)/.16))
        for j in range(n):
            u=(j+.50)/n
            p=tuple((1-u)*a0+u*b0 for a0,b0 in zip(a,b))
            bar(f"Barreau {i+1}.{j+1}",(*p,deck_z+.05),(*p,deck_z+timber_guard+.025),.045,
                "Terrasse","bois","baluster","P3")
    for i,(x,y) in enumerate(border):
        bar(f"Montant de bord {i+1}",(x,y,deck_z),(x,y,deck_z+timber_guard+.036),.091,
            "Terrasse","structure","guardpost","P3")
    bpy.context.view_layer.update()
    unchanged=all([tuple(scene.objects[name].matrix_world@v.co) for v in scene.objects[name].data.vertices] == vertices
                  for name,vertices in fixed.items())
    # One BVH across visible solids. Probe upward from below, and horizontally
    # through the mouth at common datum coordinates. Rays are not accessibility certification.
    objs=[o for o in scene.objects if o.type=="MESH"]
    bvhs=[]
    for o in objs:
        vs=[o.matrix_world@v.co for v in o.data.vertices]
        bvhs.append((o.name,BVHTree.FromPolygons(vs,[tuple(p.vertices) for p in o.data.polygons])))
    def hit(src,d,distance,filter_name=None):
        hits=[]
        for name,bvh in bvhs:
            if filter_name is not None and name != filter_name:
                continue
            _,_,_,t0=bvh.ray_cast(src,d,distance)
            if t0 is not None and t0>1e-6:
                hits.append((t0,name))
        return min(hits)[1] if hits else None
    def audit(points,d,distance):
        rays = [[list(src),hit(src,d,distance)] for src in points]
        return {"clear":sum(r[1] is None for r in rays),"total":len(rays),"rays":rays}
    priors=ref["functional"]["walkable_lane_rays"]
    probe = [(gx-.96,y,h) for y,h,_ in priors]
    wall_points=[[gx,jamb_inner,lintel_z],[gx,-.19,lintel_z],[gx,jamb_inner,gz]]
    checks={
        "existing_host_parts_unchanged":unchanged,"host_parts":len(fixed),"old_parts_removed":len(removed_names),
        "new_parts":len(parts),"scope":"dégagement par rayons discrets, non structurel, profondeur réelle inconnue",
        "old_lane_fixed":audit(probe,(1,0,0),1.88),
        "new_lane":audit([(gx-.06,jamb_inner+d*(turn_y-t-jamb_inner),z)
                          for d in (.23,.50,.77) for z in (.24,.73,1.3,1.69)],(1,0,0),1.42),
        "old_under_deck_fixed":audit([(x,ref["functional"]["deck_outline"][1][1]-.15,z)
                     for x,z,_ in ref["functional"]["under_timber_rays"]],(0,1,0),-deck_y-.01),
        "near_corner_fraction":math.hypot(post_x-corner,align-deck_y)/(corner-tie_x),
        "support_ground":hit((post_x,align,gz+.01),(0,0,-1),.25),
        "support_beam":hit((post_x,align,beam_low-.01),(0,0,1),.25,"Poutre de rive et tête d’appui"),
        "door_levels":{k:x["position"][1]-deck_z for k,x in ref["functional"]["openings"].items()},
        "riser": [(landing_top-gz)/counts[0],(deck_z-landing_top)/counts[1]],
        "tread": [(turn_y-foot_y)/counts[0],(gx-inner_x)/counts[1]],
        "dimensions_relative":dict(rail=timber_guard,concrete_guard=guard,landing_guard=landing_guard,stairs=counts,landing_depth=-pier_y,portal_lintel=lintel_z-gz),
        "projective_anchors":{
            "rail_concrete_top":[tie_x,deck_y,deck_z+timber_guard],"rail_bend_top":[corner,deck_y,deck_z+timber_guard],
            "rail_back_top":[end_x,0,deck_z+timber_guard],
            "rail_concrete_base":[tie_x,deck_y,deck_z],"rail_bend_base":[corner,deck_y,deck_z],
            "rail_back_base":[end_x,0,deck_z],
            "brace_joint":brace_origin,"brace_left":[post_x-spec["brace_span"],align,beam_low],
            "brace_right":[min(corner-.065,post_x+spec["brace_span"]),align,beam_low],
            "post_gnd":[post_x,align,gz],
            **dict(zip(("portal_out_upper_outer","portal_out_upper_inner","portal_out_bottom_outer"),wall_points)),
            "pier_out_top":[gx,pier_y,deck_z+landing_guard],"pier_out_bottom":[gx,pier_y,gz],
            "lower_foot":[inner_x,foot_y,gz],"lower_top":[inner_x,turn_y,landing_top+guard],
        },
    }
    # The direction changes and joins are known exactly in this hypothesis.
    heights_a=[hit(((outer_x+inner_x)/2,s,h+.04),(0,0,-1),.08) for s,h in steps1]
    heights_b=[hit((s,turn_y+width/2,h+.04),(0,0,-1),.08) for s,h in steps2]
    checks["walkable_centres"]=[sum(bool(x) and "Volée basse" in x for x in heights_a),
                                 sum(bool(x) and "Volée haute" in x for x in heights_b)]
    def aperture_projection(c, n=25):
        def project(p):
            x,y,z=orient@(Vector(p)-centre)
            return (focal*x/z+cx,focal*y/z+cy) if z>0 else None
        def opening(y,z):
            return Vector((gx+.08,y,z))
        def cell_area(poly):
            return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1])))/2
        orient=Matrix(c["rotation_rows"])
        focal=float(c["focal_px"])
        cx,cy=c["principal"]
        centre=Vector(c["center"])
        az=[]
        nominal=visible=0.
        blocked={}
        for i,j in product(range(n),repeat=2):
            lo=jamb_inner+.025
            hi=-.19-.025
            zb,zt=gz+.025,lintel_z-.025
            lerp=lambda a,b,k:a+(b-a)*k/n
            cell=[opening(lerp(lo,hi,i+u),lerp(zb,zt,j+v)) for u,v in ((0,0),(1,0),(1,1),(0,1))]
            pp=[project(p) for p in cell]
            if None in pp:
                continue
            area=cell_area(pp)
            nominal+=area
            mid=(cell[0]+cell[2])/2
            direction=(mid-centre)
            name=hit(centre,direction.normalized(),direction.length-1e-4)
            if name is None:
                visible+=area
            else:
                blocked[name]=blocked.get(name,0)+area
            az.append([pp,name is None])
        return {"projected_aperture_px2":nominal,"visible_px2":visible,
                "visible_fraction":visible/nominal if nominal else 0.,
                "blocker_area_px2":dict(sorted(blocked.items(),key=lambda x:-x[1])),
                "cells":az}
    checks["aperture_projection"]={}
    for view in ("p4","p5"):
        if view not in cams:
            continue
        c=cams[view]
        nominal=aperture_projection(c)
        alternatives=[]
        for shift in (-.35,.35):
            other=dict(c,center=[c["center"][0]+shift,c["center"][1]+shift,c["center"][2]])
            a=aperture_projection(other,n=12)
            alternatives.append(a["visible_fraction"])
        checks["aperture_projection"][view]=dict(nominal, camera_perturbation_visible_fractions=alternatives)
    (out/"checks.json").write_text(json.dumps(checks,indent=2,ensure_ascii=False))
    scene["evaluation"]="Hypothèse guidée, sans cotes du propriétaire ; ni métrique ni validée"
    scene["revision"]=str(spec.get("name","rebuild"))
    cam=scene.camera
    views={**cams,
      "ouvrage":{"look":[[-6.0,-6.8,2.1],[1.5,-1.23,1.55],9.2],"image_size":[1120,780]},
      "plan":{"look":[[2.0,-.8,24],[2.0,-.8,0],11.5],"image_size":[1120,760]},
      "coupe":{"look":[[1.2,-14,2.4],[1.2,0,2.4],10.6],"image_size":[1120,720]},
      "entier":{"look":[[14,-16,10],[3,1,2.1],19.5],"image_size":[1250,890]},
    }
    roots=set(spec.get("renders",("p3","p4","p5","plan","coupe","ouvrage","entier")))
    for name,p in views.items():
        if name not in roots:
            continue
        w,h=p["image_size"]
        cuts=[]
        if name=="coupe":
            for ob in objs:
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
        if "look" in p:
            pos,target,lens=p["look"]
            cam.location=pos;cam.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat("-Z","Y").to_euler()
            cam.data.type="ORTHO";cam.data.ortho_scale=lens;cam.data.shift_x=cam.data.shift_y=0
        else:
            mx,my=p["principal"]
            cam.matrix_world=(Matrix(p["rotation_rows"]).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
            cam.location=p["center"];cam.data.type="PERSP";cam.data.lens=p["focal_px"]*cam.data.sensor_width/w
            cam.data.shift_x=(w/2-mx)/w;cam.data.shift_y=(my-h/2)/w
        cam.data.clip_end=1000
        scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100
        scene.render.image_settings.file_format="PNG";scene.render.filepath=str(out/(name+".png"))
        bpy.ops.render.render(write_still=True)
        for ob,dup in cuts:
            ob.hide_render=False;bpy.data.objects.remove(dup,do_unlink=True)
    cam.location=(14,-16,10)
    cam.rotation_euler=(Vector((3,1,2.1))-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type="ORTHO";cam.data.ortho_scale=19.5;cam.data.shift_x=cam.data.shift_y=0
    scene.render.resolution_x=1250;scene.render.resolution_y=890
    scene.render.filepath="//BOLDUNGO-rendu.png"
    bpy.ops.export_scene.gltf(filepath=str(out/"BOLDUNGO.glb"),export_format="GLB",export_extras=True)
    bpy.ops.wm.obj_export(filepath=str(out/"BOLDUNGO.obj"),export_materials=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"BOLDUNGO.blend"))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("base","reference","hypothesis","cameras","output"):
        p.add_argument(arg,type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    build(a.base,*[json.loads(p.read_text()) for p in (a.reference,a.hypothesis,a.cameras)],a.output)
