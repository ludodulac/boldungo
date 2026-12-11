"""Blender background renderer; traces genuine LDraw geometry, not stand-ins."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import sys

import bpy
from mathutils import Vector

here = Path(__file__).resolve()
sys.path.insert(0,str(here.parents[2]/'lego_geometry_engine'/'src'))
from lego_geometry_engine.library import LDrawLibrary
from lego_geometry_engine.core import Transform

ROT = ((1,0,0,0,1,0,0,0,1), (0,0,1,0,1,0,-1,0,0),
       (-1,0,0,0,1,0,0,0,-1), (0,0,-1,0,1,0,1,0,0))


def color_table(root):
    line=re.compile(r'^0 !COLOUR\s+(\S+)\s+CODE\s+(\d+)\s+VALUE\s+#([0-9A-Fa-f]{6})')
    return {int(m[2]):tuple((int(m[3][i:i+2],16)/255.)**2.2 for i in [0,2,4])
            for s in (root/'LDConfig.ldr').read_text(encoding='utf-8-sig',errors='replace').splitlines()
            if (m:=line.match(s))}


def render(root, model_path, views=('face','relief'), *, articulated=False):
    if not model_path.is_file():raise FileNotFoundError(model_path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lib=LDrawLibrary(root)
    colors=color_table(root)
    by_colour={}
    footprint=[]
    instances=[]
    # Read the exported LDraw, not an easier alternate representation.
    for ln in model_path.read_text(encoding='utf8').splitlines():
        p=ln.split()
        if p[:1]!=['1']:continue
        col=int(p[1]); x,y,z=map(float,p[2:5]); T=list(map(float,p[5:14])); name=p[14]
        # Free angles are opt-in for files whose joint has been checked
        # by a separate (construction, not rendering) pass.
        tol=1.e-6
        if (any(not math.isfinite(v) for v in (x,y,z,*T))
            or (not articulated and any(v not in (-1,0,1) for v in T))
            or any(abs(sum(T[3*i+k]*T[3*j+k] for k in range(3))-int(i==j))>tol
                   for i in range(3) for j in range(3))
            or abs(T[0]*(T[4]*T[8]-T[5]*T[7])-T[1]*(T[3]*T[8]-T[5]*T[6])+T[2]*(T[3]*T[7]-T[4]*T[6])-1)>tol):
            raise ValueError(f'not a proper LEGO rotation: {name}')
        ldraw=lib.load_part(name)
        vertices,faces=by_colour.setdefault(col,([],[]))
        M=Transform(((T[0],T[1],T[2],x),(T[3],T[4],T[5],y),(T[6],T[7],T[8],z),(0.,0.,0.,1.)))
        corners=[M.point((u,v,w)) for u in (ldraw.bbox.minimum[0],ldraw.bbox.maximum[0])
                 for v in (ldraw.bbox.minimum[1],ldraw.bbox.maximum[1]) for w in (ldraw.bbox.minimum[2],ldraw.bbox.maximum[2])]
        footprint.extend((a*.025,-c*.025,-b*.025) for a,b,c in corners)
        instances.append((name,col))
        # A true mesh per color for rendering. The editable .ldr preserves
        # individual pieces. Deduplicate triangles vertices per part instance.
        a={}
        for face in ldraw.triangles:
            f=[]
            for pt in face:
                if pt not in a:
                    xx,yy,zz=M.point(pt)
                    a[pt]=len(vertices)
                    vertices.append((xx*.025,-zz*.025,-yy*.025))
                f.append(a[pt])
            if len(set(f))==3:faces.append(tuple(reversed(f)))
    if not instances:raise ValueError('no LDraw instances')
    scene=bpy.context.scene
    for col,(vertices,faces) in by_colour.items():
        name=f'LDraw {col}'
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata(vertices,[],faces);mesh.update()
        obj=bpy.data.objects.new(name,mesh);scene.collection.objects.link(obj)
        mat=bpy.data.materials.new(name); mat.diffuse_color=(*colors[col],1.);mesh.materials.append(mat)
    if not footprint:raise ValueError('no object extents')
    xx,yy,zz=zip(*footprint)
    center=Vector(((min(xx)+max(xx))/2,(min(yy)+max(yy))/2,(min(zz)+max(zz))/2))
    w=max(xx)-min(xx);h=max(yy)-min(yy)
    scene.world=bpy.data.worlds.new('Studio');scene.world.color=(.20,.22,.253)
    scene.render.engine='BLENDER_WORKBENCH'
    scene.render.resolution_x=1180
    scene.render.resolution_y=900
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.view_settings.view_transform='Standard'
    s=scene.display.shading
    s.light='STUDIO';s.studio_light='paint.sl';s.color_type='MATERIAL';s.background_type='WORLD'
    s.show_cavity=True;s.cavity_type='BOTH';s.cavity_ridge_factor=1.0;s.cavity_valley_factor=1.0
    s.curvature_ridge_factor=.7;s.curvature_valley_factor=.9
    s.show_shadows=False
    data=bpy.data.cameras.new('Vue');cam=bpy.data.objects.new('Vue',data)
    scene.collection.objects.link(cam);scene.camera=cam
    data.type='ORTHO'
    data.clip_end=300
    for view in views:
        if view=='face':
            cam.location=center+Vector((0,0,54))
            cam.rotation_euler=(0,0,0)
        elif view=='relief':
            cam.location=center+Vector((14,-19,32))
            cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
        elif view=='profil':
            cam.location=center+Vector((0,-54,0))
            cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
        elif view=='detail':
            if (model_path.parent/'analyse.json').is_file():
                data_img=json.loads((model_path.parent/'analyse.json').read_text())
                accents=data_img['accent_candidates'][:2]
                if accents:
                    cx=sum(u['x'] for u in accents)/len(accents)
                    cz=sum(u['z'] for u in accents)/len(accents)+.075
                    center_detail=center+Vector(((cx-.5)*max(w-2.,1),-(cz-.5)*max(h-2.,1),0))
                else: center_detail=center
            else: center_detail=center
            cam.location=center_detail+Vector((0,0,54))
            cam.rotation_euler=(0,0,0)
        elif view=='rasante':
            cam.location=center+Vector((.7,-32,23))
            cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
        else:raise ValueError(view)
        rot=cam.rotation_euler.to_matrix()
        inv=rot.transposed()
        f=[inv@(Vector(pt)-center) for pt in footprint]
        m=[(max(v[i] for v in f)+min(v[i] for v in f))/2 for i in (0,1)]
        ext=[max(v[i] for v in f)-min(v[i] for v in f) for i in (0,1)]
        if view!='detail':cam.location += rot@Vector((*m,0))
        data.ortho_scale=w*.46 if view=='detail' else max(ext[0],ext[1]*1180/900)*1.10
        scene.render.filepath=str(model_path.with_suffix(''))+'-'+view+'.png'
        bpy.ops.render.render(write_still=True)
    return len(instances)

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    library, model=map(Path,args[:2])
    opts=[a for a in args[2:] if a!='--articule']
    print(f'{render(library,model,opts or ("face","relief"),articulated="--articule" in args[2:])} LDraw parts')
