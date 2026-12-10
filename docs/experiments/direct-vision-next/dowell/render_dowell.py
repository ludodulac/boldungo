"""Blender adapter for Dowell test, same framing across geometry hypotheses."""
from pathlib import Path
import sys,json
import bpy
import bmesh
from mathutils import Vector

args=sys.argv[sys.argv.index('--')+1:]
root=Path(args[0]); trial=args[1]
views={'F':((-0.15,-3.9,.21),(0,0,3.8),14.9),
       'NL':((-2.5,-4,.32),(-.1,.12,3.70),16.7),
       'NR':((2.5,-4,.32),(.1,.12,3.70),16.7),
       'SIDE':((-4,-.14,.20),(-.1,.8,3.8),16.7),
       'STAIRS':((-4,-2.8,.72),(-5.3,6.12,1.5),6.2),
       'PLAN':((.0001,0,4),(0,.75,0),17.6),
       'COUPE':((-4,0,.0001),(-.1,.8,3.8),16.7)}
def run(k):
    p=root/trial/f'phase-{k}.json'
    d=json.loads(p.read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    mats={}
    ss=s.display.shading
    ss.light='STUDIO';ss.color_type='MATERIAL';ss.show_shadows=False
    ss.show_cavity=True;ss.cavity_type='BOTH';ss.background_type='WORLD'
    s.world=bpy.data.worlds.new('FOND');s.world.color=(.20,.26,.30)
    for m in d['meshes']:
        mesh=bpy.data.meshes.new(m['id']);mesh.from_pydata(m['vertices'],[],m['faces']);mesh.update()
        # Source JSON polygons can have either handedness. Rendering is two-sided;
        # make mesh normals consistent for the closed parts only.
        if len(m['faces'])>1:
            bm=bmesh.new();bm.from_mesh(mesh)
            bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(mesh);bm.free()
        obj=bpy.data.objects.new(m['id'],mesh);s.collection.objects.link(obj)
        obj['role']=m['role'];obj['provenance']=m['status'];obj['photos']=' '.join(m['evidence'])
        key=(m['role'],m['status'])
        if key not in mats:
            mat=bpy.data.materials.new('-'.join(key))
            col=m['color']
            if m['status']=='unknown':col=[.46*a+.54*b for a,b in zip(col,[.48,.61,.68])]
            mat.diffuse_color=(*col,1)
            mats[key]=mat
        mesh.materials.append(mats[key])
    camera=bpy.data.cameras.new('View of model');o=bpy.data.objects.new('Camera',camera)
    s.collection.objects.link(o);s.camera=o;camera.type='ORTHO'
    s.render.engine='BLENDER_WORKBENCH'
    s.render.resolution_x=850;s.render.resolution_y=635;s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG';s.view_settings.view_transform='Standard'
    for name in (['F','SIDE'] if k!=6 else ['F','NL','NR','SIDE','STAIRS','PLAN','COUPE']):
        vec,targ,scale=views[name]
        extra=None
        if name=='COUPE':
            s.render.resolution_x=940;s.render.resolution_y=630
            extra=[]
            for ob in s.objects:
                if ob.type=='MESH' and ob['role'] in ('wall','roof') and ob.name.startswith(('nord','annexe-nord','toiture','corniche','rive-annexe')):
                    # Uncover the main interior and wing side visually, without
                    # inventing floor slabs or making the cut view the base model.
                    ob.hide_render=True;extra.append(ob)
        centre=Vector(targ)
        o.location=centre+Vector(vec).normalized()*27
        o.rotation_euler=(centre-o.location).to_track_quat('-Z','Y').to_euler()
        camera.ortho_scale=scale
        s.render.filepath=str(p.with_name(f'{p.stem}-{name}.png'))
        bpy.ops.render.render(write_still=True)
        for ob in extra or []:ob.hide_render=False
        s.render.resolution_x=850;s.render.resolution_y=635
    vec,targ,scale=views['NL'];centre=Vector(targ)
    o.location=centre+Vector(vec).normalized()*27
    o.rotation_euler=(centre-o.location).to_track_quat('-Z','Y').to_euler();camera.ortho_scale=scale
    s.render.filepath='//rendu.png'
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(p.with_suffix('.blend')))
    if k==6:
        bpy.ops.export_scene.gltf(filepath=str(p.with_name('Dowell.glb')),export_format='GLB',export_cameras=False)
        bpy.ops.wm.obj_export(filepath=str(p.with_name('Dowell.obj')),export_materials=True)

sel=[int(x) for x in args[2:]] or range(1,7)
for n in sel:run(n)
