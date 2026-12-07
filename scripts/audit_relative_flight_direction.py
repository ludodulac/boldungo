"""Cross-camera direction hypotheses; reserve a third photograph for challenge."""
from __future__ import annotations

import argparse
from pathlib import Path
import numpy as np

from brickhouse.render_inspection import _camera_basis
from scripts import benchmark_relative_appearance as app
from scripts import audit_relative_stair_photos as photo


def image_plane(fit,endpoints,angle):
    eye,_,forward,right,up=_camera_basis(fit.camera)
    p=np.asarray(endpoints,dtype=float).mean(axis=0)
    a=np.deg2rad(angle)
    dx,dy=np.cos(a),np.sin(a)
    direction=dx*right-dy*up
    f=fit.camera.focal_px
    if f:
        ray=forward+(p[0]-fit.size[0]/2)*right/f-(p[1]-fit.size[1]/2)*up/f
    else:
        ray=forward
    n=np.cross(ray,direction)
    return n/np.linalg.norm(n)


def compatible_direction(a,b):
    v=np.cross(a,b)
    # Parallel backprojection planes leave direction nearly unconstrained.
    spread=float(np.linalg.norm(v))
    if spread<.12 or abs(v[2])<1e-8:
        return None,spread
    return np.sign(v[2])*v/spread,spread


def run(paths):
    rows,repair,_=app.con.build_variants(paths)
    mesh=rows["masonry"].mesh
    p3=app.eave_pose(mesh)
    pp=app.pose_variants(mesh,3)
    p4=app.pose_variants(mesh,4)
    p5=app.pose_variants(mesh,5)
    results=[]
    for group,fits in (("near-side-eave",p3),("pinhole-facade-only",pp)):
        for f in fits:
            for g in p5:
                a=image_plane(f,np.multiply(photo.TRACKS[3]["lower_near"],f.size[0]/800),-38.06)
                b=image_plane(g,np.multiply(photo.TRACKS[5]["lower_near"],g.size[1]/800),43.21)
                d,w=compatible_direction(a,b)
                if d is None:
                    results.append({"family":group,"status":"degenerate","plane_sine":w})
                    continue
                end=np.asarray(repair.lower.end,dtype=float)
                rise=end[2]-repair.lower.start[2]
                start=end-d*rise/d[2]
                yaw=float(np.degrees(np.arctan2(d[1],d[0])))
                angle_reserve=[]
                for hold in p4:
                    xy=app.project((start,end),hold.camera,hold.size)
                    screen=app.undirected(xy) if xy is not None else None
                    if screen is not None:
                        angle_reserve.append(app.wave_distance(screen,56.50))
                terrain=app.old.footprint_height(mesh,start[:2])
                results.append({"family":group,"status":"direction_only_not_a_triangulated_flight",
                                "plane_sine":w,"heading_deg":yaw,
                                "run_over_rise":float(np.linalg.norm(d[:2])/d[2]),
                                "reserve_p4_direction_error_deg":angle_reserve,
                                "representative_start_over_modeled_ground":terrain is not None,
                                "capacity_verified":False})
    return {"results":results,"owner_sidecars_used":0,
            "note":"P3/P5 approximate viewing directions, P4 withheld challenge. Same edge identification is provisional."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos",type=Path,default=app.ref.PHOTOS)
    p.add_argument("--output",type=Path,required=True)
    arg=p.parse_args()
    app.ref.write_json(arg.output,run(app.ref.validate_photos(arg.photos)))
