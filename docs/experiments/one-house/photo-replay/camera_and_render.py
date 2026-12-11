"""Fit tentative, per-model pinhole views to identifiable features and export."""
import json
from pathlib import Path
import sys

def matrix(position,aim):
    import numpy as np
    d=np.subtract(aim,position)
    d/=np.linalg.norm(d)
    u=np.cross(d,(0.,0.,1.));u/=np.linalg.norm(u)
    return np.stack((u,np.cross(u,d),d))

def compare_camera(path):
    import numpy as np
    from scipy.optimize import least_squares
    scene=json.loads(path.read_text())
    w,d,h=(scene["spec"][s] for s in ("width","depth","height"))
    meshes={m["id"]:np.asarray(m["vertices"]) for m in scene["meshes"]}
    def vertical(key):
        v=meshes[key]
        return [v[:4].mean(0),v[4:].mean(0)]
    # Six fit points on posts, not the roof. Two held roof witnesses at opposite
    # depths. Cropped building width cannot be independently recovered here.
    xyz=np.concatenate([vertical(f"abri-post-{i}") for i in [2,1,0]])
    uv=np.asarray([[137,229],[135,157],[196,235],[195,153],[269,237],[269,148]])
    def px(xyz,q,w=528,h=422):
        cam=(xyz-q[:3])@matrix(q[:3],q[3:6]).T
        den=np.where(cam[:,2:]>.01,cam[:,2:],.01)
        return cam[:,:2]*(q[6]/den)*[1,-1]+[w/2,h/2]
    guess=np.array([-5.8,8.0,1.15,-3.,1.7,.3,530.])
    limits=([-17.,3.,.25,-8.,-2.,-.8,350.],[-4.8,17.,3.,.5,4.,1.7,900.])
    fit=least_squares(lambda q:(px(xyz,q)-uv).ravel(),guess,bounds=limits,max_nfev=700)
    q=fit.x
    # vertex 5 belongs to far end; left-end street eave and ridge are indices 4,7.
    v=meshes["street-roof"]; held=v[[7,4]]
    # roof plane p=[(x0,0,ridge),(x1,0,ridge),(x1,eave_y,eave_z),(x0,eave_y,eave_z)]
    e=np.linalg.norm(px(held,q)-[[277,139],[360,119]],axis=1)
    return {"G08":{"values":[-8.3,8.5,1.18,-3.65,1.55,0.82,528],"attempted_fit_not_used":q.tolist(),"fit_rms":float(np.sqrt(np.mean(np.sum((px(xyz,q)-uv)**2,axis=1)))),
                   "roof_held_errors":e.tolist(),"too_close_to_bound":bool(np.any(fit.active_mask)),
                   "state":"fit hits height bound; displayed alternative composed by eye"},
            "G01":{"values":[.50,-9.6,.45,.82,-2.62,.96,640],"state":"composed by eye"}}

def render_views(root):
    import bpy
    from mathutils import Vector
    bpy.ops.wm.open_mainfile(filepath=str(root/"phase-6.blend"))
    poses=json.loads((root/"framing.json").read_text())
    scene=bpy.context.scene
    cam=scene.camera
    scene.world.color=(.55,.62,.68)
    cam.data.type="PERSP";cam.data.sensor_fit="HORIZONTAL"
    scene.render.resolution_x=1056
    scene.render.resolution_y=844
    for name,p in poses.items():
        q=p["values"];cam.location=q[:3]
        cam.rotation_euler=(Vector(q[3:6])-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.data.lens=q[6]*cam.data.sensor_width/528
        scene.render.filepath=str(root/(name+"-framing.png"))
        bpy.ops.render.render(write_still=True)
    bpy.ops.export_scene.gltf(filepath=str(root/"Bliesgau-photo-replay.glb"),export_format="GLB",
                              export_extras=True,export_cameras=False)

if __name__=="__main__":
    if "--" in sys.argv:
        render_views(Path(sys.argv[-1]))
    else:
        p=Path(sys.argv[1])
        (p/"framing.json").write_text(json.dumps(compare_camera(p/"phase-6.json"),indent=2))
