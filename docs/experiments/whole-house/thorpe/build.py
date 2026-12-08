"""Experimental, manually interpreted top-down Thorpe reconstruction. Run in Blender 4.x."""
import argparse, copy, json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector

def main(folder, hybrid_only=False):
    case=json.loads(Path("thorpe.json").read_text())
    folder.mkdir(exist_ok=True,parents=True)
    colors={"wall":(.84,.84,.83), "roof":(.43,.47,.51),"post":(.79,.80,.79),"slab":(.6,.25,.14),
        "opening":(.26,.31,.33),"ground":(.52,.61,.52),"closed":(.67,.54,.42)}
    specs=case["specs"]
    if hybrid_only:
        check=json.loads(Path("axis-check.json").read_text())
        hybrid=copy.deepcopy(specs[0]);hybrid["id"]="hybrid-semantic-facade-check"
        for mark in hybrid["openings"]:
            if mark["id"] not in check["components"]: continue
            idx=check["components"].index(mark["id"])
            if not check["robustly_supported"][idx]: continue
            mark["u"]=check["applied"][idx]*hybrid["depth"]
            if mark["id"]==check["components"][-1]:
                mark["width"]=check["far_window_width"]["trial"]*hybrid["depth"]
            mark["status"]="inferred_geometry_conditioned_on_semantic_anchor"
        specs=[hybrid]
    for spec in specs:
        bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
        mats={}
        for name,c in colors.items():
            m=bpy.data.materials.new(name);m.diffuse_color=(*c,1);mats[name]=m
        def mesh(id,role,vertices,faces,status):
            data=bpy.data.meshes.new(id);data.from_pydata(vertices,[],faces);data.update()
            ob=bpy.data.objects.new(id,data);bpy.context.collection.objects.link(ob)
            ob.data.materials.append(mats[role]);ob["provenance"]=status
            return ob
        def cube(id,role,bounds,status):
            a,b,c,d,e,f=bounds
            return mesh(id,role,[(x,y,z) for z in (e,f) for x,y in [(a,c),(b,c),(b,d),(a,d)]],
                        [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],status)
        def wall_segment(id,A,B,H,holes,status):
            ax,ay=A; bx,by=B; L=math.hypot(ax-bx,ay-by)
            ux,uy=(bx-ax)/L,(by-ay)/L
            def span(name,role,s,t,z0,z1,t0,t1,tag):
                if t-s<1e-4 or z1-z0<1e-4:return
                vs=[(ax+ux*u-uy*v,ay+uy*u+ux*v,z) for z in [z0,z1] for u,v in [(s,t0),(t,t0),(t,t1),(s,t1)]]
                mesh(name,role,vs,[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],tag)
            usable=[]
            for mark in sorted(holes,key=lambda row:row["u"]):
                half=mark["width"]/2; center=mark["u"]
                s,t=center-half,center+half; z0,z1=mark["z"],mark["z"]+mark["height"]
                if 0<s<t<L and 0<=z0<z1<H and (not usable or s>usable[-1][1]):
                    usable.append((s,t,z0,z1,mark))
            if not usable:
                span(id,"wall",0,L,0,H,0,.15,status);return
            pos=0
            for i,(l,r,lo,hi,mark) in enumerate(usable):
                span(f"{id}_pier_{i}","wall",pos,l,0,H,0,.15,status)
                span(mark["id"]+"_sill","wall",l,r,0,lo,0,.15,status)
                span(mark["id"]+"_lintel","wall",l,r,hi,H,0,.15,status)
                span(mark["id"],"opening",l,r,lo,hi,.09,.13,mark["status"])
                pos=r
            span(id+"_last_pier","wall",pos,L,0,H,0,.15,status)
        w,d,h=spec["width"],spec["depth"],spec["height"]
        x,y=w/2,d/2
        p=spec.get("porch")
        if p:
            a,b,c,e=p["bounds"]
            corners=[(-x,-y),(a,-y),(a,e),(x,e),(x,y),(-x,y)]
            sides=["south","porch_return","porch_back","east","north","west"]
        else:
            corners=[(-x,-y),(x,-y),(x,y),(-x,y)]
            sides=["south","east","north","west"]
        for (A,B),side in zip(zip(corners,corners[1:]+corners[:1]),sides,strict=True):
            holes=[dict(mark) for mark in spec["openings"] if mark["side"]==side]
            if p and side=="east":
                for m in holes:m["u"]-=p["depth"]
            if p and side=="porch_back":
                holes=[dict(p["door"],id="recessed_entry",u=p["door"]["u"]-(a+x))]
            wall_segment(side,A,B,h,holes,spec["sides"].get(side,"inferred"))
        eave=.24
        rise=spec["roof"]["rise"]
        for sign in (-1,1):
            # Thin separate roof panels, not a fused solid.
            v=[(a,b,z) for th in [0,.12] for a,b,z in [
                   (0,-y-eave,h+rise+th),(sign*(x+eave),-y-eave,h+th),
                   (sign*(x+eave),y+eave,h+th),(0,y+eave,h+rise+th)]]
            if sign<0:
                v=[*v[:4][::-1],*v[4:][::-1]]
            mesh(f"roof_{sign}","roof",v,[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],"inferred")
        for front in (-1,1):
            v=[(a,front*y-b*front,z) for b in (0,-.055) for a,z in [(-x,h),(x,h),(0,h+rise)]]
            faces=[(0,1,2),(5,4,3),(0,3,4,1),(1,4,5,2),(2,5,3,0)]
            mesh(f"gable_{front}","wall",v,faces if front<0 else [a[::-1] for a in faces],"inferred")
        for item in spec["extras"]:
            cube(item["id"],"closed" if item["id"]=="attached-wing" else item["role"],item["bounds"],item["status"])
        bpy.context.scene["status"]="Visual hypotheses, non-metric; no interior or IFC compliance"
        bpy.context.scene["hypothesis"]=spec["id"]
        sub=folder/spec["id"];sub.mkdir(exist_ok=True)
        for ob in bpy.context.scene.objects:ob.select_set(ob.type=="MESH")
        bpy.ops.wm.obj_export(filepath=str((sub/"editable.obj").resolve()),export_selected_objects=True,
                              forward_axis="NEGATIVE_Y",up_axis="Z")
        bpy.ops.wm.save_as_mainfile(filepath=str((sub/"editable.blend").resolve()))
        bpy.ops.export_scene.gltf(filepath=str((sub/"editable.glb").resolve()),use_selection=True)
        objects=[o for o in bpy.context.scene.objects if o.type=="MESH"]
        # Horizontal ray independent of rendering, confirms open/blocked in exported scene, not depth on photo.
        scene=bpy.context.scene
        dg=bpy.context.evaluated_depsgraph_get()
        observations={}
        for label,origin,end in [
             ("entry-porch",Vector((2.1,-6.8,1.05)),Vector((2.1,-3.15,1.05))),
             ("carport-lane",Vector((5.5,8.35,1.1)),Vector((-1.5,8.35,1.1)))]:
            v=end-origin
            hit,*rest=scene.ray_cast(dg,origin,v.normalized(),distance=v.length)
            observations[label]=dict(clear=not hit,length=round(v.length,3),hit=rest[3].name if hit else None)
        (sub/"model_checks.json").write_text(json.dumps(observations,indent=2))
        cube("Ground-reference","ground",[-21,21,-21,21,-.13,-.02],"display-only")
        bpy.ops.object.camera_add()
        cam=bpy.context.object;scene.camera=cam
        scene.render.engine="BLENDER_WORKBENCH"
        scene.display.shading.light="STUDIO"; scene.display.shading.color_type="MATERIAL"
        scene.display.shading.show_shadows=False
        scene.display.shading.show_cavity=True
        scene.display.shading.cavity_type="BOTH"
        scene.render.resolution_x=1100;scene.render.resolution_y=755;scene.render.resolution_percentage=100
        for label,loc,target,scale in [
            ("front", (7,-18,2.85),(0,-4,1.55),16.6),
            ("street", (20,2.0,3.0),(0,2.3,1.65),22.0),
            ("carport", (18,10,3.15),(1,5.3,1.54),16),
            ("plan",(0,3.0,22.0),(0,3.0,0),29),
            ("rear",(-13,15,4.5),(0,4.1,1.6),19)]:
            if label=="plan":
                for ob in scene.objects:
                    if ob.name.startswith(("roof_","gable_","carport_roof")):
                        ob.hide_render=True
            cam.location=loc
            cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
            cam.data.type="ORTHO";cam.data.ortho_scale=scale
            scene.render.filepath=str((sub/(label+".png")).resolve());bpy.ops.render.render(write_still=True)
            if label=="plan":
                for ob in scene.objects:ob.hide_render=False

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("--hybrid-only",action="store_true")
    ns=p.parse_args(sys.argv[sys.argv.index("--")+1:]);main(ns.out,ns.hybrid_only)
