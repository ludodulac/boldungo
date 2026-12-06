"""Reconstruct a coarse envelope with no owner dimensions; score in a separate process.

python -m scripts.benchmark_blind_house build --output /tmp/house-blind
python -m scripts.benchmark_blind_house score --blind /tmp/house-blind/blind.json --output /tmp/house-assisted
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
from math import atan,degrees
from pathlib import Path
from statistics import median

import numpy as np

from brickhouse.photo_scene_v2_render import diagnostic_mesh, _box, _quad
from brickhouse.render_inspection import Camera, MeshObject, inspect_views, render_views
from brickhouse.scene import (
    OpeningPriorQuery, PhotoGeometryAnnotation, PhotoScaleCueBinding, PlanarPhotoRectification,
    build_visual_scale_cues_from_photo_geometry, estimate_architectural_scale,
    france_residential_opening_priors_v01, rectified_plane_reference_annotation,
    rectify_photo_geometry_annotation,
)
from brickhouse.scene.photo_rectification import _homography
from brickhouse.scene.photo_investigation import CUE_GATES,Interval,rectangle_aspect,next_reference_search
from brickhouse.survey import ArchitecturalSurvey
from brickhouse.vision.structural_landmarks import detect_dark_apertures
from brickhouse.scene.exterior_spatial_hypotheses import _beam
from scripts.benchmark_real_landmarks import BENCH, proposals
from scripts.benchmark_exterior_spatial import _write_obj
from scripts.investigate_street_photo import run as investigate_street


# P3 reviewed on a 700x315 review image (not world coordinates). The visible
# left owner boundary is adjacent to another property; no depth plane verified.
SIDE_P3 = {"roof_span_px":(242,484), "window_span_px":(258,290),
           "edge_tolerance_px":(6,3), "near_frontal_assumption":True,
           "window_leaf_count":None}
ROOF_P1 = {"eaves_px":((15,263),(314,242)), "ridge_px":(156,220), "raster_wh":(342,760)}
# The approximate camera settings are frozen for each model, not matched to photos.
CAMERAS=(
    Camera("facade",(4.2,-28,4.7),(4.2,4,3.8),13,focal_px=910),
    Camera("terrasse",(-21,13,6.9),(3,4,3.5),13,focal_px=890),
    Camera("rue",(21,-20,6.9),(3,4,3.8),13,focal_px=870),
    Camera("arriere",(-17,23,7),(3,4,3.6),13,focal_px=850),
)
JSON_INPUTS=("manifest.json","accepted-survey-v0.1.json","front-width-scale-evidence.json","front-height-scale-evidence.json")


def read_blind(directory):
    data={name:json.loads((directory/name).read_text()) for name in JSON_INPUTS}
    imgs={}
    for photo in data["manifest.json"]["photos"]:
        i=photo["photo_index"]
        name=photo["path"]
        if name!=f"{i:02d}-original.jpg":
            raise ValueError("Unexpected photograph path")
        f=directory/name
        if hashlib.sha256(f.read_bytes()).hexdigest()!=photo["sha256"]:
            raise ValueError("Photograph SHA changed")
        imgs[i]=f
    if set(imgs)!=set(range(1,6)):
        raise ValueError("Expected five photographs.")
    if data["accepted-survey-v0.1.json"]["known_measurements"] or data["manifest.json"].get("known_front_width_m") is not None:
        raise ValueError("Blind input contains known measurements.")
    return data, imgs


def estimate_openings(data, *, unknown_leaves=False):
    survey=ArchitecturalSurvey.model_validate(data["accepted-survey-v0.1.json"])
    width=data["front-width-scale-evidence.json"]
    rect=PlanarPhotoRectification.model_validate(width["rectification"])
    ann={a.id:rectify_photo_geometry_annotation(rect,a)
         for a in map(PhotoGeometryAnnotation.model_validate,width["annotations"])}
    ref=rectified_plane_reference_annotation(rect,annotation_id="blind-wall-frame",
          observation_id="building-boundary-1",statement="Reviewed front wall rectangle.")
    result={}
    for axis,sidecar in (("width",width),("height",data["front-height-scale-evidence.json"])):
        priors,binding={},[]
        for s in sidecar["cue_specs"]:
            query=OpeningPriorQuery(semantic_type=s["semantic_type"],
                                    leaf_count=None if unknown_leaves else s["leaf_count"])
            prior=next(p for p in france_residential_opening_priors_v01(query) if p.dimension==axis)
            priors[prior.id]=prior
            f=ann[s["annotation_id"]]
            binding.append(PhotoScaleCueBinding(id=f.id+":"+axis,feature_annotation_id=f.id,
                reference_annotation_id=ref.id,axis=axis,cue_family=s["cue_family"],prior_id=prior.id,
                reference_extent_coverage="full_target_extent",target_extent_id="volume_main."+axis))
        cues=build_visual_scale_cues_from_photo_geometry(survey,[*ann.values(),ref],binding)
        make=lambda c:estimate_architectural_scale(c,list(priors.values()),minimum_independent_families=2)
        est=make(cues)
        result[axis]={"estimate":est.model_dump(mode="json"),
            "leave_one_family_out":{f:make([c for c in cues if c.cue_family!=f]).model_dump(mode="json")
                                    for f in sorted({c.cue_family for c in cues})}}
    return result,rect,ann


def _interval(r):
    r=r["estimate"]
    return Interval(r["min_m"],r["value_m"],r["max_m"])


def _rectify_unbounded(rect,p):
    h=np.array(_homography(rect)).reshape((3,3))
    v=h@np.array([*p,1.])
    if abs(v[2])<1e-10:
        raise ValueError("Point on horizon")
    return v[:2]/v[2]


def roof_fraction(rect):
    wh=np.array(ROOF_P1["raster_wh"])
    e=[_rectify_unbounded(rect,np.array(p)/wh) for p in ROOF_P1["eaves_px"]]
    ridge=_rectify_unbounded(rect,np.array(ROOF_P1["ridge_px"])/wh)
    rises=[float(x[1]-ridge[1]) for x in e]
    if min(rises)<=0 or (max(rises)-min(rises))>.14:
        return .12, rises, "symbolic_low_gable"
    return median(rises),rises,"rough_front_profile_not_a_pitch_measurement"


def side_depth():
    edge0,edge1=SIDE_P3["roof_span_px"]
    x0,x1=SIDE_P3["window_span_px"]
    e,w=SIDE_P3["edge_tolerance_px"]
    fraction=Interval((x1-x0-2*w)/(edge1-edge0+2*e),(x1-x0)/(edge1-edge0),(x1-x0+2*w)/(edge1-edge0-2*e))
    p=next(p for p in france_residential_opening_priors_v01(OpeningPriorQuery(semantic_type="window")) if p.dimension=="width")
    return Interval(p.min_m,p.center_m,p.max_m).divided_by(fraction),fraction,p.id


def model(wall,regions,annex=False,rail=False,*,annex_variant=None):
    """Build only colour-coded volumes; omit unobserved metrics and furnishings."""
    w,d,h,r=map(wall.__getitem__,("width","depth","height","rise_fraction"))
    side=lambda side,ops:{"side":side,"facade_id":side,"openings":ops}
    open_rows=[]
    for i,(x0,y0,x1,y1) in enumerate(regions):
        open_rows.append({"opening_id":f"front-proxy-{i}","level_id":"main","type":"UNKNOWN",
             "x_m":x0*w,"width_m":(x1-x0)*w,"height_m":(y1-y0)*h,"sill_above_floor_m":(1-y1)*h})
    side_photo=({"opening_id":"upper-side-proxy","level_id":"main","type":"WINDOW",
                "x_m":d*.055,"width_m":d*.13,"height_m":h*.23,"sill_above_floor_m":h*.68},) if annex else ()
    scene={"building":{"footprint":{"width_m":w,"depth_m":d},
             "levels":[{"level_id":"main","floor_z_m":0,"height_m":h}],
             "roof":{"type":"GABLE","ridge_direction":"Y","pitch_deg":degrees(atan(2*h*r/w)),"overhang_m":0.}},
           "facades":[side("FRONT",open_rows),side("LEFT",list(side_photo)),side("RIGHT",[]),side("BACK",[])]}
    parts,omitted=diagnostic_mesh(scene)
    if not parts:
        raise ValueError(f"No coarse scene: {omitted}")
    mesh=[MeshObject(p.object_id,p.triangles,(103,115,126) if p.object_id.startswith("roof:") else (229,223,202))
          for p in parts]
    for o in open_rows:
        x,z=o["x_m"],o["sill_above_floor_m"]; b,t=o["width_m"],o["height_m"]
        rgba=(73,88,102)
        mesh.append(MeshObject("display-"+o["opening_id"],
                    _quad((x,.01,z),(x+b,.01,z),(x+b,.01,z+t),(x,.01,z+t)),rgba))
    if annex:
        mesh.append(MeshObject("upper-side-marker",_quad((.01,d*.815,h*.68),(.01,d*.945,h*.68),
                  (.01,d*.945,h*.91),(.01,d*.815,h*.91)),(73,88,102)))
        # Priors for placeholder thickness and clearance, scaling with facade
        # rather than transferring any canonical house coordinate.
        variant = annex_variant or {}
        x0=-variant.get("outreach", .27)*h; walk=h*.36
        timber=h*variant.get("deck_height", .33); tail=d*.84; end=d*1.04
        start = d*variant.get("start", .045)
        def block(key,coords,color):
            mesh.append(MeshObject(key,_box(*coords),color))
        block("wood-deck",(x0,0,start,tail,timber-.018*h,timber),(156,108,63))
        # P3 distinguishes a single clearly visible post with diagonal braces.
        # It is one symbolic location, not a count of the real supports.
        x=x0+h*.03; y=d*.37
        mesh.append(MeshObject("wood-support-visible-proxy",_beam((x,y,0),(x,y,timber-.018*h),h*.018),(148,97,51)))
        if rail:
            beam_z=timber-.018*h
            for i,dy in enumerate((-d*.10,d*.10)):
                mesh.append(MeshObject("wood-brace-proxy-"+str(i),
                    _beam((x,y,beam_z-h*.10),(x,y+dy,beam_z),h*.013),(148,97,51)))
            rail_z=timber+h*variant.get("rail_height", .14)
            mesh.append(MeshObject("wood-rail-visible-proxy",_beam((x0,(d*.05 if not annex_variant else start),rail_z),(x0,tail,rail_z),h*.013),(151,98,57)))
            if variant.get("return_rail"):
                mesh.append(MeshObject("wood-rail-return",_beam((x0,start,rail_z),(0,start,rail_z),h*.013),(151,98,57)))
                for i,p in enumerate(np.linspace(x0,0,9)[1:]):
                    mesh.append(MeshObject("wood-rail-return-upright-"+str(i),
                        _beam((p,start,timber),(p,start,rail_z),h*.006),(151,98,57)))
            for i,p in enumerate(np.linspace((d*.05 if not annex_variant else start),tail,variant.get("balusters",7))):
                mesh.append(MeshObject("wood-rail-symbolic-upright-"+str(i),
                    _beam((x0,p,timber),(x0,p,rail_z),h*(.006 if variant else .008)),(151,98,57)))
        block("landing-slab",(x0,0,tail,end,walk-h*.027,walk),(210,201,181))
        block("landing-outer-return",(x0,x0+h*.022,tail,end,0,walk-h*.027),(212,205,185))
        block("landing-parapet",(x0,x0+h*.022,tail,end,walk,walk+h*.11),(220,211,186))
        # Two ramp-like symbolic route envelopes show topology only (no tread or inaccessible threshold invented).
        points=((-h*.42,d*1.28,0),(-h*.17,d*1.28,h*.16),(-h*.17,end,walk))
        for j,(a,b) in enumerate(zip(points,points[1:])):
            ox,oy=(0.,h*.057) if j==0 else (h*.057,0.)
            mesh.append(MeshObject("symbolic-stair-run-"+str(j),
                _quad((a[0]-ox,a[1]-oy,a[2]),(b[0]-ox,b[1]-oy,b[2]),
                      (b[0]+ox,b[1]+oy,b[2]),(a[0]+ox,a[1]+oy,a[2])),(184,173,149)))
            if variant.get("stair_parapets") and j == 0:
                # The photo supports sloped side walls but not a tread count.
                # Thin closed prisms flank rather than overlap the route.
                for side in (-1, 1):
                    thickness, height = .021*h, .125*h
                    yy = a[1] + side * oy
                    far = yy + side * thickness
                    l=(a[0],yy,a[2]); r=(b[0],yy,b[2])
                    ll=(a[0],far,a[2]); rr=(b[0],far,b[2])
                    up=lambda p:(p[0],p[1],p[2]+height)
                    tris=(_quad(l,r,up(r),up(l))+_quad(ll,rr,up(rr),up(ll))
                          +_quad(l,ll,up(ll),up(l))+_quad(r,rr,up(rr),up(r))
                          +_quad(up(l),up(ll),up(rr),up(r))+_quad(l,ll,rr,r))
                    mesh.append(MeshObject("stair-parapet-proxy-"+str(side),tris,(216,210,194)))
    return tuple(mesh),omitted


def regions_for(ann):
    return [(v.region.x0,v.region.y0,v.region.x1,v.region.y1) for v in ann.values()]


def render(name,wall,regions,annex,output,*,rail=False):
    geom,omitted=model(wall,regions,annex,rail)
    frames=render_views(geom,CAMERAS,width=680,height=470)
    check=inspect_views(geom,CAMERAS,frames,width=680,height=470)
    if not check["render_consistent"]:
        raise ValueError("Inconsistent views")
    if any(x[0]<=0 or x[1]<=0 or x[2]>=f.width-1 or x[3]>=f.height-1 for f in frames
           for p in f.object_pixels if (x:=p.bounds_px)):
        raise ValueError("Camera clips building")
    if output:
        for f in frames:
            (output/f"{name}-{f.camera.view_id}.png").write_bytes(f.image_png)
        _write_obj(output/f"{name}.obj",geom)
    visible_ids = {p.object_id for f in frames for p in f.object_pixels if p.visible_pixels}
    def any_visible(prefix):
        return any(x.startswith(prefix) for x in visible_ids)
    # Independent from rendering generation success. These checks audit what
    # readers actually see; they do not prove dimensional photo matches.
    coverage = {
        "gable_visible": any_visible("gable:"),
        "front_opening_markers_visible": any_visible("display-front-proxy"),
        "wood_deck_visible": "wood-deck" in visible_ids,
        "wood_support_visible": any_visible("wood-support"),
        "wood_rail_visible": any_visible("wood-rail"),
        "wood_brace_visible": any_visible("wood-brace"),
        "masonry_landing_visible": "landing-slab" in visible_ids,
        "stair_route_visible": any_visible("symbolic-stair-run"),
    }
    return {"wall":wall,"omissions":omitted,"review_visibility":coverage,
            "scene_sha256":check["scene_sha256"],"views":{f.camera.view_id:f.image_sha256 for f in frames},
            "visible_parts":{f.camera.view_id:len([p for p in f.object_pixels if p.visible_pixels]) for f in frames}}


def build(directory=BENCH,output=None):
    import cv2

    data,paths=read_blind(directory)
    source,rect,ann=estimate_openings(data)
    unknown,_,_=estimate_openings(data,unknown_leaves=True)
    by_image={i:cv2.imread(str(path),cv2.IMREAD_GRAYSCALE) for i,path in paths.items()}
    detections={i:len(detect_dark_apertures(im)) for i,im in by_image.items()}
    grid=proposals(by_image[1],rect)
    image_size=np.array(by_image[1].shape[::-1])
    q=rect.source_quad
    points=np.array([[p.x,p.y] for p in (q.top_left,q.top_right,q.bottom_right,q.bottom_left)])*image_size
    aspect,conditioning=rectangle_aspect(points,image_size,(650,850,1050,1300,1550,1800,2200),corner_px=5.)
    if aspect is None:
        raise ValueError("Front wall quadrilateral does not support metric aspect")
    h,w=_interval(source["height"]),_interval(source["width"])
    depth,feature_ratio,depth_prior=side_depth()
    rise,both,roof_status=roof_fraction(rect)
    refined=h.times(aspect)
    street=investigate_street(directory)
    regs=regions_for(ann)
    before={"width":w.center,"height":h.center,"depth":depth.center,"rise_fraction":rise}
    after={**before,"width":refined.center}
    # Rank by the geometry cue independently of owner dimension; test fit
    # consistency against reviewed P1 rectangle, not generalization/accuracy.
    region_delta=[]
    if grid:
        for item,rr in zip(grid,regs[:4],strict=True):
            region_delta.append(abs(float(item["center"][0])-(rr[0]+rr[2])/2))
    cues={
        "street":street,
        "aperture_counts_local":detections,
        "front_grid_visual_cross_check_abs_x":region_delta,
        "observations":[
            {"photos":[1],"elements":["fenêtres","porte vitrée","pignon","bande de peinture"],"status":"visual_review+local_proposals"},
            {"photos":[2],"elements":["poteau","trottoir","rue","gouttière","bande latérale","fenêtre"],"status":"mixed_identity"},
            {"photos":[3],"elements":["terrasse","poteaux bois","fenêtre","bâtiment adjacent"],"status":"reviewed_pixels"},
            {"photos":[4,5],"elements":["palier","vide","parapets","escalier","raccord de terrasse"],"status":"rough_layout_only"},
        ],
        "scale_gates":[g.check({"host_identity":g.family=="opening","both_ends_visible":g.family=="opening",
                   "dimension_type_compatible":False,"same_metric_plane":g.family=="opening"})
                   for g in CUE_GATES],
        "references":{
            "openings":["https://www.wibaie.fr/nos-conseils/dimensions-standard-des-baies-et-fenetres",
                        "https://www.prefal.fr/quelle-est-la-dimension-dune-fenetre-standard/"],
            "pole":["https://www.enedis.fr/media/4053/download#page=27"],
            "roof":["https://www.vmzinc.com/fr-fr/support-et-service/principes-de-base/criteres-de-pente"],
            "curbs":["https://app-nc.cerema.fr/accessibilite_standard_cnig_profils_usagers/"],
        },
    }
    whole=render("03-whole",after,regs,True,output)
    # P3 review saw a rail and knee bracing; their absence in the actual
    # projected mesh warrants adding proxies, irrespective of dimensional fit.
    expected={"wood_rail_visible","wood_brace_visible"}
    missing=sorted(k for k in expected if not whole["review_visibility"][k])
    reviewed=render("04-reviewed",after,regs,True,output,rail=bool(missing))
    cues["next_reference_search"]=next_reference_search(cues["scale_gates"],country_context="FR")
    return {
        "mode":"no_owner_dimensions","blind_inputs":JSON_INPUTS+tuple(x.name for x in paths.values()),
        "owner_measurements_used":0,"photo_sha256":[p["sha256"] for p in data["manifest.json"]["photos"]],
        "prior_estimates":source,"unknown_leaf_sensitivity":unknown,
        "aspect":{"interval":asdict(aspect),"assumptions":conditioning},
        "depth":{"interval":asdict(depth),"photo3_window_fraction":asdict(feature_ratio),"prior":depth_prior,
                 "status":"low_certainty_display_only","review":SIDE_P3},
        "roof":{"front_rise_wall_fraction":rise,"individual_proxies":both,"status":roof_status},
        "cycles":{
            "initial":render("01-bare",before,[],False,output),
            "revised":render("02-shell",after,regs,False,output),
            "whole":whole,
            "reviewed":reviewed,
        },
        "aspect_fit_residual":{"before":abs(before["width"]/before["height"]-aspect.center),
                               "after":abs(after["width"]/after["height"]-aspect.center),
                               "status":"training_criterion_not_independent"},
        "revised_width":asdict(refined),"front_regions":regs,"survey_promoted":False,
        "visible_detail_loop":{"initial_missing":missing,
                               "remaining_missing":sorted(k for k in expected if not reviewed["review_visibility"][k]),
                               "provenance":"photo3 review, not metric or automatically classified"},
        "investigation":cues,
        "review":[
            {"trigger":"Width and height estimated from different prior families",
             "change":"Test combined front ratio with an orthogonality gate on the visible wall.",
             "open":"Focal length and oblique eaves remain uncertain."},
            {"trigger":"Bare mass omits openings, lateral structures and access",
             "change":"Fit front openings in the reviewed normalized plane. Lay out coarse exterior from P3–5.",
             "open":"Stair tread counts, annex dimensions, neighboring ownership and metric depth unresolved."},
            {"trigger":"Photograph P3 shows rail and braces; the initial rendered deck lacks both",
             "change":"Add simple rail and knee-brace proxies; re-render and measure their visibility.",
             "open":"Actual sections, rail heights and fixings remain unknown."},
            {"trigger":"Curbs and pole show strong projective changes, with photo-side band weak",
             "change":"Keep terrain and service pole out of metric reconstruction.",
             "open":"Find same grade datum across two photos, identify pole class and its 3D plane."},
        ],
    }


def score(blind_bytes,owner_width,output=None):
    data=json.loads(blind_bytes)
    if (data.get("mode")!="no_owner_dimensions" or data.get("owner_measurements_used")!=0
            or not np.isfinite(owner_width) or owner_width<=0):
        raise ValueError("Expected a frozen blind estimate and a positive reference")
    wall=deepcopy(data["cycles"]["whole"]["wall"])
    initial=data["cycles"]["initial"]["wall"]["width"]
    revised=wall["width"]
    ruler=abs(initial-owner_width),abs(revised-owner_width)
    wall["width"]=owner_width  # explicit assisted-only variant
    lo,hi=(data["revised_width"][k] for k in ("low","high"))
    return {"mode":"post_hoc_assisted","blind_report_sha256":hashlib.sha256(blind_bytes).hexdigest(),
            "width_owner_m":owner_width,"width_only_is_known":True,
            "blind_error_m":{"before":ruler[0],"after":ruler[1]},
            "blind_error_percent_of_reference":{"before":ruler[0]/owner_width*100,"after":ruler[1]/owner_width*100},
            "revised_interval_covers_width":lo<=owner_width<=hi,
            "assisted":render("05-assisted",wall,data["front_regions"],True,output,rail=True),
            "not_a_validation_of_assisted_height_depth_or_roof":True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="mode",required=True)
    modes.add_parser("build").add_argument("--output",type=Path,required=True)
    s=modes.add_parser("score")
    s.add_argument("--blind",type=Path,required=True)
    s.add_argument("--output",type=Path,required=True)
    opt=parser.parse_args()
    opt.output.mkdir(parents=True,exist_ok=False)
    if opt.mode=="build":
        rep=build(output=opt.output)
        name="blind.json"
    else:
        reference=json.loads((BENCH/"scene-v2-test/manifest.json").read_text())
        width=next(d["value_m"] for d in reference["reference_dimensions"] if d["what"]=="front_facade_width")
        rep=score(opt.blind.read_bytes(),width,output=opt.output)
        name="assisted.json"
    (opt.output/name).write_text(json.dumps(rep,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(opt.output/name)

if __name__=="__main__":
    main()
