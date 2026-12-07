"""Classify tested architectural volumes using finite and independent evidence.

No RGB statistic is a free-space measurement. Even a backed recess reported
from two views is a hypothesis about the sampled part of a candidate mouth,
not an assertion that the whole opening or a walkable route has been mapped.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import acos, degrees, isfinite, sqrt

from .architectural_join import CellBox
from .solid_void import DepthWitness, Mouth, inspect_void

Vec3 = tuple[float, float, float]
_KINDS = {"mouth", "front_surface", "back_surface", "exit", "foreground",
          "direction_change", "dark_patch", "unresolved", "clear"}
_EVIDENCE = {"observed", "inferred", "assumed"}
_INDEPENDENCE = {"unverified", "verified"}


@dataclass(frozen=True)
class ViewEvidence:
    """Measurements or observations linked to one candidate region.

    Distinct groups represent physically different source acquisitions, not
    detections, camera crops or fit restarts on the same frame. 'verified'
    independence without directions is explicitly supplied by the caller.
    Depth intervals are signed *inward distance from the mouth*.
    """
    view: str
    group: str
    kind: str
    evidence: str = "inferred"
    tied: bool = False
    direction: Vec3 | None = None
    clear_depth: float | None = None
    stop: tuple[float, float] | None = None
    independence: str = "unverified"
    normal_pair: tuple[Vec3, Vec3] | None = None


@dataclass(frozen=True)
class RayEvidence:
    """A forward ray with a first observed surface/range or free visibility.

    'hit' is a range interval along the normalized ray. An absent hit is
    unknown, not free space, unless 'visible_until' was measured separately.
    An internal hit is not identified as a back wall without surface labeling.
    """
    view: str
    group: str
    origin: Vec3
    direction: Vec3
    hit: tuple[float, float] | None = None
    evidence: str = "inferred"
    tied: bool = False
    surface: str = "unknown"
    visible_until: float | None = None


def _unit(a):
    if len(a) != 3 or not all(isfinite(x) for x in a):
        raise ValueError("Invalid ray or view direction")
    d=sqrt(sum(x*x for x in a))
    if not isfinite(d) or d<=1e-12:
        raise ValueError("Zero or invalid bearing")
    return tuple(x/d for x in a)


def _ray_interval(o, d, box):
    lo,hi=0.,float("inf")
    for p,r,a,b in zip(o,d,box.lo,box.hi,strict=True):
        if abs(r)<1e-12:
            if not a<p<b:
                return None
            continue
        x,y=sorted(((a-p)/r,(b-p)/r))
        lo,hi=max(lo,x),min(hi,y)
        if hi<=lo:
            return None
    return lo,hi


def _valid_interval(value):
    return len(value)==2 and all(isfinite(x) for x in value) and 0<=value[0]<=value[1]


def _to_views(ray, mouth, depth, tol):
    if (len(ray.origin)!=3 or not all(isfinite(v) for v in ray.origin)
        or ray.surface not in {"unknown","front_surface","back_surface","exit","foreground"}
        or ray.hit is not None and not _valid_interval(ray.hit)
        or ray.visible_until is not None and (not isfinite(ray.visible_until) or ray.visible_until<0)
        or ray.hit is not None and ray.visible_until is not None and ray.visible_until>ray.hit[0]):
        raise ValueError("Invalid ray evidence")
    d=_unit(ray.direction)
    a=mouth.axis
    inward=d[a]*mouth.inward
    t0=(mouth.plane-ray.origin[a])/d[a] if inward>1e-9 else -1.
    common=dict(view=ray.view,group=ray.group,evidence=ray.evidence,tied=ray.tied,direction=d)
    if t0<=0:
        return [ViewEvidence(kind="unresolved",**common)]
    boundary=tuple(ray.origin[k]+t0*d[k] for k in range(3))
    if not (mouth.lateral[0]+tol < boundary[1-a] < mouth.lateral[1]-tol
            and mouth.elevation[0]+tol < boundary[2] < mouth.elevation[1]-tol):
        return [ViewEvidence(kind="unresolved",**common)]
    clip=_ray_interval(ray.origin,d,mouth.prism(depth))
    if clip is None:
        return [ViewEvidence(kind="unresolved",**common)]
    cap=max(0.,(clip[1]-t0)*inward)
    # A thin clipped beam or a grazing ray is not a test of the volume.
    if cap<=tol:
        return [ViewEvidence(kind="unresolved",**common)]
    if ray.hit and ray.hit[1] < t0-tol/inward:
        return [ViewEvidence(kind="foreground",**common)]
    if ray.hit and ray.surface=="front_surface" and all(abs(t-t0)*inward<=tol for t in ray.hit):
        return [ViewEvidence(kind="front_surface",**common)]
    evidence=[]
    free_end = ray.hit[0] if ray.hit else ray.visible_until
    clear=min(cap,(free_end-t0)*inward) if free_end is not None else 0.
    if clear>tol:
        evidence.append(ViewEvidence(kind="clear",clear_depth=clear,**common))
    # A verified back-plane intersection beyond the tested prism can confirm
    # free space locally, but does not map a backing inside this candidate.
    if ray.hit and ray.surface=="back_surface" and ray.hit[0]>t0+tol/inward and ray.hit[1]<=clip[1]+1e-9:
        evidence.append(ViewEvidence(kind="back_surface",clear_depth=clear,
                                     stop=tuple((t-t0)*inward for t in ray.hit),**common))
    if ray.surface=="exit" and clear>=depth-tol:
        evidence.append(ViewEvidence(kind="exit",clear_depth=clear,**common))
    return evidence or [ViewEvidence(kind="unresolved",**common)]


def _angle(a,b, *, unoriented=False):
    dot=sum(x*y for x,y in zip(_unit(a),_unit(b),strict=True))
    return degrees(acos(max(-1.,min(1.,abs(dot) if unoriented else dot))))


def _diverse(rows, minimum_angle):
    for a,b in combinations(rows,2):
        if a.group==b.group or a.view==b.view:
            continue
        if a.direction is not None and b.direction is not None:
            if _angle(a.direction,b.direction)>=minimum_angle:
                return True
        elif a.independence==b.independence=="verified":
            return True
    return False


def classify_volume(mouth: Mouth, depth: float, *, views=(), rays=(), masonry=(),
                    tolerance=.01, min_view_angle_deg=8, min_turn_angle_deg=12):
    """Report a state and supported alternatives; never construct or carve.

    Most precise role claims need physically diverse evidence. A single
    geometrically clear ray can evidence only a tested sample of an aperture.
    A foreground hit blocks evidence for what lies behind it, not evidence
    that the candidate itself is solid. Absence of evidence stays unknown.
    """
    if not isfinite(tolerance) or tolerance<=0 or not 0<min_view_angle_deg<180 or not 0<min_turn_angle_deg<90:
        raise ValueError("Invalid volume inference thresholds")
    mouth.prism(depth)
    observations = list(views)
    for r in rays:
        observations.extend(_to_views(r,mouth,depth,tolerance))
    for w in observations:
        if (not w.view or not w.group or w.kind not in _KINDS or w.evidence not in _EVIDENCE
            or w.independence not in _INDEPENDENCE or w.stop is not None and not _valid_interval(w.stop)
            or w.clear_depth is not None and (not isfinite(w.clear_depth) or w.clear_depth<0)):
            raise ValueError("Invalid candidate view evidence")
        if w.direction is not None:
            _unit(w.direction)
        if w.normal_pair is not None:
            if len(w.normal_pair)!=2:
                raise ValueError("An orientation change needs two plane normals")
            _angle(*w.normal_pair,unoriented=True)
    valid = [w for w in observations if w.tied and w.evidence!="assumed" and
             w.kind not in {"dark_patch","unresolved"}]
    foreground_views={w.view for w in valid if w.kind=="foreground"}
    usable=[w for w in valid if w.kind!="foreground" and w.view not in foreground_views]
    by_kind={kind:[w for w in usable if w.kind==kind] for kind in _KINDS}
    clear=[w for w in usable if w.kind in {"mouth","back_surface","exit","clear"} and
           w.clear_depth is not None and w.clear_depth>tolerance]
    stops=[w for w in by_kind["back_surface"] if w.stop is not None and w.stop[0]>tolerance]
    exits=[w for w in by_kind["exit"] if w in clear and w.clear_depth>=depth-tolerance]
    checked = inspect_void(mouth,depth,list(masonry),[
        DepthWitness(w.group,w.clear_depth if w in clear else None,
                     w.stop if w in stops else None,w in exits,True)
        for w in usable if w in clear or w in stops or w in exits
    ])
    robust_front = _diverse(by_kind["front_surface"],min_view_angle_deg)
    robust_stops = _diverse(stops,min_view_angle_deg)
    robust_exits = _diverse(exits,min_view_angle_deg)
    turn_rows = [w for w in by_kind["direction_change"] if
                 (w.normal_pair is not None and _angle(*w.normal_pair,unoriented=True)>=min_turn_angle_deg)
                 or (w.normal_pair is None and w.independence=="verified")]
    robust_turn = _diverse(turn_rows,min_view_angle_deg)
    bounds = checked["depth_interval"] if robust_stops else None
    if not robust_stops:
        checked["model_too_deep"]=False
        checked["depth_interval"]=None
        if checked["photo_depth"]=="bounded":
            checked["photo_depth"]="unknown"
    if not robust_exits and checked["photo_depth"]=="exit_observed_route_unverified":
        checked["photo_depth"]="unknown"

    contradiction = checked["photo_depth"]=="conflicting_evidence" or (robust_front and bool(clear))
    if contradiction:
        status="conflicting_evidence"
    elif robust_stops and bool(clear) and bounds is not None:
        status="niche"
    elif robust_exits:
        status="passage_candidate"
    elif clear:
        status="aperture_evidenced"
    elif robust_front:
        status="solid_surface_evidenced"
    elif robust_turn:
        status="orientation_change_candidate"
    elif foreground_views:
        status="occluded"
    else:
        status="unknown"

    best = None
    if status in {"niche","passage_candidate"}:
        seeds=stops if status=="niche" else exits
        best="observed" if _diverse([w for w in seeds if w.evidence=="observed"],min_view_angle_deg) else "inferred"
        if status=="niche" and not any(w.evidence=="observed" for w in clear):
            best="inferred"
    elif status in {"solid_surface_evidenced","aperture_evidenced","orientation_change_candidate","occluded"}:
        seeds=(by_kind["front_surface"] if robust_front else clear if clear else
               turn_rows if robust_turn else
               [w for w in valid if w.kind=="foreground"])
        best=("observed" if any(w.evidence=="observed" for w in seeds) else "inferred")
        if status in {"solid_surface_evidenced","orientation_change_candidate"} and not _diverse(
                [w for w in seeds if w.evidence=="observed"],min_view_angle_deg):
            best="inferred"

    return {
        "classification":status,
        "evidence":best,
        "observed_scope":"only tested rays or features; no full volume, traversability or structural certification",
        "alternatives": {
            "solid": "competing" if robust_front else "unresolved",
            "backed_recess": "competing" if stops else "unresolved",
            "through_passage": "competing" if exits else "unresolved",
            "change_of_orientation": "competing" if by_kind["direction_change"] else "unresolved",
        },
        "visible_groups":sorted({w.group for w in usable}),
        "occluded_views":sorted(foreground_views),
        "nonvoting_dark_views":sorted({w.view for w in observations if w.kind=="dark_patch"}),
        "independence": {"front":robust_front,"stops":robust_stops,"exits":robust_exits,
                         "orientation":robust_turn,"clear":_diverse(clear,min_view_angle_deg)},
        "sample_turn_angles_deg":[_angle(*w.normal_pair,unoriented=True)
                                  for w in turn_rows if w.normal_pair is not None],
        "depth_check":checked,
    }
