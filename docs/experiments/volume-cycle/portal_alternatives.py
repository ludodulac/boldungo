"""Portal alternatives without dimensions from the owner reference.
blender -b -t 4 --python portal_alternatives.py -- DEST
"""
import bpy,json,sys
from pathlib import Path
from mathutils import Vector

out=Path(sys.argv[-1]);out.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
sc=bpy.context.scene
sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading;sh.light='STUDIO';sh.color_type='MATERIAL';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';sc.world.color=(.20,.24,.31)
sc.render.image_settings.file_format='PNG'
cam_data=bpy.data.cameras.new('Vue');cam=bpy.data.objects.new('Vue',cam_data);sc.collection.objects.link(cam);sc.camera=cam

def mat(n,c):
    m=bpy.data.materials.new(n);m.diffuse_color=(*c,1);return m
light=mat('Forme extérieure appuyée par les deux vues',(.75,.72,.64))
guess=mat('Orange - face ou profondeur supposée',(.77,.37,.18))
datum=mat('Plan de niveau indicatif',(.30,.30,.29))

def box(name,lo,hi,material):
    bpy.ops.mesh.primitive_cube_add(size=1,location=[(a+b)/2 for a,b in zip(lo,hi)])
    o=bpy.context.object;o.name=name;o.dimensions=[b-a for a,b in zip(lo,hi)]
    o.data.materials.append(material)
    return o

profiles={'cap':.018,'niche':.40,'deep':1.10,'unknown':None}
report={}
for case,depth in profiles.items():
    for o in list(sc.objects):
        if o.type=='MESH':bpy.data.objects.remove(o,do_unlink=True)
    sl=.59
    box('Linteau et bandeau',(-sl-.12,0,1.0),(.14,.55,1.51),light)
    box('Jambage et retour extérieur', (0,0,-.04),(.14,.55,1.0),light)
    box('Joue opposée, bord',(-sl-.12,0,0),(-sl,.12,1),light)
    box('Niveau de seuil, repère provisoire',(-sl-.17,-.55,-.075),(.2,1.26,0),datum)
    if depth is not None:
        box('Face arrière éventuelle',(-sl,depth,0),(0,depth+.07,1),guess)
        if depth>.45:
            box('Prolongement éventuel du couvrement',(-sl-.10,.55,1),(.14,depth+.07,1.13),guess)
    bpy.context.view_layer.update()
    deps=bpy.context.evaluated_depsgraph_get()
    hit,p,_,_,o,_=sc.ray_cast(deps,Vector((-.295,-.35,.52)),Vector((0,1,0)),distance=1.65)
    report[case]={'centerline_inward_model_hit':round(p.y,5) if hit else None,
                  'not_an_observed_measurement':True,'solid_hit_name':o.name if hit else None}
    bpy.ops.object.select_all(action='DESELECT')
    for o in sc.objects:
        if o.type=='MESH':o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(out/(case+'.glb')),export_format='GLB',use_selection=True)
    for n,position,target,scale,res in [
        ('perspective',(-1.6,-2.36,1.15),(-.32,.08,.70),34,(720,620)),
        ('coupe',(3.5,.38,.72),(0,.38,.72),2.3,(720,510)),
    ]:
        copies=[]
        if n=='coupe':
            # Actual section through the middle of the opening. Clip geometric copies.
            import bmesh
            for obj in list(sc.objects):
                if obj.type!='MESH':continue
                cp=obj.copy();cp.data=obj.data.copy();sc.collection.objects.link(cp);obj.hide_render=True
                bm=bmesh.new();bm.from_mesh(cp.data);bm.transform(cp.matrix_world)
                bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.0001,
                    plane_co=(-.295,0,0),plane_no=(1,0,0),clear_outer=True)
                bm.transform(cp.matrix_world.inverted());bm.to_mesh(cp.data);bm.free()
                copies.append((obj,cp))
        cam.location=position;cam.rotation_euler=(Vector(target)-Vector(position)).to_track_quat('-Z','Y').to_euler()
        cam_data.type='ORTHO' if n=='coupe' else 'PERSP'
        cam_data.lens=scale;cam_data.ortho_scale=scale
        sc.render.resolution_x,sc.render.resolution_y=res;sc.render.resolution_percentage=100
        sc.render.filepath=str(out/(case+'-'+n+'.png'));bpy.ops.render.render(write_still=True)
        for obj,cp in copies:obj.hide_render=False;bpy.data.objects.remove(cp,do_unlink=True)
(out/'case-checks.json').write_text(json.dumps(report,indent=2))
