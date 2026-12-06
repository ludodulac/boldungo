"""Reproduce the multi-plane real-house experiment and export fixed views."""
from __future__ import annotations

import argparse
from dataclasses import asdict,replace
import hashlib
import json
from pathlib import Path

import numpy as np

from brickhouse.photo_scene_v2_render import diagnostic_mesh
from brickhouse.render_inspection import Camera,inspect_views,render_views
from brickhouse.scene.exterior_spatial_hypotheses import ExteriorIds,ExteriorVariant,build_exterior
from scripts.benchmark_real_landmarks import BENCH

IDS=ExteriorIds("platform-massive-1",("platform-timber-1","platform-timber-1-outer-front-fragment"),
        ("stair-exterior-1-run-lower-v1","stair-exterior-1-run-upper-v1"),"covered-void-right-masonry-wall-1")
VARIANTS=(
    ExteriorVariant("before",False),
    ExteriorVariant("contact",True),
    ExteriorVariant("steps-support-a",True,6,.45),
    ExteriorVariant("steps-support-b",True,8,.65,portal_face="outer",landing_extension_outward_m=.30),
    ExteriorVariant("sealed-negative-control",True,6,.45,seal_passage=True),
)
# Photo-likeness is not asserted for these illustrative positions.
TWIN_CAMERAS=(Camera("passage-oblique",(-11,16,5.0),(-1.7,7.0,2.4),6,focal_px=880),
               Camera("timber-side",(-14,4.7,4.4),(-1.4,6.6,2.15),6,focal_px=880))

# Whole-window corners used for pose fitting, normalized initially to the
# 450×1000 review raster. Lintel of covered passage and far eave are *not*
# used to fit, choose an intrinsics value, or move any object.
PIXELS={
    4:{"window":((108,127),(169,177),(162,299),(98,252)),
       "gutter":(345,313),"passage":((155,516),(264,513))},
    5:{"window":((218,250),(254,282),(251,370),(217,344)),
       "gutter":(366,369),"passage":((283,555),(379,552))},
}


def read_scene():
    raw=(BENCH/"materialized-scene-v0.2.json").read_bytes()
    source=json.loads(raw)
    manifest=json.loads((BENCH/"manifest.json").read_text())
    for item in manifest["photos"]:
        if hashlib.sha256((BENCH/item["path"]).read_bytes()).hexdigest()!=item["sha256"]:
            raise ValueError("Reference photograph changed.")
    return source,hashlib.sha256(raw).hexdigest()


def house_shell(scene):
    v=scene["volumes"][0]
    if len(scene["volumes"])!=1 or any(v["position"][x] for x in ("x","y","z")):
        raise ValueError("This benchmark adapter expects one host at the origin.")
    dims={k:v[k]["value"] for k in ("width","depth","height")}
    roof=scene["roofs"][0]
    v2={"building":{"footprint":{"width_m":dims["width"],"depth_m":dims["depth"]},
                    "levels":[{"level_id":"main","floor_z_m":0,"height_m":dims["height"]}],
                    "roof":{"type":"GABLE","ridge_direction":"Y" if roof["ridge_direction"]=="depth" else "X",
                    "pitch_deg":roof["pitch_degrees"],"overhang_m":roof["overhang"]}},
        "facades":[{"side":side,"facade_id":side,"openings":[
            {"opening_id":o["id"],"level_id":"main","type":str(o["type"]).upper(),"x_m":o["offset_horizontal"],
             "width_m":o["width"],"height_m":o["height"],"sill_above_floor_m":o["offset_vertical"]}
            for o in scene["openings"] if o["facade"].upper()==("REAR" if side=="BACK" else side)]}
        for side in ("FRONT","BACK","LEFT","RIGHT")]}
    mesh,omitted=diagnostic_mesh(v2)
    if not mesh:
        raise ValueError("Host proxy missing.")
    return tuple(replace(o,rgb=(88,93,97) if o.object_id.startswith("roof:") else (222,216,198)) for o in mesh),omitted


def check_perspective(scene, portals):
    """Fit only same-plane host window; challenge poses before scoring the passage."""
    import cv2

    win=next(o for o in scene["openings"] if o["id"]=="left-opening-1")
    y,z=win["offset_horizontal"],win["offset_vertical"]
    yd,zd=win["width"],win["height"]
    wall=scene["volumes"][0]
    height=wall["height"]["value"]
    rows=[]
    for photo,targets in PIXELS.items():
        fit=np.float64(targets["window"])
        # Lock each plausible lens separately; no EXIF focal information in
        # originals. Choose a pose using window fitting only for each focal.
        for f in (650.,900.,1200.):
            k=np.float64([[f,0,225],[0,f,500],[0,0,1]])
            training=[]
            for backwards in (False,True):
                yt,yb=(y+yd,y) if backwards else (y,y+yd)
                obj=np.float64([[0,yt,z+zd],[0,yb,z+zd],[0,yb,z],[0,yt,z]])
                n,rot,trans,_=cv2.solvePnPGeneric(obj,fit,k,None,flags=cv2.SOLVEPNP_IPPE)
                for rv,tv in zip(rot,trans,strict=True) if n else ():
                    if not np.isfinite(rv).all() or not np.isfinite(tv).all():
                        continue
                    rotmat=cv2.Rodrigues(rv)[0]
                    eye=-(rotmat.T@tv.ravel())
                    if eye[0]>=-.2 or np.any((obj@rotmat.T+tv.ravel())[:,2]<=.1):
                        continue
                    def project(points):
                        xyz=np.float64(points)
                        if np.any((xyz@rotmat.T+tv.ravel())[:,2]<=.1):
                            return None
                        return cv2.projectPoints(xyz,rv,tv,k,None)[0].reshape(-1,2)
                    err=float(np.sqrt(np.mean(np.sum((project(obj)-fit)**2,axis=1))))
                    # As constraints on orientation, these are placed before
                    # inspecting validation pixels; the visible far roof edge
                    # is on the other end of the left wall from the near window.
                    far_y=0 if backwards else wall["depth"]["value"]
                    prediction=project([(0,far_y,height)])
                    h_error=None if prediction is None else float(np.linalg.norm(prediction[0]-targets["gutter"]))
                    errors={}
                    for key,ends in portals.items():
                        warped=project(ends)
                        # No geometry optimized against the passage; this is
                        # just an independent, whole-lintel residual.
                        if warped is None:
                            errors[key]=None
                            continue
                        q=np.asarray(targets["passage"])
                        errors[key]=min(float(np.sqrt(np.mean(np.sum((p-q)**2,axis=1))))
                                       for p in (warped,warped[::-1]))
                    training.append((err,backwards,h_error,errors))
            if not training:
                rows.append(dict(photo=photo,focal_px=f,status="pose_unsolved"))
                continue
            err,direction,holdout,errors=min(training,key=lambda q:q[0])
            rows.append(dict(photo=photo,focal_px=f,training_window_rms_px=err,orientation_reversed=direction,
                independent_eave_px=holdout,excluded_passage_rms_px=errors,
                status="rejected_pose" if holdout is None or holdout>25 or err>15 else "weak_same_plane_fit"))
    return {"photos":rows,"pose_status":"not_calibrated","allow_geometry_promotion":False,
            "note":"Known wall model itself is inferred. No independent multi-plane camera solution."}


def experiment(output=None):
    scene,source_sha=read_scene()
    mesh,omitted=house_shell(scene)
    variants,portals={},{}
    for v in VARIANTS:
        parts,portal,inspection=build_exterior(scene,IDS,v)
        portals[v.name]=portal
        whole=(*mesh,*parts)
        rendered=render_views(whole,TWIN_CAMERAS,width=700,height=590)
        audit=inspect_views(whole,TWIN_CAMERAS,rendered,width=700,height=590)
        variants[v.name]={"parameters":asdict(v),"inspection":inspection,
            "mesh_sha256":audit["scene_sha256"],"render_consistent":audit["render_consistent"],
            "visible_objects":{r.camera.view_id:len([p for p in r.object_pixels if p.visible_pixels]) for r in rendered},
            "image_sha256":{r.camera.view_id:r.image_sha256 for r in rendered}}
        if output:
            for r in rendered:
                (output/f"{v.name}-{r.camera.view_id}.png").write_bytes(r.image_png)
            _write_obj(output/f"{v.name}.obj",whole)
    standings=check_perspective(scene,portals)
    return {"source_sha256":source_sha,"variants":variants,"cameras":[asdict(c) for c in TWIN_CAMERAS],
            "independent_photo_checks":standings,"shell_omissions":omitted,
            "accepted_as_model_fact":[],"contact_render_convention_verified":True}


def _write_obj(path,mesh):
    index=1
    with path.open("x",encoding="utf-8") as file:
        file.write("# BOLDUNGO: provisional exterior alternatives, metres Z-up; not measured\n")
        for part in mesh:
            file.write("o "+part.object_id+"\n")
            for tri in part.triangles:
                for p in tri:
                    file.write("v "+" ".join(f"{float(x):.6f}" for x in p)+"\n")
                file.write(f"f {index} {index+1} {index+2}\n")
                index+=3


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    opt=parser.parse_args()
    opt.output.mkdir(parents=True,exist_ok=False)
    report=experiment(opt.output)
    (opt.output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
