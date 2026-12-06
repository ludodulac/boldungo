"""Audit a unitless house-envelope challenger without promoting a metric survey.

The front height hypothesis comes from P1's original-image rectangle and ridge
observations only. P3 is then a shape challenge under the already frozen camera
proxies, not an independent survey. No point cloud or owner measurements are read.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from statistics import median

import numpy as np

from brickhouse.photo_scene_v2_render import _quad
from brickhouse.render_inspection import MeshObject, scene_sha256
from scripts import benchmark_independent_house as ref
from scripts import benchmark_learned_architecture as learned
from scripts import reconstruct_constructive_house as constructive
from scripts import reconstruct_photo_hull as hull


BODY = ("front-wall", "garden-wall", "street-wall", "rear-wall-envelope",
        "front-gable", "rear-gable", "roof-slope", "eave-fascia", "candidate-stack-")


def upper_envelope(mesh, *, hinge, old_eave, old_ridge, eave, ridge):
    """Resize the upper envelope only; do not move the base or annex.

    A continuous piecewise-linear map retains roof-wall contacts. Split every
    crossing triangle at the hinges before changing its height so it cannot
    tilt across a fixed-level opening or warp an existing lower edge.
    """
    if not hinge < min(old_eave, eave) or not old_eave < old_ridge or not eave < ridge:
        raise ValueError("Invalid upright envelope")
    scales=((eave-hinge)/(old_eave-hinge),(ridge-eave)/(old_ridge-old_eave))

    def moved(point):
        x,y,z=point
        z=(eave+(z-old_eave)*scales[1] if z>old_eave else
           hinge+(z-hinge)*scales[0] if z>hinge else z)
        return float(x),float(y),float(z)

    def cut(vertices, level, above):
        result=[]
        inside=lambda p:p[2]>=level if above else p[2]<=level
        for a,b in zip(vertices,vertices[1:]+vertices[:1],strict=True):
            if inside(a):
                result.append(a)
            if inside(a)!=inside(b):
                result.append(a+(b-a)*((level-a[2])/(b[2]-a[2])))
        return result

    def triangles(triangle):
        faces=[list(map(np.asarray,triangle))]
        for level in (hinge,old_eave):
            split=[]
            for vertices in faces:
                if min(p[2] for p in vertices)<level<max(p[2] for p in vertices):
                    split.extend((cut(vertices,level,False),cut(vertices,level,True)))
                else:
                    split.append(vertices)
            faces=split
        return [tuple(map(moved,(face[0],face[i],face[i+1])))
                for face in faces for i in range(1,len(face)-1)
                if np.linalg.norm(np.cross(face[i]-face[0],face[i+1]-face[0]))>1.e-12]

    return tuple(MeshObject(o.object_id,tuple(t for f in o.triangles for t in triangles(f)),o.rgb)
                 if o.object_id.startswith(BODY) else o for o in mesh)


def with_street_context(mesh):
    """Add a sidewalk/curb/road witness, not a reconstruction of actual grade."""
    street=next(o for o in mesh if o.object_id=="terrain-street")
    xy=np.concatenate(street.triangles)
    xa,xb=xy[:,0].min(),xy[:,0].max()
    outside=xy[np.isclose(xy[:,0],xb)]
    near=outside[np.argmin(outside[:,1])]
    far=outside[np.argmax(outside[:,1])]
    skip=(xb-xa)*.04
    width=(xb-xa)*.80
    context=[]
    # Distinct topological bands have fixed scale-free drawing defaults, not
    # inferred physical road widths or an observation of geological grade.
    def band(start,end,z0,z1):
        a,b,c,d=tuple(v+np.array((r,0,z)) for v,r,z in
                       ((near,start,z0),(near,end,z1),(far,end,z1),(far,start,z0)))
        return _quad(a,b,c,d)
    context.append(MeshObject("terrain-street-curb",band(0,skip,0,-.013),(176,171,153)))
    context.append(MeshObject("terrain-street-asphalt-witness",band(skip,width,-.013,-.017),(100,104,108)))
    return (*mesh,*context)


def proposals(paths):
    base, report=constructive.build(paths,"constructive",miter_landing=True,open_landing_access=True)
    front,_=hull._fit_interval(1)
    if front is None:
        raise ValueError("Front profile is underdetermined")
    eave=1/front["center"]
    u,v=hull._warp([hull.FRONT_RIDGE],hull.rectification_of(hull.IMAGE_TIES[1]))[0]
    ridge=eave*(1-v)
    g=report["geometry"]
    old=g["main"]
    # Highest exact level protected by the annex geometry, including the
    # parapet/upstand; do not alter any of its positions or update its evidence.
    hinge=max(float(ref.xyz_bounds(tuple(o for o in base if
        o.object_id.startswith(("guardrail","portal-upstand"))))["maximum"][2]),
        g["deck"]["level_units"])
    height=upper_envelope(base,hinge=hinge,old_eave=old["eaves_units"],
                          old_ridge=old["roof_peak_units"],eave=eave,ridge=ridge)
    return base,height,with_street_context(height),{
        "front_height_interval_width_units":[1/front["high"],1/front["low"]],
        "prior_eave_width_units":old["eaves_units"],"proposed_eave_width_units":eave,
        "proposed_ridge_width_units":ridge,"proposed_ridge_observed_x_not_applied":float(u),
        "protected_z_at_annex_width_units":hinge,"depth_retained_width_units":old["depth_units"],
        "arrival":g["stair"]["flight_points"][-1],
        "provenance":{"upper_envelope":"P1 rectangle aspect and visible ridge; P2 near seam cropped; P3 is challenge",
                      "terrain_context":"P2 visibly separate wall-side strip, curb and road. Widths and grade not verified."},
        "preserved_uncertainty":["relative depth","rear shape","chimney ownership","absolute grade","all metric dimensions"],
    }


def run(photos,output):
    fixed=ref.validate_photos(photos)
    base,height,scene,geometry=proposals(fixed)
    variants={"reference":base,"height":height,"context":scene}
    rows={label:ref.proxy_scores(mesh,output,label)[0] for label,mesh in variants.items()}
    contrast={v:{k:row[k]["silhouette_iou"]-rows["reference"][k]["silhouette_iou"] for k in row}
              for v,row in rows.items() if v!="reference"}
    for label,mesh in variants.items():
        ref.display_mesh(mesh,output,label)
    ref.display_board(output,("reference","height","context"),
        ("Référence 398828c","Hauteur testée avec P1","Rue : contexte schématique"),
        "BOLDÜNGO — volumes et approche, quatre vues fixes","hybrid-massing")
    annex=lambda m: tuple(o for o in m if not o.object_id.startswith((*BODY,"terrain")))
    annex_intact=scene_sha256(annex(base))==scene_sha256(annex(scene))
    access_before=learned.probe_access(base,geometry["arrival"])
    access_after=learned.probe_access(scene,geometry["arrival"])
    hold=[v for k,v in contrast["height"].items() if k.startswith("P3")]
    return {"geometry":geometry,"architecture_metrically_validated":False,"owner_dimensions_used":0,
            "canonical_scene_changed":False,"outcome":"provisional_visual_challenger_only",
            "street_context_excluded_from_shape_scores":True,"annex_geometry_identical":annex_intact,
            "access_before":access_before,"access_after":access_after,
            "holdout_scope":"P3 is a frozen proxy-camera challenge of the P1 height alternative, not a calibrated view",
            "p3_median_delta":median(hold),"p3_worst_delta":min(hold),"delta_against_reference":contrast,
            "proxy_measurements":rows,"scene_sha":{v:scene_sha256(m) for v,m in variants.items()}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,default=ref.PHOTOS)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    ref.write_json(args.output/"hybrid-massing.json",run(args.photos,args.output))


if __name__=="__main__":
    main()
