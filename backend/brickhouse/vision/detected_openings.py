"""Conservative opening cues from actual object proposals in one image.

No crop, target box or prepared question is required from the operator. Boxes
from different views are not fused by ordinal or similarity alone.
"""
from math import isfinite


def _intersection(a, b):
    return max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))


def _area(b):
    return (b[2]-b[0])*(b[3]-b[1])


def _box(candidate, width, height):
    b = candidate.get("box_xyxy", ())
    if len(b) != 4 or not all(isinstance(v, (int,float)) and isfinite(v) for v in b):
        return None
    x0,y0,x1,y1 = b
    b = (max(0.,x0/width),max(0.,y0/height),min(1.,x1/width),min(1.,y1/height))
    return b if b[0]<b[2] and b[1]<b[3] else None


def opening_observations(detections, *, min_score=.30):
    """Return state and observations for infer_architecture.

    A guardrail may hide a sill; its projected overlap never *proves* a
    threshold. Window/door detector disagreements only excite uncertainty.
    A foreground doorway is not automatically associated with the target house.
    """
    objects, observations = {}, []
    for frame in detections["views"]:
        w,h = frame["width"],frame["height"]
        if not (w>0 and h>0):
            raise ValueError("invalid view image size")
        view = "P"+str(frame["view"])
        candidates = []
        for candidate in frame["candidates"]:
            score = candidate["score"]
            if not isinstance(score,(int,float)) or not isfinite(score) or not min_score<=score<=1:
                continue
            b = _box(candidate,w,h)
            if b:
                candidates.append((candidate["role"],b,score))
        rails = [b for role,b,_ in candidates if role=="guardrail"]
        openings = sorted([c for c in candidates if c[0] in {"door","window"}],
                          key=lambda c: (-c[2],c[1],c[0]))
        clusters = []
        for proposal in openings:
            _, b, _ = proposal
            matching = next((items for items in clusters if
                _intersection(items[0][1],b) / (_area(items[0][1])+_area(b)-_intersection(items[0][1],b)) >= .55), None)
            if matching is not None:
                matching.append(proposal)
            else:
                clusters.append([proposal])
        for number, group in enumerate(sorted(clusters, key=lambda g:g[0][1]),1):
            role,b,score = group[0]
            x0,y0,x1,y1 = b
            lo = max(y0, y1-.18*(y1-y0))
            lower = (x0,lo,x1,y1)
            overlap = max((_intersection(lower,r)/_area(lower) for r in rails),default=0.)
            votes = {}
            for variant,_,s in group:
                votes[variant]=max(s,votes.get(variant,0.))
            uncertain = overlap>=.35 or len(votes)>1
            id_ = f"{view}.opening{number}"
            objects[id_]={"family":"opening", "role":role, "detector_role":role,
                          "scope":"single-view proposal; association not established",
                          "photo_region":{"view":view,"bbox":list(b)}}
            if uncertain:
                # The engine needs a localized cue to ask; neutral .5 cannot
                # suppress either door/window or masquerade as a physical measurement.
                observations.append({"object_id":id_,"view":view,"feature":"base_at_walk_level",
                                     "value":.5,"bbox":list(b),"quality":.50,
                                     "measure":{"guard_overlap_at_lower_edge":round(overlap,4),
                                                "label_scores":votes,
                                                "basis":"image-plane boxes, not a confirmed threshold"}})
    return {"objects":objects,"depends_on":{}}, observations
