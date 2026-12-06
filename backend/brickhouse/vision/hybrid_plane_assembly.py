"""Assemble finite supported patches only after a separately challenged transform."""
from __future__ import annotations

import cv2 as cv
import numpy as np

from brickhouse.vision.hybrid_planar_link import plane_coordinates


def _signed_area(vertices):
    v=np.asarray(vertices,float).reshape(-1,2)
    if len(v)<3:
        return 0.
    q=np.roll(v,-1,axis=0)
    return float(np.sum(v[:,0]*q[:,1]-v[:,1]*q[:,0])*.5)


def _convex_intersection(a,b):
    # Clip using the actual finite outlines. OpenCV intersectConvexConvex
    # can overestimate area on projected almost-collinear nested edges.
    a,b=np.asarray(a,dtype=float),np.asarray(b,dtype=float)
    if _signed_area(b)<0:
        b=b[::-1]
    result=list(a)
    for x,y in zip(b,np.roll(b,-1,axis=0)):
        old,result=result,[]
        if not old:
            break
        direction=y-x
        def side(p):
            return direction[0]*(p[1]-x[1])-direction[1]*(p[0]-x[0])
        prev=old[-1]
        sp=side(prev)
        for curr in old:
            sc=side(curr)
            if (sp>=-1.e-10)!=(sc>=-1.e-10) and abs(sp-sc)>1.e-14:
                result.append(prev+(curr-prev)*float(np.clip(sp/(sp-sc),0,1)))
            if sc>=-1.e-10:
                result.append(curr)
            prev,sp=curr,sc
    return result


def _overlap(a,b):
    origin,basis,normal,hull=plane_coordinates(a["vertices"],a["normal"])
    points=np.asarray(b["vertices"],float)-origin
    op=cv.convexHull((points@basis).astype(np.float32)).reshape(-1,2)
    main=cv.convexHull(hull.astype(np.float32)).reshape(-1,2)
    area=min(abs(_signed_area(main)),abs(_signed_area(op)))
    if area<=1.e-10:
        return 0.,float("inf")
    shared=abs(_signed_area(_convex_intersection(main,op)))
    return float(np.clip(shared/area,0,1)),float(np.median(np.abs(points@normal)))


def _transform(surface, transform, source):
    normal=np.asarray(surface["normal"])@transform.rotation.T
    vertices=transform.apply(surface["vertices"])
    return {**surface,"normal":normal.tolist(),"vertices":vertices.tolist(),
            "id":f"{source}:{surface['id']}","source_id":source,
            "center":vertices.mean(axis=0).tolist()}


def assemble_patches(primary, secondary, fit, *, primary_id, secondary_id):
    """Use finite measured supports; never union polygons through empty space.

    The caller provides a validated-for-local-use transform and primary scale.
    Primary geometry is preserved where overlapping or contradictory. A
    disconnected or ambiguous context patch never silently becomes a wall.
    """
    if fit is None:
        raise ValueError("A challenged local similarity is required")
    base=[{**s,"id":f"{primary_id}:{s['id']}","source_id":primary_id}
          for s in primary["surfaces"] if s["status"]=="supported_relative_plane"]
    span=primary.get("local_span_units",0.)
    if span<=0 or not base:
        return {**primary,"surfaces":base,"assembly_decisions":[],"metric_validated":False}
    decisions=[]
    patches=list(base)
    for s in secondary["surfaces"]:
        current=_transform(s,fit,secondary_id)
        row={"source":current["id"],"role":current["role"],"decision":"reserve_only"}
        if s["status"]!="supported_relative_plane" or (s.get("reserve_views") or 0)<2:
            decisions.append(row)
            continue
        limits=[]
        for other in base:
            if current["region"]!=other["region"]:
                continue
            cosine=abs(float(np.asarray(current["normal"])@np.asarray(other["normal"])))
            if cosine>=np.cos(np.deg2rad(22)):
                overlap,dist=_overlap(other,current)
                if overlap>=.20:
                    limits.append((overlap,dist,other["id"]))
        agreed=[v for v in limits if v[1]<=.027*span]
        conflicts=[v for v in limits if v[1]>.027*span]
        if agreed:
            overlap,dist,target=max(agreed)
            row.update(decision="same_support_keep_primary",projected_overlap=overlap,
                       normal_gap_fraction=dist/span,primary=target)
        elif conflicts:
            overlap,dist,target=max(conflicts)
            row.update(decision="parallel_overlap_keep_as_alternative",projected_overlap=overlap,
                       normal_gap_fraction=dist/span,primary=target)
        elif current["region"]=="context":
            # Never extend a terrain grade between groups solely from sparse
            # geometrical overlap in pictures of an unknown road datum.
            row["decision"]="keep_context_separate"
        else:
            c=np.asarray(current["vertices"])
            gap=min(np.linalg.norm(c[:,None]-np.asarray(o["vertices"])[None,:],axis=2).min() for o in base)
            if gap>.12*span:
                row["decision"]="unattached_keep_as_alternative"
            else:
                patches.append(current)
                row["decision"]="keep_as_bounded_complement"
            row["sampled_boundary_gap_fraction"]=float(gap/span)
        decisions.append(row)
    return {**primary,"surfaces":patches,"assembly_decisions":decisions,
            "metric_validated":False,"assembly_validated":False}
