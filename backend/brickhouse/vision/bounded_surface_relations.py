"""Finite contacts, not intersections of infinite architectural planes.

Call only for fragments registered to a common 3D frame. A geometric contact
is not evidence that a joint is visible or physically solid. This code never
extends a ring, caps an opening, or fills an occluded area.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import numpy as np

from .oriented_surfaces import Plane, orientation_gap


@dataclass(frozen=True)
class Surface:
    id: str
    frame: str
    outline: tuple
    apertures: tuple = ()
    evidence: str = "inferred"
    views: tuple = ()


def _prepare(s, tol):
    if (not s.id or not s.frame or s.evidence not in
            {"observed","inferred","assumed","occluded","unknown"}):
        raise ValueError("surface needs identity, coordinate frame and evidence")
    rings=[]
    for ring in (s.outline,*s.apertures):
        p=np.asarray(ring,dtype=float)
        if p.ndim!=2 or p.shape[1]!=3 or len(p)<3 or not np.isfinite(p).all():
            raise ValueError("each polygon ring requires >= 3 finite 3D points")
        if np.any(np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1)<=tol):
            raise ValueError("polygon has coincident or unresolved consecutive vertices")
        rings.append(p)
    p=rings[0]; center=p.mean(axis=0)
    _,sigma,v=np.linalg.svd(p-center)
    if len(sigma)<2 or sigma[1]<=tol:
        raise ValueError("outline has no bounded surface")
    normal=v[-1]
    oriented=np.cross(p-center,np.roll(p,-1,axis=0)-center).sum(axis=0)
    if np.linalg.norm(oriented)<=tol**2:
        raise ValueError("outline has zero signed area")
    if normal @ oriented < 0:normal=-normal
    plane=Plane(center,normal)
    if any(plane.residual(r).max()>tol for r in rings):
        raise ValueError("non-planar outline: split it rather than force a fit")
    return plane,rings


def _inside(point, ring_uv):
    x,y=point
    a,b=ring_uv,np.roll(ring_uv,-1,axis=0)
    cross=(a[:,1]>y)!=(b[:,1]>y)
    a,b=a[cross],b[cross]
    return np.count_nonzero(x < a[:,0]+(y-a[:,1])*(b[:,0]-a[:,0])/(b[:,1]-a[:,1]))%2==1


def _support(plane,rings,origin,axis,tol):
    # Work in the aligned 2D coordinates; intersection is v=0.
    ortho=np.cross(plane.normal,axis)
    uv=[np.c_[(p-origin) @ axis,(p-origin) @ ortho] for p in rings]
    events=[]; boundaries=[]
    for r in uv:
        for a,b in zip(r,np.roll(r,-1,axis=0),strict=True):
            za,zb=a[1],b[1]
            fa,fb=abs(za)<=tol,abs(zb)<=tol
            if fa:events.append(a[0])
            if fb:events.append(b[0])
            if fa and fb:
                boundaries.append(tuple(sorted((a[0],b[0]))))
            elif za*zb<0:
                events.append(a[0]+(b[0]-a[0])*(-za)/(zb-za))
    ts=sorted(set(events))
    intervals=[]
    for lo,hi in zip(ts,ts[1:]):
        if hi-lo<=tol:continue
        middle=(lo+hi)/2
        bd=any(l-tol<=middle<=h+tol for l,h in boundaries)
        inside=_inside((middle,0.),uv[0]) and not any(_inside((middle,0.),h) for h in uv[1:])
        if bd or inside:intervals.append((lo,hi,"boundary" if bd else "interior"))
    return intervals


def inspect_surface_seams(surfaces, *, tolerance=.01, angle_tolerance_deg=5):
    """Report straight bounded intersections and uncertain continuations.

    Inputs are ordered simple planar rings (possibly concave), with optional
    non-touching, non-overlapping aperture rings. Output contacts are model
    witnesses; source visibility is never inferred from planarity.
    Seams shorter than 2*tolerance and point touches are not usable witnesses.
    """
    if not np.isfinite(tolerance) or tolerance<=0 or not 0<angle_tolerance_deg<40:
        raise ValueError("invalid distance or orientation tolerance")
    surfaces=tuple(surfaces)
    if len({s.id for s in surfaces})!=len(surfaces):
        raise ValueError("surface identities must be unique")
    prepared={s.id:_prepare(s,tolerance) for s in surfaces}
    out=[]
    for a,b in combinations(sorted(surfaces,key=lambda s:s.id),2):
        row={"a":a.id,"b":b.id,"frame":a.frame if a.frame==b.frame else None,
             "source_evidence":[a.evidence,b.evidence],"source_views":[list(a.views),list(b.views)],
             "source_visibility":"not_inferred","seams":[]}
        if a.frame!=b.frame:
            out.append(row|{"relation":"unregistered"});continue
        pa,ra=prepared[a.id];pb,rb=prepared[b.id]
        angle=orientation_gap(pa.normal,pb.normal)
        row["dihedral_deg"]=angle
        if angle<=angle_tolerance_deg:
            gap=max(float(pa.residual(rb[0]).max()),float(pb.residual(ra[0]).max()))
            out.append(row|{"relation":"coplanar_compatibility_only" if gap<=tolerance else "parallel_or_offset",
                             "max_plane_offset":gap});continue
        axis=np.cross(pa.normal,pb.normal)
        axis/=np.linalg.norm(axis)
        origin=np.linalg.solve(np.stack([pa.normal,pb.normal,axis]),
                               [pa.center@pa.normal,pb.center@pb.normal,0])
        aa=_support(pa,ra,origin,axis,tolerance)
        bb=_support(pb,rb,origin,axis,tolerance)
        for l,h,p in aa:
            for u,v,q in bb:
                low,high=max(l,u),min(h,v)
                if high-low<=2*tolerance:continue
                kind=("boundary_to_boundary" if p==q=="boundary" else
                      "boundary_to_interior" if p!=q else "interior_crossing")
                row["seams"].append({"kind":kind,"start":(origin+low*axis).tolist(),
                                     "end":(origin+high*axis).tolist(),"length":float(high-low)})
        kinds={s["kind"] for s in row["seams"]}
        row["relation"]=(next(iter(kinds)) if len(kinds)==1 else "mixed_incidence" if kinds
                         else "unwitnessed_plane_intersection")
        row["orthogonal_candidate"]=abs(90-angle)<=angle_tolerance_deg
        out.append(row)
    return out
