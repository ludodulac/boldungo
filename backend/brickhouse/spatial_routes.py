"""Finite oriented surface and pedestrian-route inspection in an existing scene.

Unlike the stair route planner, this inspector does not choose a route or infer
its walkable levels. It checks a proposed route (including inspect_stairs()
segments) against bounded planes, rather than inflated axis-aligned obstacle
boxes. All inputs share units; outputs are not survey or accessibility claims.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import cos, isfinite, radians
from typing import Sequence

import numpy as np

XYZ = tuple[float, float, float]
_OCCUPANCY = {"solid", "void", "occluded", "unknown"}
_EVIDENCE = {"observed", "deduced", "assumed", "unknown"}
_WALKABLE = {"ground", "floor", "landing", "deck", "tread", "ramp", "threshold"}
_EPS = 1e-10


@dataclass(frozen=True)
class SurfacePatch:
    """Ordered finite convex face; exterior normal follows vertex winding.

    Triangulate concave meshes into convex faces before adapting. A void patch
    is evidence, not a Boolean cutting tool. A named void never subtracts a
    wall whose explicit modeled boundary still covers an opening.
    """
    id: str
    role: str
    vertices: tuple[XYZ, ...]
    occupancy: str
    evidence: str
    source: str


@dataclass(frozen=True)
class RouteLeg:
    role: str
    start: XYZ
    end: XYZ


@dataclass(frozen=True)
class _Plane:
    patch: SurfacePatch
    vertices: np.ndarray
    anchor: np.ndarray
    normal: np.ndarray
    origin: np.ndarray
    inward: np.ndarray


def _positive(x, name):
    if isinstance(x, bool) or not isfinite(x) or x <= 0:
        raise ValueError(f"{name} must be finite and positive")


def _xyz(x):
    p = np.asarray(x, dtype=float)
    if p.shape != (3,) or not np.isfinite(p).all():
        raise ValueError("expected three finite coordinates")
    return p


def _plane(patch, tol):
    if not isinstance(patch, SurfacePatch):
        raise ValueError("expected SurfacePatch")
    if any(not isinstance(s, str) or not s.strip() for s in (patch.id, patch.role, patch.source)):
        raise ValueError("surface id, role and provenance source are required")
    if patch.occupancy not in _OCCUPANCY or patch.evidence not in _EVIDENCE:
        raise ValueError("unrecognized surface occupancy or evidence")
    if len(patch.vertices) < 3:
        raise ValueError("surface requires at least three boundary vertices")
    v = np.stack([_xyz(x) for x in patch.vertices])
    extent = float(np.max(np.linalg.norm(v-v[0], axis=1)))
    if extent <= tol:
        raise ValueError("degenerate surface")
    # Keep cancellation small even if the supplied world origin is far away.
    local = v-v[0]
    normal = np.cross(local, np.roll(local, -1, axis=0)).sum(axis=0)
    area2 = float(np.linalg.norm(normal))
    if area2 <= tol*extent:
        raise ValueError("degenerate surface or invalid winding")
    normal /= area2
    if np.max(np.abs(local @ normal)) > tol:
        raise ValueError("nonplanar surface")
    # Snap noise within declared geometric tolerance back onto the plane.
    v = v - (local@normal)[:, None]*normal
    edge = np.roll(v, -1, axis=0)-v
    sizes = np.linalg.norm(edge, axis=1)
    if np.min(sizes) <= tol or any(np.linalg.norm(v[i]-v[j]) <= tol
                                  for i in range(len(v)) for j in range(i)):
        raise ValueError("repeated or degenerate boundary vertex")
    inward = np.cross(normal, edge/sizes[:, None])
    side = np.einsum("ijk,ik->ij", v[None,:,:]-v[:,None,:], inward)
    if np.min(side) < -tol:
        raise ValueError("surface boundary must be convex and consistently ordered")
    return _Plane(patch,v,v[0],normal,v,inward)


def _trim_interval(interval, values, min_value=0., eps=_EPS):
    """Clip closed parametric interval to linear inequalities v0+t*(v1-v0)≥b."""
    lo, hi = interval
    for v0, v1 in values:
        dv = v1-v0
        if abs(dv) <= eps:
            if v0 < min_value-eps:
                return None
            continue
        limit = (min_value-v0)/dv
        if dv > 0:
            lo = max(lo, limit)
        else:
            hi = min(hi, limit)
        if lo > hi+eps:
            return None
    if lo > hi:
        lo = hi = (lo+hi)*.5
    return lo, hi


def _polygon_clip(poly, n, origin, level=0.):
    """Cut ordered convex polygon by dot(normal, vertex-origin)≥level."""
    if len(poly) == 0:
        return []
    out = []
    previous = poly[-1]
    a = float((previous-origin)@n)-level
    for current in poly:
        b = float((current-origin)@n)-level
        if (a >= -_EPS) != (b >= -_EPS) and abs(a-b) > _EPS:
            out.append(previous+np.clip(a/(a-b),0.,1.)*(current-previous))
        if b >= -_EPS:
            out.append(current)
        previous,a = current,b
    return out


def _clean_vertices(points, tol):
    unique = []
    for p in points:
        if not any(np.linalg.norm(p-q) <= tol for q in unique):
            unique.append(p)
    return unique


def _edge_depth(p, point):
    return float(np.min(np.einsum("ij,ij->i",point-p.origin,p.inward)))


def _interval_for_line(p, q, d, tol):
    v0 = np.einsum("ij,ij->i",q-p.origin,p.inward)
    vd = p.inward@d
    return _trim_interval((-np.inf,np.inf),zip(v0,v0+vd,strict=True),-tol)


def surface_relation(first: SurfacePatch, second: SurfacePatch, *,
                     tolerance: float = 1e-6) -> dict:
    """Inspect finite seam, T-contact, crossing, overlap or uncertainty."""
    _positive(tolerance,"tolerance")
    a,b = (_plane(p,tolerance) for p in (first,second))
    if a.patch.id == b.patch.id:
        raise ValueError("two different surface ids are needed")
    meta = dict(first=a.patch.id,second=b.patch.id,
                provenance=[dict(occupancy=p.patch.occupancy,evidence=p.patch.evidence,
                                 source=p.patch.source,normal=p.normal.tolist()) for p in (a,b)])
    if any(p.patch.occupancy in ("unknown","occluded") or p.patch.evidence=="unknown" for p in (a,b)):
        return dict(**meta,kind="unknown",witness=[])
    if any(p.patch.occupancy != "solid" for p in (a,b)):
        return dict(**meta,kind="not_a_solid_contact",witness=[])
    d = np.cross(a.normal,b.normal)
    nd = float(np.linalg.norm(d))
    if nd <= 1e-9:
        gap = abs(float((b.anchor-a.anchor)@a.normal))
        if gap > tolerance:
            return dict(**meta,kind="parallel_separate",witness=[],plane_gap=gap)
        poly = list(b.vertices-((b.vertices-a.anchor)@a.normal)[:,None]*a.normal)
        # Exact boundary clipping distinguishes shared edge from overlap. A
        # tiny modeling separation is allowed for the planes, not for area.
        for n,o in zip(a.inward,a.origin,strict=True):
            poly=_polygon_clip(poly,n,o)
        v=np.asarray(_clean_vertices(poly,tolerance))
        if len(v) >= 3:
            u=v-v[0]
            area=float(abs(np.cross(u,np.roll(u,-1,axis=0)).sum(axis=0)@a.normal)*.5)
            if area > tolerance**2:
                return dict(**meta,kind="coplanar_overlap",witness=v.tolist(),area=area)
        if len(v) >= 2:
            i,j=max(((i,j) for i in range(len(v)) for j in range(i)),key=lambda ij:np.linalg.norm(v[ij[0]]-v[ij[1]]))
            return dict(**meta,kind="shared_edge",witness=[v[i].tolist(),v[j].tolist()])
        return dict(**meta,kind="point_contact" if len(v) else "coplanar_separate",witness=v.tolist())
    d /= nd
    # q lies on the intersection line; using a.anchor as origin is numerically stable.
    q = a.anchor + np.cross(d,a.normal)*float((b.anchor-a.anchor)@b.normal)/nd
    intervals=[_interval_for_line(p,q,d,tolerance*.05) for p in (a,b)]
    if None in intervals:
        return dict(**meta,kind="finite_separate",witness=[])
    lo=max(x[0] for x in intervals)
    hi=min(x[1] for x in intervals)
    if hi < lo-tolerance*.1:
        return dict(**meta,kind="finite_separate",witness=[])
    mid=q+(lo+hi)*.5*d
    if hi-lo<=tolerance:
        return dict(**meta,kind="point_contact",witness=[mid.tolist()])
    boundaries=sum(_edge_depth(p,mid)<=tolerance for p in (a,b))
    kind=("crossing","tee_contact","shared_edge")[boundaries]
    return dict(**meta,kind=kind,witness=[(q+lo*d).tolist(),(q+hi*d).tolist()])


def _sweep_planes(a,b,radius,height,skin):
    # Minkowski sum of a square horizontal section/vertical body and [a,b]:
    # a zonotope. Its facet normals are perpendicular to pairs of generators.
    axes=np.eye(3)
    deltas=[*axes,b-a]
    middle=(a+b)*.5+np.array((0.,0.,(height+skin)*.5))
    gen=[axes[0]*radius,axes[1]*radius,axes[2]*(height-skin)*.5,(b-a)*.5]
    for i,di in enumerate(deltas):
        for dj in deltas[:i]:
            n=np.cross(di,dj)
            norm=float(np.linalg.norm(n))
            if norm<=_EPS:
                continue
            n/=norm
            h=sum(abs(float(x@n)) for x in gen)
            yield n,middle,-h
            yield -n,middle,-h


def _swept_patch(a,b,p,radius,height,skin):
    poly=p.vertices
    for n,c,h in _sweep_planes(a,b,radius,height,skin):
        poly=_polygon_clip(poly,n,c,h)
        if len(poly)==0:
            return []
    return _clean_vertices(poly,skin*.1)


def _support_span(a,b,plane,tol,max_slope):
    n=plane.normal
    if abs(n[2]) < max_slope:
        return None
    f = float((a-plane.anchor)@n)/n[2]
    g = float((b-plane.anchor)@n)/n[2]
    ap,bp=a.copy(),b.copy()
    ap[2]-=f
    bp[2]-=g
    xa=np.einsum("ij,ij->i",ap-plane.origin,plane.inward)
    xb=np.einsum("ij,ij->i",bp-plane.origin,plane.inward)
    return _trim_interval((0.,1.),[(f,g),(-f,-g),*zip(xa,xb,strict=True)],-tol)


def _coverage(intervals,tolerance):
    current=0.
    gaps=[]
    for lo,hi in sorted(intervals):
        if lo > current+tolerance:
            gaps.append([current,lo])
        current=max(current,hi)
    if current < 1.-tolerance:
        gaps.append([current,1.])
    return gaps


def route_legs_from_stairs(report, *, tolerance=1e-8):
    """Adapt spatial_stairs.inspect_stairs() output without planning it twice."""
    _positive(tolerance,"tolerance")
    return [RouteLeg(row["role"],tuple(a),tuple(b))
            for row in report.get("route", ())
            for a,b in [(_xyz(row["start"]),_xyz(row["end"]))]
            if np.linalg.norm(a-b)>tolerance]


def inspect_route(legs: Sequence[RouteLeg], patches: Sequence[SurfacePatch], *,
                  radius: float, headroom: float, max_riser: float,
                  model_complete: bool = False, start_region_free: bool = False,
                  tolerance: float = 1e-5, max_floor_slope_deg: float = 45.,
                  floor_transition_allowance: float = 0.) -> dict:
    """Verify one named path, not route search, by exact finite face clipping.

    Support is checked continuously along center and two lateral traces.
    Stationary risers need supported endpoints and bounded rise. Candidate
    walkable patches that supply route support may intersect the moving feet;
    other solid faces are collisions, even if they lie over a named void.
    The body envelope uses a conservative world-axis square footprint.
    An optional, unit-relative near-foot allowance is applied only to
    known modeled walks (e.g., a ramp toe), never walls or unknown faces.
    It cannot compensate for a support gap or remove head/chest collisions.
    """
    for x,n in ((radius,"radius"),(headroom,"headroom"),(max_riser,"max_riser"),
                (tolerance,"tolerance"),(max_floor_slope_deg,"max_floor_slope_deg")):
        _positive(x,n)
    if not legs or headroom<=tolerance or radius <= tolerance or max_floor_slope_deg>=90:
        raise ValueError("invalid route or relative clearance dimensions")
    if (not np.isfinite(floor_transition_allowance) or not
            0 <= floor_transition_allowance <= max_riser or floor_transition_allowance >= headroom):
        raise ValueError("invalid near-foot allowance")
    if type(model_complete) is not bool or type(start_region_free) is not bool:
        raise ValueError("completion/free-space flags must be booleans")
    max_slope=cos(radians(max_floor_slope_deg))
    ps=[_plane(s,tolerance) for s in patches]
    if len(set(p.patch.id for p in ps))!=len(ps):
        raise ValueError("duplicate surface ids")
    plans=[]
    for l in legs:
        if not isinstance(l,RouteLeg) or not isinstance(l.role,str) or not l.role.strip():
            raise ValueError("expected RouteLeg with a role")
        a,b=_xyz(l.start),_xyz(l.end)
        delta=b-a
        dn=float(np.linalg.norm(delta[:2]))
        if np.linalg.norm(delta)<=tolerance:
            raise ValueError("route legs must have nonzero length")
        plans.append((l.role,a,b,delta,dn))

    issues=[]
    audit=[]
    for i,(role,a,b,d,xylen) in enumerate(plans):
        def warn(code,*,status=None,**meta):
            issues.append(dict(leg=i,code=code,status=status or ("blocked" if model_complete else "unknown"),**meta))
        if i and np.linalg.norm(a-plans[i-1][2])>tolerance:
            warn("discontinuous_route",status="blocked")
        support=set()
        supporting_intervals={}
        is_riser=role=="riser"
        if is_riser and (xylen>tolerance or abs(d[2])>max_riser+tolerance):
            warn("incompatible_riser",status="blocked")
        if not is_riser and xylen<=tolerance:
            warn("untyped_vertical_transition",status="blocked")
        refer=d
        if xylen<=tolerance:
            neighbors=[k for k in (i+1,i-1) if 0<=k<len(plans) and plans[k][4]>tolerance]
            if not neighbors:
                warn("riser_width_direction_unknown",status="unknown")
            else:
                refer=plans[neighbors[0]][3]
        nx=np.linalg.norm(refer[:2])
        lateral=np.array((-refer[1],refer[0],0.))*radius/nx if nx>tolerance else np.zeros(3)
        uncovered=[]
        unresolved_uncovered=[]
        length=float(np.linalg.norm(d))
        def gaps(intervals):
            if is_riser:
                return [end for end in (0.,1.) if not any(lo<=end+_EPS and hi>=end-_EPS for lo,hi in intervals)]
            return _coverage(intervals,tolerance/length)
        for offset in (-lateral,np.zeros(3),lateral):
            traced=[]
            possible=[]
            for p in ps:
                if p.patch.occupancy=="void" or p.patch.role not in _WALKABLE:
                    continue
                interval=_support_span(a+offset,b+offset,p,tolerance,max_slope)
                if interval is not None:
                    support.add(p.patch.id)
                    if p.patch.occupancy=="solid" and p.patch.evidence!="unknown":
                        traced.append(interval)
                        supporting_intervals.setdefault(p.patch.id,[]).append(interval)
                    possible.append(interval)
            uncovered.append(gaps(traced))
            unresolved_uncovered.append(gaps(possible))
        if any(uncovered):
            if any(unresolved_uncovered):
                warn("walkable_support_gap",uncovered=uncovered,even_with_uncertainty=unresolved_uncovered)
            else:
                warn("support_evidence_unknown",status="unknown",uncovered=uncovered)
        contact=[]
        # Feet may straddle a selected tread edge at an explicit riser. Only
        # supporting faces for this or adjacent explicit riser legs are exempt;
        # walkable geometry elsewhere, e.g. a balcony overhead, still blocks.
        for p in ps:
            if p.patch.occupancy=="void":
                continue
            ints=supporting_intervals.get(p.patch.id,[])
            if ints and (is_riser or any(lo<=tolerance/length and hi>=1.-tolerance/length for lo,hi in ints)):
                continue
            # A surrounding body legitimately overhangs its next/previous
            # tread within one source-supported riser transition.
            stepping=False
            if (p.patch.role in _WALKABLE and p.patch.occupancy=="solid" and
                p.patch.evidence!="unknown"):
                for j in (i-1,i+1):
                    if 0<=j<len(plans) and plans[j][0]=="riser":
                        _,q,r,_,_=plans[j]
                        interval=_support_span(q,r,p,tolerance,max_slope)
                        if (interval is not None and
                            (interval[0]<=_EPS or interval[1]>=1.-_EPS) and
                            (i==j-1 and np.linalg.norm(b-q)<=tolerance or
                             i==j+1 and np.linalg.norm(a-r)<=tolerance)):
                            stepping=True
            if stepping:
                continue
            walk_contact=(p.patch.role in _WALKABLE and p.patch.occupancy=="solid" and p.patch.evidence!="unknown")
            skin=max(tolerance,floor_transition_allowance) if walk_contact else tolerance
            hit=_swept_patch(a,b,p,radius,headroom,skin)
            if not hit:
                continue
            cert=p.patch.occupancy=="solid" and p.patch.evidence!="unknown"
            code=("insufficient_headroom" if abs(p.normal[2])>=.55 else "body_envelope_collision") if cert else "unresolved_body_envelope"
            where=np.mean(hit,axis=0)
            warn(code,status="blocked" if cert else "unknown",surface=p.patch.id,evidence=p.patch.evidence,
                 source=p.patch.source,witness=where.tolist())
            contact.append(p.patch.id)
        audit.append(dict(leg=i,role=role,support_ids=sorted(support),uncovered=uncovered,
                          envelope_surface_ids=contact))
    if not model_complete:
        issues.append(dict(code="unmodeled_surroundings",status="unknown"))
    if not start_region_free:
        issues.append(dict(code="starting_region_not_verified_free",status="unknown"))
    verdict=("blocked" if any(q["status"]=="blocked" for q in issues) else
             "unknown" if issues else "modeled_route_clear")
    return dict(status=verdict,legs=audit,issues=issues,floor_transition_allowance=floor_transition_allowance,
                surface_provenance={p.patch.id:dict(role=p.patch.role,occupancy=p.patch.occupancy,
                    evidence=p.patch.evidence,source=p.patch.source) for p in ps},
                scope="finite modeled surfaces and stated route, not evidence of real-world clearance or code compliance")
