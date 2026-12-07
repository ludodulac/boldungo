"""Reconstruct a timber deck in its own coordinates from local photo cues.

Only pinned originals may be opened; the prior scene is never imported as
geometry. Pixel readings are not a survey or proof of the deck's plan shape.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from math import hypot, isfinite
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from brickhouse.render_inspection import MeshObject, scene_sha256
from scripts.benchmark_independent_house import PHOTOS, validate_photos, write_json

# Review copies of unannotated originals. Coordinates define measurement
# corridors, not surveyed or owner-provided points. Front edge left is partly
# occluded; it gets a wider bracket than the bend on the right.
RASTER3=(960,432)
P3={"start_x":(346.,365.),"bend_x":(605.,618.),
    "post":((539,311),(538,382)),
    "left_arm":((492,274),(539,320)), "right_arm":((539,320),(585,274)),
    "rail_front":((363,205),(602,207)), "rail_return":((608,207),(650,230)),
    "fascia_front":((362,265),(602,272)), "fascia_return":((613,274),(648,286))}
RASTER4=(390,870)
P4={"arm":((350,486),(375,520)), "post":((376,521),(376,563))}

WOOD=(151,101,64)
EDGE=(108,77,54)
POST=(116,82,59)


@dataclass(frozen=True)
class TimberSpec:
    """Dimensionless local model; frontage x; wall at y=0; finish height z."""
    depth:float=.36
    height:float=.47
    deck_thickness:float=.045
    guard_height:float=.18
    post_x:float=.72
    post_depth:float=.88  # fraction of terrace depth; not recovered from photo
    bevel_x:float=0.
    bevel_y:float=0.


def _quad(a,b,c,d):
    return ((a,b,c),(a,c,d))


def _beam(name,a,b,width,color):
    a,b=np.asarray(a,float),np.asarray(b,float)
    direction=b-a
    if np.linalg.norm(direction)<1e-10:
        raise ValueError(f"Zero length beam {name}")
    direction/=np.linalg.norm(direction)
    ref=(0,0,1) if abs(direction[2])<.9 else (0,1,0)
    u=np.cross(direction,ref); u*=width/(2*np.linalg.norm(u))
    v=np.cross(direction,u)
    ring=lambda a:tuple(tuple(a+x*u+y*v) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1)))
    i,j=ring(a),ring(b)
    faces=list(_quad(*i))+list(_quad(*j))
    for k in range(4):
        n=(k+1)%4
        faces.extend(_quad(i[k],i[n],j[n],j[k]))
    return MeshObject(name,tuple(faces),color)


def outline(s):
    if not all(isfinite(v) for v in asdict(s).values()):
        raise ValueError("Nonfinite timber proportions")
    if min(s.depth,s.deck_thickness,s.guard_height)<=0 or s.height<=s.deck_thickness:
        raise ValueError("Nonpositive timber proportions")
    if not (0<s.post_x<1 and 0<s.post_depth<1 and 0<=s.bevel_x<.4
            and 0<=s.bevel_y<s.depth*.9 and bool(s.bevel_x)==bool(s.bevel_y)):
        raise ValueError("Invalid post or bevel")
    vertices=((0.,0.),(1.,0.))
    if s.bevel_x:
        vertices+=((1.,s.depth-s.bevel_y),(1.-s.bevel_x,s.depth))
    else:
        vertices+=((1.,s.depth),)
    return vertices+((0.,s.depth),)


def build_timber(s=TimberSpec()):
    """Return disconnected trial timber mesh in its own normalized frame."""
    xy=outline(s)
    top=s.height
    soffit=top-s.deck_thickness
    post=(s.post_x,s.depth*s.post_depth)
    # Arms lie in the same longitudinal beam plane as the post; the deck is
    # free to have a separate, unverified beam line behind the fascia.
    arm_half=min(.15,s.post_x-.04,1-s.post_x-.04)
    if arm_half<.045:
        raise ValueError("Post too near end for the trial two-arm geometry")
    hull=np.array(xy,np.float32)
    supported = [(*post,soffit)] + [(s.post_x+d,post[1],soffit) for d in (-arm_half,arm_half)]
    if not all(cv.pointPolygonTest(hull,(float(x),float(y)),False)>=0 for x,y,z in supported):
        raise ValueError("Timber support falls outside beveled slab")
    faces=[]
    a=[(*t,top) for t in xy]; b=[(*t,soffit) for t in xy]
    for k in range(1,len(a)-1):
        faces.extend(((a[0],a[k],a[k+1]),(b[0],b[k+1],b[k])))
    for k in range(len(a)):
        n=(k+1)%len(a)
        faces.extend(_quad(a[k],b[k],b[n],a[n]))
    mesh=[MeshObject("timber-module-deck",tuple(faces),WOOD)]
    for k in range(1,len(xy)):
        start,end=xy[k],xy[(k+1)%len(xy)]
        topz=top+s.guard_height
        mesh.append(_beam(f"timber-module-rail-{k}",(*start,topz),(*end,topz),.014,EDGE))
        distance=hypot(end[0]-start[0],end[1]-start[1])
        spans=max(1,int(round(distance/.044)))
        for j in range(spans):
            t=j/spans; u=start[0]*(1-t)+end[0]*t; v=start[1]*(1-t)+end[1]*t
            mesh.append(_beam(f"timber-module-baluster-{k}-{j}",(u,v,top),(u,v,topz),.009,WOOD))
    mesh.append(_beam("timber-module-rail-terminal",(0,0,top),(0,0,top+s.guard_height),.009,WOOD))
    mesh.append(_beam("timber-module-post",(*post,0),(*post,soffit-.025),.038,POST))
    mesh.append(_beam("timber-module-load-line",(.10,post[1],soffit-.013),
                      (min(.91, max(t[0] for t in supported)),post[1],soffit-.013),.026,POST))
    for k,p in enumerate(supported[1:]):
        mesh.append(_beam(f"timber-module-Y-arm-{k}",(*post,soffit-.16),
                          (p[0],p[1],soffit-.013),.028,POST))
    return tuple(mesh)


def _distance_to_segment(points,a,b):
    t=(points-a)@(b-a)/np.dot(b-a,b-a)
    q=a+t[:,None]*(b-a)
    return np.linalg.norm(points-q,axis=1), t


def line_votes(rgb,endpoints):
    """Count detector agreement in disjoint longitudinal bins, not pixels."""
    a,b=np.array(endpoints,float)
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    q=cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(gray)[0]
    q=np.empty((0,2,2)) if q is None else q.reshape(-1,2,2)
    bins=set()
    for pair in q:
        d=pair[1]-pair[0]; width=np.linalg.norm(d)
        if width<8 or abs(np.dot(d,b-a)/(width*np.linalg.norm(b-a)))<.94:
            continue
        dist,t=_distance_to_segment(pair,a,b)
        if dist.max()>5.5 or t.max()<0 or t.min()>1:
            continue
        bins.update(i for i in range(10) if t.min()-.08 <= (i+.5)/10 <= t.max()+.08)
    return len(bins)


def interval(post,start,bend):
    if not start[0]<start[1]<post[0]<=post[1]<bend[0]<bend[1]:
        raise ValueError("Unordered projected front landmarks")
    p=[(x-a)/(b-a) for x in post for a in start for b in bend]
    return (min(p),max(p))


def project_parameter(position, skew):
    """One-dimensional nonmetric perspective stress, endpoints unchanged."""
    if not 0<=position<=1 or not -.95<skew<=2:
        raise ValueError("Invalid projective stress parameters")
    return position*(1+skew)/(1+skew*position)


def fit_proxy_x(bounds):
    return tuple((v/(1+k-k*v)) for v in bounds for k in (-.25,.25))


def run(paths):
    rows={}
    for i, size, cues in ((3,RASTER3,P3),(4,RASTER4,P4)):
        with Image.open(paths[i]) as im:
            rgb=np.asarray(ImageOps.exif_transpose(im).convert("RGB").resize(size,Image.Resampling.LANCZOS))
        rows[f"P{i}"]={name:line_votes(rgb,coords) for name,coords in cues.items()
                        if name not in ("start_x","bend_x")}
    # Read the vertical post corridor at the head, not topological inferences
    # from branch intersections. Widen x by 5px for segmentation uncertainty.
    px=(534.,544.)
    q=interval(px,P3["start_x"],P3["bend_x"])
    xs=fit_proxy_x(q)
    variants={"centered_control":TimberSpec(post_x=.50),
              "offcenter_rectangle":TimberSpec(),
              "offcenter_bevel":TimberSpec(post_x=.67,bevel_x=.095,bevel_y=.11),
              "offcenter_shallow":TimberSpec(depth=.28)}
    hypotheses={}
    for name,spec in variants.items():
        mesh=build_timber(spec)
        # Trial "bend" for the photo-visible long edge ends at the left
        # chamfer vertex, not the total footprint's far-right boundary.
        front_parameter=spec.post_x/(1-spec.bevel_x)
        pred=sorted(project_parameter(front_parameter,k) for k in (-.25,.25))
        gap=max(q[0]-pred[1],pred[0]-q[1],0.)
        hypotheses[name]={"geometry":asdict(spec),"scene_sha256":scene_sha256(mesh),
                           "projected_post_interval":pred,"offset_gap_to_P3":gap}
    return {"photos":"Five originals verified; P3/P4 valid terrace witnesses, P1/P2/P5 not used for ratio",
            "P3_offset_screened_by_visible_line":rows["P3"]["post"]>=5 and rows["P3"]["rail_front"]>=5,
            "image_edge_vote_bins_over_10":rows,
            "P3_projected_midpoint_fraction_interval":q,
            "plan_fraction_sensitivity_under_assumed_projective_skew":(min(xs),max(xs)),
            "hypotheses":hypotheses,
            "unresolved":["visible front bend not a verified chamfer",
                          "full railing continuation at masonry/wall",
                          "post setback from wall; post in depth not fixed by P3",
                          "support bearing, plan aspect, hidden corners and attachment"],
            "owner_inputs":0,"prior_geometry_inputs":0,"metric":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos",type=Path,default=PHOTOS)
    p.add_argument("--output",type=Path,required=True)
    arg=p.parse_args()
    write_json(arg.output,run(validate_photos(arg.photos)))
