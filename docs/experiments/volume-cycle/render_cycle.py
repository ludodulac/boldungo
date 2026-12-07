"""Whole-house coupled comparisons and real cut views, using the inherited scene only."""
import bpy, bmesh, json, sys
from pathlib import Path
from mathutils import Vector, Matrix
src,poses,dst,profile=sys.argv[sys.argv.index('--')+1:]
out=Path(dst);out.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from alternatives import PROFILES,move
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=str(Path(src).resolve()))
sc=bpy.context.scene
if profile!='base':
    for ob in list(sc.objects):
        if ob.type!='MESH':continue
        if ob.data.users>1:ob.data=ob.data.copy()
        local=ob.matrix_world.inverted()
        for v in ob.data.vertices:
            v.co=local@Vector(move(ob.matrix_world@v.co,PROFILES[profile]))
        ob.data.update()
bpy.context.view_layer.update()
if profile!='base':
    # Export uncropped full model, with coordinates in relative scene units.
    bpy.ops.export_scene.gltf(filepath=str(out/'BOLDUNGO-variante.glb'),export_format='GLB')
    bpy.ops.wm.save_as_mainfile(filepath=str(out/'BOLDUNGO-variante.blend'))
sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading;sh.light='STUDIO';sh.color_type='MATERIAL';sh.show_shadows=False
sh.show_cavity=True;sh.cavity_type='BOTH';sh.background_type='WORLD';sc.world.color=(.20,.24,.31)
cam_data=bpy.data.cameras.new('Vue');cam=bpy.data.objects.new('Vue',cam_data);sc.collection.objects.link(cam);sc.camera=cam
cam_data.sensor_fit='HORIZONTAL'
views=json.loads(Path(poses).read_text())
views={n:views[n] for n in ('p1','p3','p4','p5','entier','plan')}
views['coupe']={'look':[[1.7,-20,3.8],[1.7,0,3.8],13],'image_size':[1120,700],'ortho':True}
for name,p in views.items():
    cuts=[]
    if name=='coupe':
        # Cut only render copies. House interior was not modeled: do not fill unknown rooms.
        for ob in list(sc.objects):
            if ob.type!='MESH':continue
            if ob.name.startswith(('Contexte','Cour','Parvis','Rue —','Trottoir')):
                ob.hide_render=True;continue
            copy=ob.copy();copy.data=ob.data.copy()
            sc.collection.objects.link(copy);ob.hide_render=True
            bm=bmesh.new();bm.from_mesh(copy.data)
            bm.transform(ob.matrix_world)
            bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.0001,
              plane_co=(0,-1.80,0),plane_no=(0,-1,0),clear_outer=True)
            bm.transform(ob.matrix_world.inverted());bm.to_mesh(copy.data);bm.free()
            cuts.append(copy)
    w,h=p['image_size']
    if 'look' in p:
        pos,t,lens=p['look'];cam.location=pos;cam.rotation_euler=(Vector(t)-Vector(pos)).to_track_quat('-Z','Y').to_euler()
        cam_data.type='ORTHO' if p.get('ortho') else 'PERSP';cam_data.ortho_scale=lens
        cam_data.lens=lens;cam_data.shift_x=cam_data.shift_y=0
    else:
        mx,my=p['principal']
        cam.matrix_world=(Matrix(p['rotation_rows']).transposed()@Matrix.Diagonal((1,-1,-1))).to_4x4()
        cam.location=p['center'];cam_data.type='PERSP';cam_data.lens=p['focal_px']*cam_data.sensor_width/w
        cam_data.shift_x=(w/2-mx)/w;cam_data.shift_y=(my-h/2)/w
    sc.render.resolution_x=w;sc.render.resolution_y=h;sc.render.resolution_percentage=100
    sc.render.image_settings.file_format='PNG';sc.render.filepath=str(out/(name+'.png'))
    bpy.ops.render.render(write_still=True)
