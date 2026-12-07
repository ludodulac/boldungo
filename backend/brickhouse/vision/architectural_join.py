"""Finite contacts and an occupancy closure for provisional architectural assemblies."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import numpy as np

from brickhouse.render_inspection import MeshObject


@dataclass(frozen=True)
class FaceEdge:
    face: str
    ensemble: str
    p: tuple[float,float,float]
    q: tuple[float,float,float]
    visibility: str = "visible"  # visible, hypothesized, foreground


def relate_edges(a: FaceEdge, b: FaceEdge, *, tolerance=.02, min_length=.04, angle_deg=10):
    """Align the *interval* on both lines, not merely the intersecting planes.

    Coincident endpoints alone are not a seam; a hidden continuation and a
    foreground occluder may never prove a structural link.
    """
    if (tolerance<=0 or min_length<=0 or not 0<angle_deg<90
            or a.visibility not in {"visible","hypothesized","foreground"}
            or b.visibility not in {"visible","hypothesized","foreground"}):
        raise ValueError("Invalid edge relation settings or visibility")
    p,q,r,s=np.asarray((a.p,a.q,b.p,b.q),float)
    v,w=q-p,s-r
    lv,lw=np.linalg.norm(v),np.linalg.norm(w)
    if not np.isfinite((p,q,r,s)).all() or min(lv,lw)<1e-8:
        raise ValueError("Expected finite non-degenerate edges")
    u=v/lv
    dot=float(np.clip(w@u/lw,-1,1))
    angle=float(np.degrees(np.arccos(abs(dot))))
    ia,ib=sorted(((r-p)@u,(s-p)@u))
    lo,hi=max(0.,ia),min(lv,ib)
    stats=dict(angle_deg=angle,overlap=float(max(0.,hi-lo)),gap=None,
               cross_ensemble=a.ensemble!=b.ensemble)
    if "foreground" in {a.visibility,b.visibility}:
        return dict(stats,state="foreground_not_architecture")
    if angle>angle_deg or hi-lo<min_length:
        return dict(stats,state="separate_in_model")
    probes=p+np.asarray([lo,hi])[:,None]*u
    t=np.clip((probes-r)@w/lw**2,0.,1.)
    gap=float(np.max(np.linalg.norm(probes-(r+t[:,None]*w),axis=1)))
    stats["gap"]=gap
    if gap>tolerance:
        return dict(stats,state="separate_in_model")
    if "hypothesized" in {a.visibility,b.visibility}:
        return dict(stats,state="joined_in_hypothesis_only")
    return dict(stats,state="compatible_bounded_edge_not_structural_proof")


@dataclass(frozen=True)
class CellBox:
    lo: tuple[float,float,float]
    hi: tuple[float,float,float]


def _bounds(b):
    lo,hi=np.asarray(b.lo,float),np.asarray(b.hi,float)
    if lo.shape!=(3,) or hi.shape!=(3,) or not np.isfinite((lo,hi)).all() or min(hi-lo)<=0:
        raise ValueError("Expected a finite ordered 3D cell box")
    return lo,hi


def union_shell(solids, *, empty=(), label="masonry", rgb=(198,187,172)):
    """Union occupied cells and subtract intentional voids. Emit exposed faces.

    This small rectilinear arrangement limits complexity; topology audit still
    flags edge-only contacts as non-manifold rather than inventing a bridge.
    """
    solids,empty=tuple(map(_bounds,solids)),tuple(map(_bounds,empty))
    if not solids:
        raise ValueError("Expected at least one solid")
    axes=[sorted({float(p[k]) for box in (*solids,*empty) for p in box}) for k in range(3)]
    shp=tuple(len(a)-1 for a in axes)
    if np.prod(shp)>24000:
        raise ValueError("Cell arrangement budget exceeded")
    occupied=set()
    for ix in product(*(range(n) for n in shp)):
        c=np.array([(axes[d][i]+axes[d][i+1])/2 for d,i in enumerate(ix)])
        contains=lambda boxes:any(np.all(c>lo) and np.all(c<hi) for lo,hi in boxes)
        if contains(solids) and not contains(empty):
            occupied.add(ix)
    if not occupied:
        raise ValueError("Empty cut removed all occupied material")
    triangles=[]; boundary=[]
    for ix in sorted(occupied):
        for axis in range(3):
            y,z=(axis+1)%3,(axis+2)%3
            for sign in (-1,1):
                neighbor=list(ix);neighbor[axis]+=sign
                if tuple(neighbor) in occupied:
                    continue
                ring=[]
                for ay,az in ((0,0),(1,0),(1,1),(0,1)):
                    steps=list(ix);steps[axis]+=sign>0;steps[y]+=ay;steps[z]+=az
                    ring.append(tuple(axes[d][j] for d,j in enumerate(steps)))
                if sign<0:
                    ring=ring[::-1]
                a,b,c,d=ring
                triangles.extend(((a,b,c),(a,c,d)))
                boundary.append(tuple(ring))
    return MeshObject(label,tuple(triangles),rgb), {
        "occupied_cells":len(occupied), "exterior_quads":len(boundary),
        **shell_audit(triangles)}


def shell_audit(triangles):
    counts={}; direction={}
    faces=list(triangles)
    for face in faces:
        for i in range(3):
            a,b=tuple(face[i]),tuple(face[(i+1)%3])
            key=tuple(sorted((a,b)))
            counts[key]=counts.get(key,0)+1
            direction[key]=direction.get(key,0)+(1 if a<b else -1)
    return dict(boundary_edges=sum(v==1 for v in counts.values()),
                nonmanifold_edges=sum(v>2 for v in counts.values()),
                inconsistent_winding=sum(counts[k]==2 and v!=0 for k,v in direction.items()),
                edge_closed_manifold=bool(counts) and all(v==2 and direction[k]==0 for k,v in counts.items()))


@dataclass(frozen=True)
class BoundedFace:
    id: str
    ensemble: str
    ring: tuple[tuple[float,float,float], ...]
    visibility: str = "visible"


def candidate_face_joins(a: BoundedFace,b: BoundedFace,**criteria):
    """Find compatible boundary intervals; does not extend an infinite plane."""
    def edges(face):
        if len(face.ring)<3:
            raise ValueError("A face needs a finite ring")
        return [FaceEdge(face.id,face.ensemble,p,q,face.visibility)
                for p,q in zip(face.ring,face.ring[1:]+face.ring[:1],strict=True)]
    rows=[]
    for i,first in enumerate(edges(a)):
        for j,second in enumerate(edges(b)):
            result=relate_edges(first,second,**criteria)
            if result["state"] not in {"separate_in_model","foreground_not_architecture"}:
                rows.append(dict(result,edge_indices=(i,j)))
    return sorted(rows,key=lambda x:(-x["overlap"],x["gap"]))
