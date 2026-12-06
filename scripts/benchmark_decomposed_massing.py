"""Case experiment: finite facade joints and competing shallow roof geometries."""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from brickhouse.render_inspection import MeshObject, scene_sha256
from scripts import benchmark_hybrid_massing as hybrid
from scripts import benchmark_independent_house as ref
from scripts import benchmark_learned_architecture as learned
from scripts import reconstruct_constructive_house as constructive


STONE_WITNESS=(174,163,142)
WOOD_WITNESS=(135,120,104)
WHITE_WITNESS=(198,198,181)
METAL_WITNESS=(95,107,117)
PLINTH_WITNESS=(177,169,149)
FACADE_PREFIX=("front-wall-opening-", "street-wall-opening-", "garden-wall-opening-")
NEW_PREFIX="decomp-"


def bounds(o):
    q=np.asarray(o.triangles,dtype=float).reshape(-1,3)
    return q.min(axis=0),q.max(axis=0)


def front_relief(mesh):
    """Add real finite trim geometry without closing the existing reveals."""
    extra=[]
    blocks=[]
    def bar(name,x0,x1,y0,y1,z0,z1,tone):
        constructive._block(extra,NEW_PREFIX+name,(x0,x1,y0,y1,z0,z1),tone)

    for o in mesh:
        if not o.object_id.startswith("front-wall-opening-"):
            continue
        lo,hi=bounds(o)
        j=int(o.object_id.rsplit("-",1)[1])
        a,b=float(lo[0]),float(hi[0])
        c,d=float(lo[2]),float(hi[2])
        blocks.append((a,b,c,d))
        w,h=b-a,d-c
        rim=min(w*.10,.012)
        if j!=6:
            # Facade surrounds clearly flank the openings in P1. Width here
            # is a relative display witness, not a masonry profile measured
            # on site. All perimeter strips are outside the nominal hole.
            bar(f"P1-frame-{j}-left",a-rim,a,-.006,.002,c,d,STONE_WITNESS)
            bar(f"P1-frame-{j}-right",b,b+rim,-.006,.002,c,d,STONE_WITNESS)
            bar(f"P1-frame-{j}-head",a-1.6*rim,b+1.6*rim,-.008,.002,d,d+rim,STONE_WITNESS)
            bar(f"P1-frame-{j}-sill",a-1.55*rim,b+1.55*rim,-.010,.002,c-rim,c,STONE_WITNESS)
        if j in (1,2,3,4,6):
            middle=(a+b)/2
            # A narrow, recessed subdivision. It never stretches to an
            # invisible window edge as if the entire frame were observed.
            style=WHITE_WITNESS if j==6 else WOOD_WITNESS
            half=min(.007,w*.043)
            bar(f"P1-central-divider-{j}",middle-half,middle+half,.002,.009,c,d,style)
            if j==6:
                lintel=c+h*.37
                for k,(x,z) in enumerate(((a+.004,middle-half),(middle+half,b-.004))):
                    bar(f"P1-door-rail-{k}",x,z,.002,.009,lintel-half,lintel+half,style)
                # Door-frame witness stays inside the reveal; avoid a thick
                # assumed stone casing like the upper four fitted windows.
                bar("P1-door-frame-left",a,a+.012,.001,.009,c,d,style)
                bar("P1-door-frame-right",b-.012,b,.001,.009,c,d,style)
                bar("P1-door-frame-head",a,b,.001,.009,d-.012,d,style)

    # Flush-coating boundary, not a separate structure/floor. Break the
    # finite surface around any opening crossing the band.
    zs=sorted({-.046,.112,*[z for _,_,c,d in blocks for z in (c,d) if -.046<z<.112]})
    xs=sorted({0.,1.,*[x for a,b,_,_ in blocks for x in (a,b)]})
    quads=[]
    for a,b in zip(xs,xs[1:]):
        for c,d in zip(zs,zs[1:]):
            if any(l<(a+b)/2<r and s<(c+d)/2<t for l,r,s,t in blocks):
                continue
            quads.extend(constructive._quad((a,-.001,c),(b,-.001,c),(b,-.001,d),(a,-.001,d)))
    extra.append(MeshObject(NEW_PREFIX+"P1-plinth-witness",tuple(quads),PLINTH_WITNESS))
    # Pipe is fixed on the corner, behind the openings, and ends short of the
    # proxy eave; P1/P2 agree a vertical line exists there, not its diameter.
    roof=next(o for o in mesh if o.object_id=="front-gable")
    eave=min(p[2] for p in roof.triangles[0])
    constructive._beam_between(extra,NEW_PREFIX+"corner-downpipe",
                                (.994,-.012,-.034),(.994,-.012,eave-.013),.009,METAL_WITNESS)
    # P3 shows a mostly white divider on its high opening, cross-checked from
    # at least P4. Lower openings are occluded: never add sash geometry there.
    upper=next(o for o in mesh if o.object_id=="garden-wall-opening-1")
    lo,hi=bounds(upper)
    y=float((lo[1]+hi[1])/2)
    constructive._block(extra,NEW_PREFIX+"garden-upper-divider",(.002,.009,y-.0038,y+.0038,
                                  float(lo[2]),float(hi[2])),WHITE_WITNESS)
    return (*mesh,*extra)


def street_relief(mesh):
    """Preserve the visible P2 coating edge without treating it as a level."""
    wall=next(o for o in mesh if o.object_id=="street-wall")
    lo,hi=bounds(wall)
    span,height=float(hi[1]),float(hi[2])
    if not span>0 or not height>0:
        raise ValueError("Invalid street wall for witness coating")
    # Local photo-side review marks describe the colour change only. It has
    # a visible start clear of the P1 corner and can coexist with a sloped road.
    a,b=constructive._map(((127,466),(349,499)),constructive._homography(constructive.OBSERVATIONS[1]["wall"]))
    y0,y1=np.clip(np.array((a[0],b[0]))*span,.021,span)
    top=float(np.mean((a[1],b[1]))*height)
    holes=[]
    for o in mesh:
        if o.object_id.startswith("street-wall-opening-"):
            low,high=bounds(o)
            holes.append((low[1],high[1],low[2],high[2],o.object_id))
    zs=sorted({-.046,top,*[z for _,_,c,d,_ in holes for z in (c,d) if -.046<z<top]})
    ys=sorted({float(y0),float(y1),*[y for l,r,_,_,_ in holes for y in (l,r) if y0<y<y1]})
    paint=[]
    for y,z in zip(ys,ys[1:]):
        for c,d in zip(zs,zs[1:]):
            if any(l<(y+z)/2<r and s<(c+d)/2<t for l,r,s,t,_ in holes):
                continue
            paint.extend(constructive._quad((1.001,y,c),(1.001,z,c),(1.001,z,d),(1.001,y,d)))
    extra=[MeshObject(NEW_PREFIX+"P2-coating-witness",tuple(paint),(178,173,158))]
    low,high,c,d,_=min(holes,key=lambda row:row[2])
    # Photo P2 shows a repeated dark lattice. Its material and grid count
    # remain unknown: draw an approximate recessed witness, never a new hole.
    rho=.002
    for i,t in enumerate((.27,.52,.76)):
        y=low+t*(high-low)
        constructive._block(extra,NEW_PREFIX+f"P2-lattice-v-{i}",(.991,.994,y-rho,y+rho,c,d),METAL_WITNESS)
    for i,t in enumerate((.20,.40,.60,.80)):
        z=c+t*(d-c)
        constructive._block(extra,NEW_PREFIX+f"P2-lattice-h-{i}",(.991,.994,low,high,z-rho,z+rho),METAL_WITNESS)
    return (*mesh,*extra)


def with_rakes(mesh, *, shift_ridge):
    """Compare native ridge and P1 rectified ridge, keeping eave seams fixed."""
    gable=next(s for s in mesh if s.object_id=="front-gable")
    old_ridge=max((p for t in gable.triangles for p in t),key=lambda p:p[2])[0]
    _,_,geometry=hybrid_record()
    new_ridge=geometry["proposed_ridge_observed_x_not_applied"] if shift_ridge else old_ridge

    def change(x):
        if not 0<x<1:
            return float(x)
        return float(x*new_ridge/old_ridge if x<=old_ridge else
                     new_ridge+(x-old_ridge)*(1-new_ridge)/(1-old_ridge))

    body=[]
    for o in mesh:
        if not o.object_id.startswith(("front-gable","rear-gable","roof-slope")):
            body.append(o)
            continue
        body.append(MeshObject(o.object_id,tuple(tuple((change(x),float(y),float(z))
                      for x,y,z in t) for t in o.triangles),o.rgb))

    # Each front rake follows the exact three vertices of a roof edge. The
    # trim doesn't change ridge height, wrap neighbor or invent a rear stack.
    for side in range(2):
        roof=next(o for o in body if o.object_id==f"roof-slope-{side}")
        y0=bounds(roof)[0][1]
        a,b=sorted({tuple(p) for t in roof.triangles for p in t if np.isclose(p[1],y0)})
        for tag,(x,y,z) in enumerate(((a[0],a[1],a[2]),(b[0],b[1],b[2]))):
            if not np.isfinite((x,y,z)).all():
                raise ValueError(f"Invalid roof rake endpoint {tag}")
        constructive._beam_between(body,NEW_PREFIX+f"front-rake-{side}",a,b,.011,METAL_WITNESS)
    return tuple(body), (float(old_ridge), float(new_ridge))


def hybrid_record():
    # Numeric geometry comes from this cycle's inherited photo-only benchmark,
    # not from a committed survey or owner dimension.
    front,_=hybrid.hull._fit_interval(1)
    u,v=hybrid.hull._warp([hybrid.hull.FRONT_RIDGE],
                          hybrid.hull.rectification_of(hybrid.hull.IMAGE_TIES[1]))[0]
    return front,float(v),{"proposed_ridge_observed_x_not_applied":float(u)}


def linear_cues(path):
    """Report 2-D lines and repetitions as cues, not calibrated dimensions."""
    with Image.open(path) as src:
        im=ImageOps.exif_transpose(src).convert("L")
        im=im.resize((342,760),Image.Resampling.LANCZOS)
        gray=np.asarray(im)
    found=cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(gray)[0]
    lines=np.asarray(found,dtype=float).reshape(-1,2,2) if found is not None else np.empty((0,2,2))
    delta=lines[:,1]-lines[:,0]
    lengths=np.linalg.norm(delta,axis=1)
    degree=np.mod(np.degrees(np.arctan2(delta[:,1],delta[:,0])),180.)
    select=lengths>=18
    return {"long_segments":int(select.sum()),
            "vertical_like":int(np.sum(select&(abs(degree-90)<=12))),
            "horizontal_like":int(np.sum(select&(np.minimum(degree,180-degree)<=14))),
            "oblique":int(np.sum(select&(abs(degree-90)>12)&(np.minimum(degree,180-degree)>14))),
            "scope":"length and orientation only; shadows and neighboring structures may contribute"}


def render_raster(mesh,camera,w,h):
    return ref.render_label_evidence(mesh,camera,width=w,height=h)


def challenge(mesh,baseline,arrival,out,name):
    score,_=ref.proxy_scores(mesh,out,name)
    ids=[o.object_id for o in baseline if o.object_id.startswith(FACADE_PREFIX)]
    versions={}
    for view,idx,cam in ref.profile_cameras():
        w,h=ref.EVIDENCE[view]["size"]
        baseline_raw=render_raster(baseline,cam,w,h)
        found=render_raster(mesh,cam,w,h)
        directly_relevant=[i for i in ids if i.startswith("front" if view=="P1" else "garden")]
        vals={}
        for ident in directly_relevant:
            prior=ref.mask_from_labels(baseline_raw,(ident,))
            curr=ref.mask_from_labels(found,(ident,))
            if prior.any():
                vals[ident]=float((prior&curr).sum()/prior.sum())
        versions[f"{view}-{idx}"]=vals
    annex=lambda q: tuple(o for o in q if not o.object_id.startswith((*hybrid.BODY,"terrain",NEW_PREFIX)))
    bases={o.object_id:o for o in baseline if o.object_id.startswith(FACADE_PREFIX)}
    now={o.object_id:o for o in mesh if o.object_id.startswith(FACADE_PREFIX)}
    return {"scores":score,"retained_opening_dark_area":versions,
            "original_aperture_recess_geometry_unchanged":scene_sha256(bases.values())==scene_sha256(now.values()),
            "annex_unchanged":scene_sha256(annex(baseline))==scene_sha256(annex(mesh)),
            "access":learned.probe_access(mesh,arrival)}


def build(paths):
    _,height,_,geometry=hybrid.proposals(paths)
    detail=street_relief(front_relief(height))
    rake,ridges=with_rakes(detail,shift_ridge=True)
    # P2/P3 opposite side aspect centres give an independent length
    # adjustment in the new eave-height frame. For this deliberately
    # competing whole-scene proposal, transport every y contact together;
    # never truncate the porch, timber fascia or either end of the stairs.
    # This still changes architectural proportions and cannot be accepted
    # if disjoint controls or the previously stable annex are disturbed.
    ranges=[hybrid.hull._fit_interval(i)[0] for i in (2,3)]
    depth=geometry["proposed_eave_width_units"]*float(np.sqrt(ranges[0]["center"]*ranges[1]["center"]))
    factor=depth/geometry["depth_retained_width_units"]
    if not .75<factor<1.25:
        raise ValueError("Incompatible longitudinal hypothesis")
    short=ref.triangle_transform(detail,(1.,factor,1.))
    geometry={**geometry,"photo_only_depth_challenger":depth,"hypothesis_longitudinal_factor":factor}
    return {"baseline":height,"relief":detail,"rake":rake,"length":short},geometry,ridges


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,default=ref.PHOTOS)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    photos=ref.validate_photos(args.photos)
    meshes,geometry,ridges=build(photos)
    arrival=geometry["arrival"]
    shortened=(arrival[0],arrival[1]*geometry["hypothesis_longitudinal_factor"],arrival[2])
    data={n:challenge(m,meshes["baseline"],shortened if n=="length" else arrival,args.output,n)
          for n,m in meshes.items()}
    for n,m in meshes.items():
        ref.display_mesh(m,args.output,n)
    ref.display_board(args.output,tuple(meshes),
        ("Référence 4399d23","Reliefs de façade","Reliefs, rives et faîtage testé","Volume longitudinal concurrent"),
        "BOLDÜNGO : décomposition de la maison, quatre vues fixes","decomposed-massing")
    front_dark=min(data["relief"]["retained_opening_dark_area"]["P1-0"].values())
    baseline_score=data["baseline"]["scores"]
    for n,row in data.items():
        row["silhouette_delta"]={view: score["silhouette_iou"]-baseline_score[view]["silhouette_iou"]
                                for view,score in row["scores"].items()}
        row["unaltered_access"]=(row["access"]==data["baseline"]["access"])
        row["fixed_view_guardrail"]=(row["annex_unchanged"] and row["unaltered_access"]
                                     and min(row["silhouette_delta"].values())>=-.01
                                     and row["original_aperture_recess_geometry_unchanged"])
    ref.write_json(args.output/"decomposed-massing.json",
        {"owner_dimensions_used":0,"architecture_metrically_validated":False,"canonical_scene_changed":False,
         "model_points_represent_hypotheses":True,
         "photo_authority":{"P1":"window surrounds, recessed subdivisions, base coat and roof front rake",
             "P2":"corner pipe, visible coating change and recessed street grille/lattice; projected heights don't establish grade",
             "P3":"separate roof/facade seam of adjoining construction and white upper window divider",
             "P4":"same upper garden window; below terrace front remains partly occluded",
             "P5":"stairs and lower passage left alone; chimney ownership remains unassigned"},
         "original_and_rectified_candidate_ridge_x":ridges,"front_minimum_retained_dark_area":front_dark,
         "depth_challenger":{"method":"geometric mean of P2 and P3 side aspect centres times P1 eave height",
             "reference_length":geometry["depth_retained_width_units"],
             "new_length":geometry["photo_only_depth_challenger"],
             "p3_is_fit_for_length":True,
             "p3_is_held_proxy_for_front_rake_and_relief":True,
             "p1_is_held_pseudo_view_for_longitudinal_adjustment":True},
         "line_evidence":{f"P{i}":linear_cues(photos[i]) for i in (1,2,4,5)},
         "variants":data})


if __name__=="__main__":
    main()
