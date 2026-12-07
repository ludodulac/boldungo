"""Cross-view finite surfaces and occlusion hypotheses, from local VGGT depth only.

Photo regions are selected before reading any depth. The comparison between two
VGGT predictions shares the same model and may share inference context. The
withheld RGB region and the multi-image depth score are reported separately.
"""
from argparse import ArgumentParser
import json
from itertools import combinations
from pathlib import Path

import cv2 as cv
import numpy as np

from brickhouse.vision.oriented_surfaces import (
    Plane,
    compare_planes, fit_patch, intersect_pixels, orientation_gap, project, ray_evidence, unproject,
)
from scripts.benchmark_oriented_surfaces import (
    SURFACES, ZONES, masks, rgb_pixels, transform_uv,
)


def k_rt(arrays, index):
    return arrays["k"][index], arrays["rt"][index]


def samples(arrays, i, polygon, *, erode=2):
    shape = arrays["depth"][i].shape
    roi = masks(polygon, shape, arrays["masks"][i])
    if erode:
        roi = cv.erode(roi.astype(np.uint8), np.ones((erode*2+1,erode*2+1),np.uint8)).astype(bool)
    z = arrays["depth"][i]
    conf = arrays["confidence"][i]
    keep = roi & (z > 0) & np.isfinite(z) & np.isfinite(conf) & (conf >= 1)
    xy = rgb_pixels(keep)
    values = z[keep]
    return xy, unproject(xy, values, *k_rt(arrays,i)), values


def at(arrays,i,xy):
    raster = arrays["depth"][i]
    inside = np.isfinite(xy).all(axis=1)
    p = np.zeros_like(xy,dtype=int)
    p[inside] = np.rint(xy[inside]).astype(int)
    l,t,r,b = arrays["masks"][i]
    valid = inside & (p[:,0]>=l)&(p[:,0]<r)&(p[:,1]>=t)&(p[:,1]<b)
    z,conf = np.full(len(p),np.nan),np.zeros(len(p))
    x,y = p[valid].T
    z[valid] = raster[y,x]
    conf[valid] = arrays["confidence"][i,y,x]
    return z, valid & (conf >= 1)


def paired_fit(arrays, order):
    fits, scale = {}, {}
    for i,view in enumerate(order):
        _,_,scene_z = samples(arrays,i,ZONES[view]["house"][1])
        if len(scene_z)<9:
            raise ValueError(f"Image P{view} has insufficient facade samples")
        scale[view] = float(np.median(scene_z))
        for name,(color,poly) in ZONES[view].items():
            if color not in SURFACES:
                continue
            xy,pts,z = samples(arrays,i,poly,erode=1 if name.startswith("deck") else 2)
            if not len(z):
                continue
            p,score = fit_patch(pts,xy,scale[view]*.012,cell=4)
            if p is not None:
                fits[view,name] = p,score,xy,pts
    return fits,scale


def transfer(arrays,order,fits,scale,src,dst,name,destination_name=None):
    target = destination_name or name
    if (src,name) not in fits or (dst,target) not in fits:
        return None
    i,j = order.index(src),order.index(dst)
    a,qa,xy,_ = fits[src,name]
    b,qb,uv,xyz = fits[dst,target]
    probes = (np.floor(uv/4).astype(int).sum(axis=1)%3==1)
    tol = scale[dst]*.012
    s = compare_planes(a,b,xyz[probes],tol)
    shown,_ = intersect_pixels(xy, a, *k_rt(arrays,i))
    pp,z = project(shown,*k_rt(arrays,j))
    target_contour = np.asarray(ZONES[dst][target][1],np.float32)
    screen = transform_uv(pp,arrays["masks"][j],inverse=True)
    in_color = np.array([cv.pointPolygonTest(target_contour,tuple(float(v) for v in x),False)>=0
                         if np.isfinite(x).all() else False for x in screen])
    obs, valid = at(arrays,j,pp)
    evidence = ray_evidence(z,obs,tol*1.7,valid & in_color)
    ratio = float(in_color.mean())
    geometric_gate = (s["angle_deg"] <= 18 and s["holdout_supported_fraction"] >= .55
                      and min(qa["held_fraction"],qb["held_fraction"]) >= .55)
    return dict(s,source_to_target_rgb_fraction=ratio,depth_votes_in_target=evidence,
                state=("coherent_plane_proposal" if geometric_gate and ratio>=.12
                       else "plane_compatible_without_shared_visible_extent" if geometric_gate
                       else "not_verified"))


def relation(arrays,order,fits,scale,view,a,b,edge=None):
    if (view,a) not in fits or (view,b) not in fits:
        return None
    first,qa,*_ = fits[view,a]
    second,qb,*_ = fits[view,b]
    row = {"angle_deg":orientation_gap(first.normal,second.normal),
           "fit_support_ok":min(qa["held_fraction"],qb["held_fraction"]) >= .55}
    if edge:
        i = order.index(view)
        ends = np.asarray(edge,dtype=float)
        uv = transform_uv(np.linspace(ends[0],ends[-1],11),arrays["masks"][i])
        xyz,_ = intersect_pixels(uv,first,*k_rt(arrays,i))
        r = second.residual(xyz)
        row["trace_median_error_fraction_of_facade_depth"] = float(np.median(r)/scale[view]) if np.isfinite(r).all() else None
    return row


def opening_trials(arrays,order,fits,scale,view):
    if (view,"portal_front") not in fits:
        return None
    i = order.index(view)
    current = fits[view,"portal_front"][0]
    polygon = ZONES[view]["portal"][1]
    roi = masks(polygon, arrays["depth"][i].shape, arrays["masks"][i])
    xy = rgb_pixels(cv.erode(roi.astype(np.uint8),np.ones((7,7),np.uint8)).astype(bool),stride=3)
    xy0 = transform_uv(xy,arrays["masks"][i],inverse=True)
    reserve = (np.floor(xy/4).astype(int).sum(axis=1)%2)==1
    # Deep dark panel is a separate candidate, not an opening into the house.
    column = cv.pointPolygonTest
    dc = np.asarray(ZONES[view]["deep_panel"][1],np.float32)
    panel = np.array([column(dc,tuple(float(v) for v in x),False)>=0 for x in xy0])
    _,z = intersect_pixels(xy,current,*k_rt(arrays,i))
    finite=np.isfinite(z)&(z>0)
    obs,ok=at(arrays,i,xy)
    # Use one spatial partition to propose a recess, the other only to test it.
    delta = (obs-z)/scale[view]
    fit_good = (~reserve)&ok&finite&~panel
    hold_good = reserve&ok&finite&~panel
    tol = scale[view]*.018
    if fit_good.sum()<15 or hold_good.sum()<15:
        return {"status":"unresolved"}
    offsets = [0.,float(np.clip(np.median(delta[fit_good]),0,.35)), .12]
    votes = {}
    for label,offset in zip(("filled_at_mouth","data_recess","deeper_test"),offsets,strict=True):
        votes[label] = {"camera_depth_offset_fraction":offset,
                        "held_votes":ray_evidence(z[reserve&~panel]+offset*scale[view],obs[reserve&~panel],
                                                 tol,ok[reserve&~panel])}
    return {"hypotheses":votes,
            "positive_residual_fraction_outside_deep_panel_held":float((delta[hold_good]>.018).mean()),
            "deep_panel_is_not_a_test_of_a_second_opening":True,
            "free_passage_status":"unknown_beyond_visible_mouth"}


def cross_view_recess(arrays,order,fits,scale,src,dst,offsets):
    """Fit on source mouth interior and score only the target's independent ROI."""
    i,j = order.index(src),order.index(dst)
    plane = fits[src,"portal_front"][0]
    target = ZONES[dst]["portal"][1]
    roi = masks(target, arrays["depth"][j].shape, arrays["masks"][j])
    roi = cv.erode(roi.astype(np.uint8),np.ones((7,7),np.uint8)).astype(bool)
    roi &= ~masks(ZONES[dst]["deep_panel"][1],roi.shape,arrays["masks"][j])
    uv = rgb_pixels(roi,stride=3)
    obs,good = at(arrays,j,uv)
    forward = arrays["rt"][i,2,:3]
    results = {}
    for name,value in offsets.items():
        shifted = Plane(plane.center+forward*value*scale[src],plane.normal)
        xyz,pred = intersect_pixels(uv,shifted,*k_rt(arrays,j))
        back,z = project(xyz,*k_rt(arrays,i))
        projected = transform_uv(back,arrays["masks"][i],inverse=True)
        source_window = np.asarray(ZONES[src]["portal"][1],np.float32)
        inside = np.array([cv.pointPolygonTest(source_window,tuple(float(v) for v in x),False)>=0
                           if np.isfinite(x).all() else False for x in projected]) & (z>0)
        results[name] = dict(target_roi=int(len(uv)),support_in_both_image_regions=int(inside.sum()),
                             votes=ray_evidence(pred,obs,scale[dst]*.018,good&inside))
    return results


def junction_trials(arrays,order,fits,src,dst):
    """Anchor a corner on one image only, challenge it on the other RGB trace."""
    i,j = order.index(src),order.index(dst)
    a = fits[src,"portal_front"][0]; b = fits[src,"portal_return"][0]
    axis = np.cross(a.normal,b.normal)
    if np.linalg.norm(axis)<1e-8:
        return None
    axis /= np.linalg.norm(axis)
    offset = np.array([a.normal @ a.center,b.normal @ b.center,axis @ a.center])
    raw = np.linalg.solve(np.stack((a.normal,b.normal,axis)),offset)
    xy = transform_uv(np.asarray(ZONES[src]["wall_join"][1]),arrays["masks"][i])
    # Source trace start locates the junction, not the withheld target.
    snapped,z = intersect_pixels(xy,a,*k_rt(arrays,i))
    if not np.isfinite(snapped).all():
        return None
    d = float(np.linalg.norm(snapped[1]-snapped[0]))
    out = {}
    witness = np.linspace(*ZONES[dst]["wall_join"][1],17)
    for name,p,vec in (("independent_plane_intersection",raw,axis),
                       ("return_anchored_on_source_corner",snapped[0],axis),
                       ("source_only_trace",snapped[0],(snapped[1]-snapped[0])/max(d,1e-8))):
        uv,z=project(np.array([p-d*vec,p+d*vec]),*k_rt(arrays,j))
        uv=transform_uv(uv,arrays["masks"][j],inverse=True)
        tangent=uv[1]-uv[0]
        if (z>0).all() and np.isfinite(uv).all() and np.linalg.norm(tangent)>1e-8:
            normal=np.array([-tangent[1],tangent[0]])/np.linalg.norm(tangent)
            out[name]=float(np.median(np.abs((witness-uv[0])@normal)))
    target=fits[dst,"portal_return"]
    target_hold=(np.floor(target[2]/4).astype(int).sum(axis=1)%3==1)
    revised=Plane(snapped[0], b.normal)
    target_depth=np.median(project(target[3],*k_rt(arrays,j))[1])
    if target_depth>0:
        tol=target_depth*.012
        out["return_surface_witness"]={
            "tolerance_fraction_of_portal_return_depth":.012,
            "original_fraction":float((b.residual(target[3][target_hold])<=tol).mean()),
            "anchored_fraction":float((revised.residual(target[3][target_hold])<=tol).mean())}
    return out


def audit(arrays,order):
    fits,scale = paired_fit(arrays,order)
    report = {"views":order, "frame":"relative model coordinates, not metric",
              "plane_support":{f"P{v}.{name}":payload[1] for (v,name),payload in fits.items()},
              "transfers":{},"relations":{},"openings":{},"cross_view_openings":{},"held_corner_trace_median_px":{}}
    for a,b in combinations(order,2):
        names = sorted((set(ZONES[a])&set(ZONES[b]))-{"ground"})
        for src,dst in ((a,b),(b,a)):
            for name in names:
                row=transfer(arrays,order,fits,scale,src,dst,name)
                if row is not None:
                    report["transfers"][f"P{src}->P{dst}.{name}"]=row
            if (src,"portal_front") in fits and (dst,"house") in fits:
                report["transfers"][f"P{src}->P{dst}.wrong_parallel_surface_control"]=transfer(
                    arrays,order,fits,scale,src,dst,"portal_front","house")
            if (src,"portal_front") in fits and (dst,"lower_inner") in fits:
                report["transfers"][f"P{src}->P{dst}.parallel_offset_control"]=transfer(
                    arrays,order,fits,scale,src,dst,"portal_front","lower_inner")
    for v in order:
        if v not in (4,5):
            continue
        joins = (("portal_front","portal_return",ZONES[v]["wall_join"][1]),
                 ("portal_front","house",None),
                 ("upper_cheek","house",None),("upper_cheek","portal_front",None),
                 ("lower_outer","lower_inner",None),("lower_outer","ground",ZONES[v].get("grade_edge",(None,None))[1]),
                 ("portal_return","ground",None))
        for a,b,edge in joins:
            row=relation(arrays,order,fits,scale,v,a,b,edge)
            if row:
                report["relations"][f"P{v}.{a}:{b}"]=row
        report["openings"][f"P{v}"]=opening_trials(arrays,order,fits,scale,v)
    for a,b in ((4,5),(5,4)):
        guess=report["openings"].get(f"P{a}",{}).get("hypotheses")
        if guess and b in order:
            if all((v,n) in fits for v in (a,b) for n in ("portal_front","portal_return")):
                report["held_corner_trace_median_px"][f"P{a}->P{b}"]=junction_trials(arrays,order,fits,a,b)
            report["cross_view_openings"][f"P{a}->P{b}"]=cross_view_recess(
                arrays,order,fits,scale,a,b,{name:data["camera_depth_offset_fraction"]
                                              for name,data in guess.items()})
    return report,fits,scale


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--arrays", required=True, type=Path)
    parser.add_argument("--views",required=True,nargs="+",type=int,choices=[3,4,5])
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    with np.load(args.arrays, allow_pickle=False) as arrays:
        if len(args.views)!=len(arrays["depth"]) or len(set(args.views))!=len(args.views):
            parser.error("Supply the photo IDs in the exact inference order")
        report,_,_ = audit(arrays,args.views)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
