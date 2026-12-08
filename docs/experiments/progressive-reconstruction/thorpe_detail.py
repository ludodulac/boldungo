"""Reproduce the observed exterior awnings of the Thorpe example (Blender 4.x)."""
from pathlib import Path
import sys
import json
import bpy
from mathutils import Vector

SOURCE, OUT = map(Path, sys.argv[sys.argv.index("--")+1:])
OUT.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(SOURCE.resolve()))
s=bpy.context.scene
before={m.name for m in s.objects if m.type=="MESH"}
m=bpy.data.materials.new("Awnings: light painted metal");m.diffuse_color=(.76,.80,.78,1)
a=bpy.data.materials.new("Awnings: thin off-white stays");a.diffuse_color=(.85,.85,.77,1)


def box(id,points,material):
    mesh=bpy.data.meshes.new(id)
    mesh.from_pydata(points,[],[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
    mesh.update()
    o=bpy.data.objects.new(id,mesh)
    s.collection.objects.link(o);o.data.materials.append(material)
    o["provenance"]="Forme et rôle visibles P2/P4 ; géométrie locale supposée"
    return o


def rays():
    out=[]
    dg=bpy.context.evaluated_depsgraph_get()
    for start,end in [
        *[((i,-6.8,z),(i,-3.15,z)) for i in (1,2.1,3.8) for z in (.6,1.05,1.68)],
        *[((5.5,i,z),(-1.5,i,z)) for i in (7.72,8.35,10.05) for z in (.6,1.1,1.85)],
    ]:
        o,e=map(Vector,(start,end)); delta=e-o
        out.append(not s.ray_cast(dg,o,delta.normalized(),distance=delta.length)[0])
    return out


old=rays()
for label in ("east_shutter_near","east_shutter_far"):
    o=s.objects[label];pts=[o.matrix_world@v.co for v in o.data.vertices]
    x=max(p.x for p in pts)+.14; lo=min(p.y for p in pts);hi=max(p.y for p in pts); high=max(p.z for p in pts)+.23
    projection=min(.63,(hi-lo)*.36);drop=.22
    corners=[(x,lo-.08,high),(x+projection,lo-.08,high-drop),
             (x+projection,hi+.08,high-drop),(x,hi+.08,high)]
    box(label+"-auvent",[(X,Y,Z+delta) for delta in (0,.025) for X,Y,Z in corners],m)
    for i,y in enumerate((lo+.09,hi-.09)):
        side=[(x,y,high-.37),(x+projection,y,high-drop-.044),
              (x+projection,y,high-drop),(x,y,high-.326)]
        box(label+f"-mat-{i+1}",[(X,Y+delta,Z) for delta in (0,.026) for X,Y,Z in side],a)

after=rays()
assert old==after and all(after)
assert before.issubset({o.name for o in s.objects})
s["detail_test"]="18 des 18 rayons contrôlés restent libres ; pas de validation du porche réel"
bpy.ops.wm.save_as_mainfile(filepath=str((OUT/"thorpe-detail.blend").resolve()))
bpy.ops.export_scene.gltf(filepath=str((OUT/"thorpe-detail.glb").resolve()))
bpy.ops.object.camera_add(); cam=bpy.context.object;s.camera=cam
s.render.engine="BLENDER_WORKBENCH"
s.display.shading.color_type="MATERIAL";s.display.shading.show_shadows=False
s.display.shading.show_cavity=True;s.display.shading.cavity_type="BOTH"
s.render.resolution_x=1100;s.render.resolution_y=755;s.render.resolution_percentage=100
s.render.image_settings.file_format="PNG"
cameras={"street":((20,2.,3.),(0,2.3,1.65),22.),"angle":((14,-10,5.),(0,.60,1.70),20.)}
for label,(loc,target,scale) in cameras.items():
    cam.location=loc
    cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type="ORTHO";cam.data.ortho_scale=scale
    s.render.filepath=str((OUT/(label+".png")).resolve());bpy.ops.render.render(write_still=True)
(OUT/"detail-check.json").write_text(json.dumps({"mesh_additions":6,"preserved_original":len(before),"free_before":sum(old),"free_after":sum(after),"tested":len(after)},indent=2))
