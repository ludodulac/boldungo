"""Fresh five-photo hypotheses. The legacy mesh is constructed only in compare.

New geometry is frozen without old dimensions or sidecars. Display coordinates
are fractions of one assumed front span, not metres. Reviewed 2D marks/camera
proxies are disclosed and are never treated as independent metric evidence.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
from pathlib import Path
import json
from statistics import median

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from brickhouse.render_inspection import (
    Camera, MeshObject, _camera_basis, inspect_views, render_views, scene_sha256,
)
from brickhouse.vision.architectural_priority import (
    compare_architecture, evidence_from_comparison, inspect_architecture,
)
from brickhouse.vision.photo_render_comparison import (
    compare_view, mask_from_labels, render_label_evidence,
)

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "frontend/benchmarks/real-house-5"
FRONT_WIDTH_FRAME = "one_front_eave_width_dimensionless_v1"
# Frozen original fingerprints, not derived geometry, EXIF or owner dimensions.
ORIGINAL_SHA = (
    "81f064aa642f3e51c284473583e9c48016535177510b2cddde8f60676f87fa07",
    "490a9058e9de9b689860256e4b9bb22f16111256106cc48fd90612c5ae3c6ec3",
    "4b53ec191f74a9c9b4c29a960eb15af60c3ad3337e8c8b19b2bab8ffe797e0dc",
    "ca8488a165ecbd687c4c2c6b42b989e57becca0c2684c01b2dd6b6bcc9c02733",
    "690b83c1af13f7a68a31e5a30a1d14d9967c565c647661743ac8d46732874093",
)
STUDIO = (
    Camera("avant",(.72,-3.58,.63),(.43,.45,.44),1.85,focal_px=1020),
    Camera("rue",(3.4,-1.30,1.08),(.44,.48,.41),1.85,focal_px=970),
    Camera("jardin",(-2.87,1.59,1.01),(.40,.51,.38),1.85,focal_px=985),
    Camera("vers-escalier",(-1.70,3.35,.96),(.40,.55,.36),1.85,focal_px=970),
)
# Photo-review marks in thumbnails. Only the visible contour contributes. Right
# foliage and neighboring buildings are explicitly excluded. P2/P4/P5 are used
# visually in the private board, not mislabelled as calibrated comparisons.
EVIDENCE = {
    "P1": {"size":(342,760),
           "eave":((13,261),(316,242)),
           "visible":((9,198),(306,195),(306,464),(187,520),(9,518)),
           "silhouette":((9,260),(157,215),(316,239),(312,466),(187,520),(9,514))},
    "P3": {"size":(700,315),
           "eave":((242,37),(485,26)),
           "visible":((248,15),(492,13),(492,224),(260,224)),
           "silhouette":((242,38),(493,20),(485,39),(485,248),(244,239)),
           "deck_fascia":((264,190),(445,194),(477,202),(471,212),(265,205)),
           "guardrail":((262,150),(443,150),(478,165),(473,199),(267,193))},
}
PAD = (245,246,248)


def _numeric_json(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"Unexpected JSON type: {type(value).__name__}")


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2,
                              allow_nan=False, default=_numeric_json)+"\n")


def validate_photos(directory):
    paths={i:directory/f"{i:02d}-original.jpg" for i in range(1,6)}
    received=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths.values()]
    if tuple(received)!=ORIGINAL_SHA:
        raise ValueError("Expected the five pinned photographs, in their original order")
    return paths


def xyz_bounds(mesh):
    xyz=np.concatenate([np.asarray(o.triangles).reshape(-1,3) for o in mesh])
    return {"minimum":xyz.min(axis=0).tolist(),"maximum":xyz.max(axis=0).tolist(),
            "spans":np.ptp(xyz,axis=0).tolist()}


def triangle_transform(mesh, factors, shift=(0,0,0)):
    factor=np.asarray(factors, dtype=float)
    translation=np.asarray(shift,dtype=float)
    if factor.shape!=(3,) or not np.isfinite(factor).all() or min(factor)<=0 or not np.isfinite(translation).all():
        raise ValueError("Transform must preserve a finite upright axis frame")
    return tuple(MeshObject(o.object_id,tuple(tuple(tuple(float(x) for x in p) for p in t) for t in
               (np.asarray(o.triangles)*factor+translation)),o.rgb) for o in mesh)


def _depth_hybrid(constructive, geometry, target_prefix=("front-wall","street-wall","garden-wall",
                                                        "rear-wall-envelope","walls:")):
    core=tuple(o for o in constructive if o.object_id.startswith(target_prefix))
    if not core:
        return None, {"status":"no_explicit_construction_body_roles"}
    old=xyz_bounds(core)["spans"][1]
    proposal=xyz_bounds(geometry)["spans"][1]
    if old<=0 or proposal<=0:
        return None,{"status":"undefined_depth"}
    k=proposal/old
    if not .65<=k<=1.45:
        return None,{"status":"conflict_too_large_for_provisional_hybrid","depth_ratio":k,
                    "constructive":old,"geometric":proposal}
    if abs(k-1)<.015:
        return None,{"status":"depth_within_proxy_tolerance","depth_ratio":k,"constructive":old,"geometric":proposal}
    # This retains adjacency but assumes all offsets along Y follow the main
    # mass. That is a hypothesis; score slab, facade and joints separately.
    return triangle_transform(constructive,(1,k,1)),{"status":"provisional_transfer_only",
                "depth_ratio":k,"constructive":old,"geometric":proposal,
                "dependent_inputs":"same photographs, no independent reference",
                "metric_geometry":False}


def freeze(out, directory):
    # No legacy readers in this phase, not even imported. The caller can give
    # it a directory containing only the five verified photographs.
    from scripts import reconstruct_constructive_house as constructive
    from scripts import reconstruct_photo_hull as hull
    paths=validate_photos(directory)
    meshsets, method_data={}, {}
    for kind in ("visual","constructive"):
        mesh,method_data[kind]=constructive.build(paths,style=kind)
        meshsets[kind]=mesh
    alternative, method_data["geometry"]=hull.build(paths)
    if not alternative:
        raise ValueError("Geometry path returned no provisional shell")
    for name,mesh in sorted(alternative.items()):
        meshsets["geometry-"+name]=mesh
    evidence={k:xyz_bounds(v) for k,v in alternative.items()}
    center=median(v["spans"][1] for v in evidence.values())
    key=min(evidence,key=lambda k: (abs(evidence[k]["spans"][1]-center),k))
    hybrid,method_data["hybrid"]=_depth_hybrid(meshsets["constructive"],alternative[key])
    method_data["hybrid"]["proposed_by"]=key
    if hybrid:
        meshsets["hybrid-depth"]=hybrid
    escaped=[n for n in meshsets if not all(c.isascii() and (c.isalnum() or c in "-_") for c in n)]
    if escaped:
        raise ValueError("Unexpected alternative geometry name")
    report={"schema":"boldungo.independent-hypotheses.v1","mode":"five_originals_no_owner_dimensions",
            "photo_sha256":ORIGINAL_SHA,"owner_dimensions_used":0,"legacy_mesh_used":False,
            "coordinate_system":FRONT_WIDTH_FRAME,"methods":method_data,
            "arbitration":arbitrate(method_data),
            "chosen_geometry_display_only":"geometry-"+key,
            "candidates":{n:{"sha":scene_sha256(m),"bounds":xyz_bounds(m),
                        "mesh":[asdict(x) for x in m]} for n,m in meshsets.items()}}
    write_json(out/"frozen-fresh.json",report)
    return report


def arbitrate(data):
    from brickhouse.scene.independent_evidence import Prediction, compare_predictions
    front, street, garden, _, rear = ORIGINAL_SHA
    claims=[]
    def ratio(method,component,attribute,value,sources,*,hypothesis="main",occluded=False):
        claims.append(Prediction(method,component,attribute,(value,value),sources,
                     frame=FRONT_WIDTH_FRAME,hypothesis=hypothesis,occluded=occluded))
    for method in ("visual","constructive"):
        geom=data[method]["geometry"]
        ratio(method,"main","depth",geom["main"]["depth_units"],(front,garden))
        ratio(method,"main","eave_height",geom["main"]["eaves_units"],(front,garden))
        ratio(method,"terrace","outreach",geom["deck"]["projection_x_units"],(garden,rear),occluded=True)
        ratio(method,"street","rear_local_level",geom["terrain"]["street_back_relative_z"],(street,),
              occluded=True)
        claims.append(Prediction(method,"stairs","route",geom["stair"]["hypothesis"],(garden,rear)))
    for label,d in data["geometry"]["depth_by_variant"].items():
        sources=(front,street) if label=="street_profile" else ((front,garden) if label=="garden_profile"
                                                               else (front,street,garden))
        ratio("plane-extrusion","main","depth",d,sources,hypothesis=label)
    ratio("plane-extrusion","main","eave_height",data["geometry"]["height_per_front_width"],(front,))
    return compare_predictions(claims)


def frozen_meshsets(report):
    if (report["mode"]!="five_originals_no_owner_dimensions"
        or report["owner_dimensions_used"]!=0 or report["legacy_mesh_used"]
        or tuple(report["photo_sha256"])!=ORIGINAL_SHA):
        raise ValueError("Expected frozen blind alternatives")
    meshsets={}
    for name, record in report["candidates"].items():
        mesh=tuple(MeshObject(o["object_id"],tuple(tuple(tuple(v) for v in t) for t in o["triangles"]),
                              tuple(o["rgb"])) for o in record["mesh"])
        if scene_sha256(mesh)!=record["sha"]:
            raise ValueError(f"{name}: mismatched mesh and revision")
        meshsets[name]=mesh
    return meshsets


def legacy_comparator():
    # Recompute the published ee4c4b3 variant, then uniformly rescale for fair
    # dimensionless display. This is a comparator, never an input to freeze().
    from scripts import benchmark_blind_house as prior
    from scripts import benchmark_architecture_priority as priority
    r=prior.build()
    wall=r["cycles"]["reviewed"]["wall"]
    mesh=prior.model(wall,r["front_regions"],True,True,annex_variant=priority.BASE_SETTINGS)[0]
    mesh=priority.with_openings(mesh,wall,priority.opening_regions())
    mesh=priority.with_masonry(mesh,wall,kind="passage")
    return triangle_transform(mesh,[1/wall["width"]]*3)


def anchored_camera(view, forward, world_edge):
    raster=EVIDENCE[view]["size"]
    f=np.asarray(forward,dtype=float)
    f/=np.linalg.norm(f)
    a,b=np.asarray(world_edge)
    p,q=np.asarray(EVIDENCE[view]["eave"])
    world=b-a; edge=q-p
    _,_,_,r,u=_camera_basis(Camera(view,tuple(-10*f),(0,0,0),1))
    projected=np.array([world@r,-world@u])
    roll=np.arctan2(projected[1],projected[0])-np.arctan2(edge[1],edge[0])
    up=u*np.cos(roll)+r*np.sin(roll)
    _,_,_,r,u=_camera_basis(Camera(view,tuple(-10*f),(0,0,0),1,tuple(up)))
    ratio=np.linalg.norm(edge)/np.linalg.norm([world@r,world@u])
    mid=(p+q)/2
    reference=(a+b)/2
    target=reference-r*(mid[0]-raster[0]/2)/ratio+u*(mid[1]-raster[1]/2)/ratio
    return Camera(view,tuple(target-10*f),tuple(target),raster[1]/ratio,tuple(up))


def polygon(points,size):
    raster=np.zeros(size[::-1],np.uint8)
    cv2.fillPoly(raster,[np.asarray(points,np.int32)],1)
    return raster.astype(bool)


def profile_cameras():
    p1=anchored_camera("P1",(-.10,1,-.027),((0,0,.855),(1,0,.855)))
    yield "P1", 0, p1
    # Same alternative nuisance poses for every model, never re-fit after a
    # new shape wins. P3 has no verified ground line/absolute depth.
    for j,d in enumerate((.8,1.,1.2)):
        yield "P3", j, anchored_camera("P3",(1,.17,-.045),((0,d,.855),(0,0,.855)))


def proxy_scores(mesh, out, name):
    rows,details=[],{}
    for view,j,camera in profile_cameras():
        raster=EVIDENCE[view]
        w,h=raster["size"]
        ev=render_label_evidence(mesh,camera,width=w,height=h)
        frame,_=ev
        if not j or (view=="P3" and j==1):
            (out/f"{name}-{view}-{j}.png").write_bytes(frame.image_png)
        source=ORIGINAL_SHA[0 if view=="P1" else 2]
        masked={k:polygon(v,(w,h)) for k,v in raster.items() if k not in ("size","eave")}
        # Terrain or other neighboring context is never part of the silhouette.
        ids=tuple(p.object_id for p in frame.object_pixels if not p.object_id.startswith(("ground","terrain","grade")))
        # Prefix resolver is safe here: the removed text families do not share
        # a prefix with an included short group.
        silhouette=mask_from_labels(ev,ids)
        p=compare_view({k:masked[k] for k in ("visible","silhouette")},{"silhouette":silhouette},
            projection="proxy", partition="fit",view_id=f"{view}-{j}",
            alignment_id=f"fixed-unscaled-eave-{view}-{j}",photo_source_id=source)
        rows.extend(evidence_from_comparison(p))
        iou=p["metrics"]["silhouette"].get("iou")
        info={"silhouette_iou":iou,"scene_sha":frame.scene_sha256}
        if view=="P3":
            band=mask_from_labels(ev,("wood-deck","timber-deck","garden-deck","terrace-deck","deck:","deck_slab","deck-fascia"))
            rail=mask_from_labels(ev,("wood-rail","garden-rail","terrace-rail","rail:","guardrail"))
            if rail.any():
                y,x=np.nonzero(rail)
                rail=polygon(cv2.convexHull(np.float32(np.c_[x,y])).reshape(-1,2),(w,h))
            for key,mask in (("deck_fascia",band),("guardrail",rail)):
                rpt=compare_view({"visible":masked["visible"],"terrace":masked[key]},{"terrace":mask},
                    projection="proxy",partition="fit",view_id=f"{view}-{j}", photo_source_id=source,
                    alignment_id=f"fixed-unscaled-eave-{view}-{j}")
                m=rpt["metrics"]["terrace"]
                exists=any(o.object_id.startswith(("wood-deck","timber-deck","guardrail","wood-rail"))
                           for o in mesh)
                info[key+"_iou"]=m.get("iou") if exists else None
                rows.append({"metric":key,"component":"terrace","view_id":f"{view}-{j}",
                             "projection":"proxy","partition":"fit","loss":m.get("loss") if exists else None,
                             "reason":None if exists else "Component outside the scope of this shell",
                             "photo_source_id":source,"alignment_id":rpt["alignment_id"],
                             "evidence_id":rpt["photo_sha256"]})
        details[f"{view}-{j}"]=info
    for view,metric in (("P2","terrain_levels"),("P4","masonry_volume"),("P5","stair_direction")):
        rows.append({"metric":metric,"component":"building","view_id":view,"projection":"unknown",
                    "partition":"holdout","photo_source_id":ORIGINAL_SHA[int(view[1])-1],
                    "evidence_id":f"{view}-not_aligned","reason":"No established pose or homologous mask to score"})
    return details,inspect_architecture(rows)


def display_mesh(mesh,out,name):
    from scripts.benchmark_exterior_spatial import _write_obj
    w,h=(740,540)
    frames=render_views(mesh,STUDIO,width=w,height=h)
    result=inspect_views(mesh,STUDIO,frames,width=w,height=h)
    if not result["render_consistent"]:
        raise ValueError("Scene fingerprint changed between viewpoints")
    bounds_clipped=[]
    for f in frames:
        if any(min(p.bounds_px[:2])<=0 or p.bounds_px[2]>=w-1 or p.bounds_px[3]>=h-1
               for p in f.object_pixels if p.bounds_px):
            bounds_clipped.append(f.camera.view_id)
        (out/f"{name}-{f.camera.view_id}.png").write_bytes(f.image_png)
    _write_obj(out/f"{name}.obj",mesh)
    return {"scene_sha":result["scene_sha256"],"bounds_clipped":bounds_clipped,
            "frames":{f.camera.view_id:f.image_sha256 for f in frames}}


def display_board(out,names,labels,title,stem):
    width=660*len(names)
    im=Image.new("RGB",(width,1760),"#f5f6f8")
    draw=ImageDraw.Draw(im)
    heading=ImageFont.truetype("DejaVuSans.ttf",30)
    font=ImageFont.truetype("DejaVuSans.ttf",23)
    draw.text((24,12),title,font=heading,fill="#28323b")
    for col,name in enumerate(labels):
        draw.text((24+col*660,58),name,font=font,fill="#28323b")
    for ix,camera in enumerate(STUDIO):
        imgs=[Image.open(out/f"{n}-{camera.view_id}.png").convert("RGB") for n in names]
        bounds=np.concatenate([np.argwhere(np.any(np.asarray(a)!=PAD,axis=2)) for a in imgs])
        y0,x0=np.maximum(bounds.min(axis=0)-17,0)
        y1,x1=np.minimum(bounds.max(axis=0)+18,(540,740))
        for col,tile in enumerate(imgs):
            tile=tile.crop((x0,y0,x1,y1))
            tile.thumbnail((640,379))
            im.paste(tile,(col*660+(660-tile.width)//2,105+ix*410))
            draw.text((24+col*660,86+ix*410),camera.view_id,font=font,fill="#535c66")
    im.save(out/f"{stem}.webp",quality=89)


def component_audit(mesh, stair_arrival=None):
    from brickhouse.vision.architectural_components import ContactProbe, inspect_components
    def names(*prefix):
        return tuple(o.object_id for o in mesh if o.object_id.startswith(prefix))
    groups={"slab":names("timber-deck","wood-deck"),
            "rail":names("guardrail","wood-rail"),"post":names("timber-post","wood-support"),
            "landing":names("landing-deck","landing-slab"),
            "stair":tuple(o.object_id for o in mesh
                          if o.object_id.startswith(("stair-","symbolic-stair-"))
                          and "parapet" not in o.object_id),
            "portal":names("portal-","masonry-"),"terrain":names("terrain-"),
            "stack":names("candidate-stack-front-left"),"roof":names("roof-slope","roof:")}
    def extremity(group,high):
        selection=[np.asarray(o.triangles).reshape(-1,3)
                   for o in mesh if o.object_id in groups[group]]
        if not selection:
            return ()
        xyz=np.concatenate(selection)
        z=xyz[:,2].max() if high else xyz[:,2].min()
        return (tuple(xyz[np.isclose(xyz[:,2],z,atol=1e-8)].mean(axis=0)),)
    center=() if stair_arrival is None else (tuple(stair_arrival),)
    terminal_edge=()
    if center:
        # Match the actual pair of terminal vertices around the declared
        # arrival. Averaging all the highest tread vertices samples its
        # middle, not the joint. Check the two edges independently of center.
        top=[np.asarray(o.triangles).reshape(-1,3) for o in mesh if o.object_id=="stair-upper"]
        if top:
            from itertools import combinations
            xyz=np.concatenate(top)
            xyz=np.unique(xyz[np.isclose(xyz[:,2],center[0][2],atol=1e-9)],axis=0)
            for a,b in combinations(xyz,2):
                if np.linalg.norm((a+b)/2-center[0])<1e-8 and np.linalg.norm(a-b)>1e-8:
                    terminal_edge=(tuple(a),tuple(b))
                    break
    probes=(ContactProbe("post_top_to_slab","post","slab",extremity("post",True),max_gap_m=.007),
            ContactProbe("post_foot_to_local_ground","post","terrain",extremity("post",False),max_gap_m=.009),
            ContactProbe("arrival_center_to_landing","stair","landing",center,max_gap_m=.010),
            ContactProbe("arrival_outer_edges_to_landing","stair","landing",terminal_edge,max_gap_m=.010),
            ContactProbe("stack_foot_to_roof","stack","roof",extremity("stack",False),max_gap_m=.033))
    data=inspect_components(mesh,groups,axes={"slab":(0,1),"rail":(0,1)},contacts=probes)
    def normalized(obj):
        if isinstance(obj,dict):
            def key(k):
                return (k[:-3]+"_front_width_units_squared" if k.endswith("_m2") else
                        k[:-2]+"_front_width_units" if k.endswith("_m") else k)
            return {key(k):normalized(v) for k,v in obj.items()}
        if isinstance(obj,list):
            return [normalized(v) for v in obj]
        return obj
    return {"unit":FRONT_WIDTH_FRAME,"geometric_checks_only":True,**normalized(data)}


def compare_frozen(file,out):
    content=file.read_bytes()
    report=json.loads(content)
    candidates=frozen_meshsets(report)
    alternatives={**candidates,"ancien":legacy_comparator()}
    displays={n:display_mesh(mesh,out,n) for n,mesh in alternatives.items()}
    raw,inspections={},{}
    for name,mesh in alternatives.items():
        raw[name],inspections[name]=proxy_scores(mesh,out,name)
    decisions={n:compare_architecture(inspections["ancien"],v)
               for n,v in inspections.items() if n!="ancien"}
    display_board(out,("ancien","visual","constructive"),
          ("Maquette précédente","Variante visuelle","Variante constructive"),
          "BOLDÜNGO : repartir des photographies", "maison-variantes-independantes")
    geo=report["chosen_geometry_display_only"]
    names=("ancien",geo,"hybrid-depth") if "hybrid-depth" in candidates else ("ancien",geo,"constructive")
    display_board(out,names,("Maquette précédente","Enveloppe géométrique",
                             "Transfert de profondeur" if names[-1]=="hybrid-depth" else "Constructive (repère)"),
          "BOLDÜNGO : comparer les grands volumes", "maison-grands-volumes")
    from scripts.reconstruct_photo_hull import _left_window_check
    geometry=report["methods"]["geometry"]
    old_p5=_left_window_check((.055,.09,.185,.32),fit_photos=())
    p5={"previous_witness":old_p5,"fresh_P3_only":geometry["holdout"],
        "fresh_P3_P4_compromise":geometry["holdout_oblique_compromise"],
        "scope":"Window center in P5 under five approximate rectangular frames; no metric or whole-scene promotion."}
    arrivals={n:report["methods"][n]["geometry"]["stair"]["flight_points"][-1]
              for n in ("visual","constructive")}
    if "hybrid-depth" in candidates:
        x,y,z=arrivals["constructive"]
        arrivals["hybrid-depth"]=(x,y*report["methods"]["hybrid"]["depth_ratio"],z)
    return {"frozen_sha256":hashlib.sha256(content).hexdigest(),"P5_window_challenge":p5,
            "compare_only_to_legacy":"ee4c4b3 / 02-open-mouth / uniform front-width rescale",
            "canonical_scene_changed":False,"owner_dimensions_used":0,"metrics_proxy_only":True,
            "renders":displays,"scores":raw, "decisions":decisions,
            "model_component_checks":{n:component_audit(m,arrivals.get(n)) for n,m in alternatives.items()},
            "inspect_diagnostic":inspections,
            "provenance":"Front eave and three provisional side extent references are fixed across all candidates. "
            "Unaligned photographs are not scored. A common raster does not mean calibrated projection."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    b=sub.add_parser("build")
    b.add_argument("--photos",type=Path,default=PHOTOS)
    b.add_argument("--output",type=Path,required=True)
    c=sub.add_parser("compare")
    c.add_argument("--frozen",type=Path,required=True)
    c.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    if args.action=="build":
        freeze(args.output,args.photos)
    else:
        write_json(args.output/"comparison.json",compare_frozen(args.frozen,args.output))


if __name__=="__main__":
    main()
