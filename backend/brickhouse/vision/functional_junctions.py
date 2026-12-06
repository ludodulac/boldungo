"""Refine architectural identity hypotheses with visible incident pixel edges."""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot

from .structural_landmarks import StructuralObservation, semantic_correspondences
from brickhouse.scene.photo_rectification import NormalizedImagePoint


@dataclass(frozen=True)
class JunctionHint:
    """An architectural feature to look for, not an accepted image match.

    A hint may come from the observer, functional photo model or Survey.
    Radius only bounds the search; the returned pixel comes from the line fit.
    """
    observation: StructuralObservation
    pattern: str
    radius: float = .045


def _arms(q, segment):
    x,y=q
    return [(u-x,v-y) for u,v in segment if hypot(u-x,v-y)>=14.]


def _signature_ok(pattern, a,b):
    def vertical(p):
        return p[1]>14 and abs(p[0])<.31*abs(p[1])
    def horizontal(p):
        return abs(p[0])>14 and abs(p[1])<.95*abs(p[0])
    def diagonal(p):
        return abs(p[0])>14 and .08*abs(p[0])<p[1]<.85*abs(p[0])
    if pattern=="gable_peak":
        return diagonal(a) and diagonal(b) and a[0]*b[0]<0
    if pattern in {"eave_turn","opening_head","support_head"}:
        # This is image topology only. The semantic distinction is supplied
        # by the host and relational constraints, not just an L shape.
        return (vertical(a) and horizontal(b)) or (vertical(b) and horizontal(a))
    if pattern=="landing_turn":
        return ((abs(a[1])<.24*abs(a[0]) and .24*abs(b[0])<abs(b[1])<2*abs(b[0]))
                or (abs(b[1])<.24*abs(b[0]) and .24*abs(a[0])<abs(a[1])<2*abs(a[0])))
    raise ValueError(f"Unknown junction pattern {pattern!r}.")


def corroborate_junctions(photo_graphs, hints):
    """Compare local line shapes and propose cross-view identity, never 3D."""
    if len({h.observation.id for h in hints})!=len(hints):
        raise ValueError("Duplicate junction hints.")
    candidates_by_id, chosen, reasons = {}, {}, {}
    for hint in hints:
        obs=hint.observation
        image=photo_graphs[obs.photo_index]
        width,height=image["size"]
        goal=(obs.point.x*width,obs.point.y*height)
        if not 0<hint.radius<=.15:
            raise ValueError("Invalid search radius.")
        radius=hint.radius*max(width,height)
        candidates=[]
        for node in image["graph"]:
            for support in node["support"]:
                x,y=support["intersection"]
                d=hypot(x-goal[0],y-goal[1])
                if d>radius or not (0<=x<width and 0<=y<height):
                    continue
                i,j=support["segments"]
                a,b=(image["segments"][k] for k in (i,j))
                if not any(_signature_ok(hint.pattern,p,q) for p in _arms((x,y),a) for q in _arms((x,y),b)):
                    continue
                candidates.append((d,x,y,[i,j]))
        candidates.sort()
        candidates_by_id[obs.id]=candidates
        if not candidates:
            reasons[obs.id]="no_compatible_line_pair"
            continue
        d,x,y,_=candidates[0]
        if any(other_d-d<3 and hypot(xx-x,yy-y)>8 for other_d,xx,yy,_ in candidates[1:]):
            reasons[obs.id]="ambiguous_line_pairs"
            continue
        chosen[obs.id]=candidates[0]
        reasons[obs.id]="pixel_supported"

    # Reinspect the ambiguous corner using its neighboring corner. The two
    # claims must refer to the same lintel and share one actually measured
    # segment. Being nearer the approximate hint is not enough.
    first_pass=frozenset(chosen)
    for hint in hints:
        obs=hint.observation
        lintel=obs.relations.get("touches")
        if hint.pattern!="opening_head" or reasons[obs.id]!="ambiguous_line_pairs" or not lintel:
            continue
        partners=[p.observation for p in hints if p.pattern=="opening_head" and p.observation.id in first_pass
                  and p.observation.photo_index==obs.photo_index and p.observation.host==obs.host
                  and p.observation.plane==obs.plane and p.observation.relations.get("touches")==lintel
                  and p.observation.relations.get("bounds") != obs.relations.get("bounds")]
        if len(partners)!=1:
            continue
        _,u,v,support=chosen[partners[0].id]
        eligible=[row for row in candidates_by_id[obs.id]
                  if set(row[3]) & set(support) and hypot(row[1]-u,row[2]-v)>=20]
        if len(eligible)==1:
            chosen[obs.id]=eligible[0]
            reasons[obs.id]="pixel_supported_by_common_lintel"

    found,inspection=[],[]
    for hint in hints:
        obs=hint.observation
        row={"id":obs.id,"status":reasons[obs.id]}
        if obs.id in chosen:
            d,x,y,support=chosen[obs.id]
            width,height=photo_graphs[obs.photo_index]["size"]
            precise=obs.model_copy(update={"point":NormalizedImagePoint(x=x/width,y=y/height),"region":None})
            found.append(precise)
            row.update(segments=support,shift_from_hint_scaled_px=round(d,2),
                       candidate_count=len(candidates_by_id[obs.id]))
        inspection.append(row)
    identities=semantic_correspondences(found)
    return {"observations":found,"matches":identities,"inspection":inspection,
            "camera_status":"not_calibrated","geometry_authorization":False}
