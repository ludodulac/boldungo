"""Independent, scale-free plane-sweep envelope from five original photographs.

Plane masks here are reviewed polygons (not photos segmented automatically).
The 3-D intersection of their extrusions is an envelope, not an installed
building. Supposedly horizontal foot lines can be displaced by the actual grade.
This method never reads a prior scene, metric survey or owner's dimensions.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict
from pathlib import Path
from statistics import median

import cv2
import numpy as np

from brickhouse.photo_scene_v2_render import _quad
from brickhouse.render_inspection import MeshObject
from brickhouse.scene.photo_investigation import rectangle_aspect


ORIGINAL_SHA = (
    "81f064aa642f3e51c284473583e9c48016535177510b2cddde8f60676f87fa07",
    "490a9058e9de9b689860256e4b9bb22f16111256106cc48fd90612c5ae3c6ec3",
    "4b53ec191f74a9c9b4c29a960eb15af60c3ad3337e8c8b19b2bab8ffe797e0dc",
    "ca8488a165ecbd687c4c2c6b42b989e57becca0c2684c01b2dd6b6bcc9c02733",
    "690b83c1af13f7a68a31e5a30a1d14d9967c565c647661743ac8d46732874093",
)
SIZE = {1:(342,760),2:(342,760),3:(700,315),4:(342,760),5:(342,760)}
# Positions in review thumbnails, not metric coordinates. Clockwise eave
# left/right, then supposed wall base right/left. P2 near eave is cropped;
# P3/P4/P5 foot lines are hypotheses because the terrace, plants or steps
# hide the wall-ground joint. P4 is used only to corroborate opening identity.
IMAGE_TIES = {
    1:((13,263),(314,239),(312,527),(6,511)),
    2:((51,-10),(293,211),(304,519),(45,606)),
    3:((241,40),(484,29),(483,272),(238,272)),
    4:((58,45),(265,231),(264,504),(37,407)),
    5:((151,158),(283,275),(282,542),(136,418)),
}
FRONT_RIDGE = (157,216)
OPENINGS = {
    1:(
        ((70,274),(112,272),(112,325),(68,327)),
        ((212,260),(259,255),(259,315),(209,320)),
        ((64,359),(106,357),(105,406),(61,407)),
        ((210,360),(256,359),(256,410),(207,411)),
        ((76,459),(99,459),(98,499),(73,499)),
        ((203,451),(259,452),(259,527),(202,524)),
    ),
    2:(
        ((233,186),(260,208),(259,280),(233,270)),
        ((248,466),(276,470),(276,516),(248,524)),
    ),
    3:(
        ((261,53),(290,51),(289,101),(260,103)),
        # Lower dark rectangles are depth unresolved; the geometry path
        # deliberately models only the observable upper portions.
        ((261,135),(286,134),(286,149),(261,149)),
        ((396,132),(438,131),(438,149),(396,149)),
    ),
    4:(((79,106),(125,142),(119,231),(73,209)),),
    5:(((168,210),(192,231),(190,291),(166,282)),),
}


def _verify(paths):
    if set(paths) != set(range(1,6)):
        raise ValueError("Provide the original photos numbered 1–5")
    for number, expected in enumerate(ORIGINAL_SHA,1):
        p = Path(paths[number])
        if hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Original photo {number} does not match the pinned SHA-256")


def rectification_of(corners):
    return cv2.getPerspectiveTransform(np.float32(corners), np.float32(((0,0),(1,0),(1,1),(0,1))))


def _warp(points, h):
    vector = np.column_stack((points, np.ones(len(points))))@h.T
    if np.min(np.abs(vector[:,2])) < 1e-10:
        raise ValueError("Annotation touches projective horizon")
    return vector[:,:2]/vector[:,2,None]


def _rect_box(poly, h):
    values = np.clip(_warp(poly,h), .015, .995)
    u,v = values.min(0); U,V = values.max(0)
    if U-u < .005 or V-v < .005:
        raise ValueError("Reviewed opening collapsed in the proxy plane")
    return (float(u),float(v),float(U),float(V))


def _variants(number):
    base = np.array(IMAGE_TIES[number],dtype=float)
    # Alter the hidden wall/ground points together or independently to
    # challenge the assumed level plane, rather than locking a measurement.
    for dl,dr in ((0,0),(-18,-18),(18,18),(-10,14),(12,-12)):
        a=base.copy()
        a[3,1]+=dl
        a[2,1]+=dr
        yield a


def _fit_interval(number):
    values = []
    detail=[]
    for q in _variants(number):
        span=max(SIZE[number])
        result, condition = rectangle_aspect(q, SIZE[number],
                   tuple(span*r for r in (.45,.62,.80,1.,1.22,1.52,1.88)),corner_px=6)
        interval = asdict(result) if result else None
        detail.append({"corners":q.tolist(),"interval":interval,"conditioning":condition})
        if interval:
            values.append(interval)
    if not values:
        return None,detail
    return {"low":min(v["low"] for v in values),"center":median(v["center"] for v in values),
            "high":max(v["high"] for v in values)},detail


def _window_prediction_report(fit_boxes, holdout_frame, holdout_window):
    h = rectification_of(holdout_frame)
    u0,v0,u1,v1=fit_boxes
    inv=np.linalg.inv(h)
    estimated=_warp(np.array(((u0,v0),(u1,v0),(u1,v1),(u0,v1))),inv)
    actual=_warp(holdout_window,h)
    actual_center=actual.mean(0)
    expected_center=np.array(((u0+u1)/2,(v0+v1)/2))
    bounds=np.array(holdout_window,float)
    return {
        "center_error_normalized_wall":float(np.linalg.norm(expected_center-actual_center)),
        "center_error_thumbnail_px":float(np.linalg.norm(estimated.mean(0)-bounds.mean(0))),
        "observed_center_wall_uv":actual_center.tolist(),
        "predicted_center_wall_uv":expected_center.tolist(),
    }


def _left_window_check(fit_window, *, fit_photos=(3,)):
    runs = [_window_prediction_report(fit_window, proxy, OPENINGS[5][0]) for proxy in _variants(5)]
    return {"photo":5,"shape_codes_used_in_fit":False,
            "fit_photos_for_window":list(fit_photos),
            "reason":"The unseen feet only provide alternative rectangular camera proxies; no calibrated holdout.",
            "runs":runs,
            "median_center_error_normalized_wall":median(x["center_error_normalized_wall"] for x in runs),
            "median_center_error_thumbnail_px":median(x["center_error_thumbnail_px"] for x in runs),
            "counts_for_metric_validation":False}


def _colored_plane(plane, name, boxes, color=(229,223,203)):
    """Cut each observed box out of its host wall; no overlay z-fighting.

    plane(u,v,recess) uses normalized cell axes and inward recess. Cut-outs
    are filled only with a dark proxy, not asserted to be glazing or a door.
    """
    ux=sorted({0.,1.,*(u for box in boxes for u in (box[0],box[2]))})
    vy=sorted({0.,1.,*(v for box in boxes for v in (box[1],box[3]))})
    def panel(u,v,U,V,recess=0.):
        return _quad(plane(u,v,recess),plane(U,v,recess),
                     plane(U,V,recess),plane(u,V,recess))
    faces=()
    for u,U in zip(ux,ux[1:]):
        for v,V in zip(vy,vy[1:]):
            if any(a<(u+U)/2<b and c<(v+V)/2<d for a,c,b,d in boxes):
                continue
            faces += panel(u,v,U,V)
    out=[MeshObject(f"walls:{name}",faces,color)]
    for i,(u,v,U,V) in enumerate(boxes):
        room=.007
        outer=(plane(u,v,0),plane(U,v,0),plane(U,V,0),plane(u,V,0))
        inner=(plane(u,v,room),plane(U,v,room),plane(U,V,room),plane(u,V,room))
        jambs=()
        for pos in range(4):
            following=(pos+1)%4
            jambs += _quad(outer[pos],outer[following],inner[following],inner[pos])
        out.append(MeshObject(f"opening:{name}:{i}",panel(u,v,U,V,room)+jambs,(70,84,94)))
    return tuple(out)


def shell(width, depth, height, ridge_x, rise, *, front_boxes=(), right_boxes=(), left_boxes=()):
    """Intersect the frontal gable polygon with a side-profile interval.

    Front shape is extruded up to the lateral-view-derived depth; occluded rear
    section is closed symmetrically and flagged only as an envelope. The
    triangle geometry therefore rebuilds from normalized evidence even if
    dimensions change, independent of the last candidate mesh.
    """
    if min(width,depth,height,rise)<=0 or not 0<ridge_x<width:
        raise ValueError("Non-degenerate silhouette and positive envelope required")
    de,he = depth,height
    w=width
    front = _colored_plane(lambda u,v,r:(u*w,r,(1-v)*he),"front",front_boxes)
    back = _colored_plane(lambda u,v,r:((1-u)*w,de-r,(1-v)*he),"rear",())
    right = _colored_plane(lambda u,v,r:(w-r,u*de,(1-v)*he),"right",right_boxes)
    left = _colored_plane(lambda u,v,r:(r,(1-u)*de,(1-v)*he),"left",left_boxes)
    z=height+rise
    return (
        *front,*back,*right,*left,
        MeshObject("gable:front",(((0,0,he),(w,0,he),(ridge_x,0,z)),),(229,223,203)),
        MeshObject("gable:rear",(((0,de,he),(ridge_x,de,z),(w,de,he)),),(229,223,203)),
        MeshObject("roof:left",_quad((0,0,he),(0,de,he),(ridge_x,de,z),(ridge_x,0,z)),(98,109,120)),
        MeshObject("roof:right",_quad((w,0,he),(ridge_x,0,z),(ridge_x,de,z),(w,de,he)),(98,109,120)),
        MeshObject("foundation:drawing_only",_quad((0,0,0),(w,0,0),(w,de,0),(0,de,0)),(218,210,191)),
    )


def build(paths):
    _verify(paths)
    front,s1=_fit_interval(1)
    right,s2=_fit_interval(2)
    left,s3=_fit_interval(3)
    if not all((front,right,left)):
        raise ValueError("No provisional envelopes: the matching wall frames are not supported")
    height=1/front["center"]
    quad=rectification_of(IMAGE_TIES[1])
    ridge= _warp((FRONT_RIDGE,),quad)[0]
    # Photograph of the gable, not roof slope or chimney interpretation.
    ridge_x,rise=float(ridge[0]),float(-ridge[1])*height
    front_boxes=tuple(_rect_box(p,quad) for p in OPENINGS[1])
    right_boxes=tuple(_rect_box(p,rectification_of(IMAGE_TIES[2])) for p in OPENINGS[2])
    left_boxes=tuple(_rect_box(p,rectification_of(IMAGE_TIES[3])) for p in OPENINGS[3])
    overlap=max(right["low"],left["low"]),min(right["high"],left["high"])
    depths={"street_profile":right["center"]*height,"garden_profile":left["center"]*height}
    if overlap[1] >= overlap[0]:
        mid=median((right["center"],left["center"]))
        depths["balanced_profiles"]=float(np.clip(mid,*overlap))*height
    variants={name:shell(1.0, d, height,ridge_x,rise,front_boxes=front_boxes,
                    right_boxes=right_boxes,left_boxes=left_boxes) for name,d in depths.items()}
    bearing=_left_window_check(left_boxes[0])
    corroboration=_window_prediction_report(left_boxes[0],IMAGE_TIES[4],OPENINGS[4][0])
    # Contradictory 2-D camera proxies are not resolved by inventing another
    # floor level. Try a compromise in the centers while holding extents
    # fixed, compare it on P5 only after the two model candidates are fixed.
    observed_p4_box=_rect_box(OPENINGS[4][0],rectification_of(IMAGE_TIES[4]))
    p3=np.asarray(left_boxes[0]); p4=np.asarray(observed_p4_box)
    center_shift=.25*((p4[:2]+p4[2:])-(p3[:2]+p3[2:]))
    mixed=np.r_[p3[:2]+center_shift,p3[2:]+center_shift].tolist()
    adjusted_depth=depths.get("balanced_profiles")
    if adjusted_depth is not None and 0 < min(mixed) < max(mixed) < 1:
        key="balanced_oblique_opening"
        depths[key]=adjusted_depth
        variants[key]=shell(1.0,adjusted_depth,height,ridge_x,rise,front_boxes=front_boxes,
                            right_boxes=right_boxes,left_boxes=(mixed,*left_boxes[1:]))
        bearing_alternative=_left_window_check(mixed,fit_photos=(3,4))
    else:
        bearing_alternative=None
    return variants,{
        "method":"orthogonal planar envelopes intersected at a common height datum hypothesis",
        "owner_measurements_used":0,"previous_scene_inputs":0,"photo_sha256":list(ORIGINAL_SHA),
        "geometry_affects_scale":False,"unit":"one front width, no metres",
        "front_width_per_height":front,
        "lateral_width_per_height":{"street":right,"garden":left},
        "lateral_intersection_nonempty":bool(overlap[0]<=overlap[1]),
        "lateral_interval_overlap":list(overlap) if overlap[0]<=overlap[1] else None,
        "height_per_front_width":height,"ridge_x_per_front_width":ridge_x,
        "gable_rise_per_front_width":rise,"depth_by_variant":depths,
        "opening_proxy_boxes":{"front":front_boxes,"street":right_boxes,"garden":left_boxes,
                               "garden_oblique_compromise_upper":mixed},
        "conservative_depth_range_if_same_eave_height":{
            "street":[right["low"]/front["high"],right["high"]/front["low"]],
            "garden":[left["low"]/front["high"],left["high"]/front["low"]],
        },
        "condition_sensitivity":{"P1":s1,"P2":s2,"P3":s3},
        "photo4_window_check":corroboration,"holdout":bearing,
        "holdout_oblique_compromise":bearing_alternative,
        "metric_validation":False,"promotion":False,
        "unresolved": ["nominal scale", "site grade and lower wall corners",
                       "same roof and base heights on both sides",
                       "rear boundary and shape", "terrace/stair attachment",
                       "chimney host and top", "partially occluded opening extent"]
    }
