"""Conservative pixel proposals and semantic identity checks (no Survey promotion)."""
from __future__ import annotations

from itertools import combinations
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from brickhouse.scene.photo_rectification import NormalizedImagePoint
from brickhouse.survey.models import NormalizedImageRegion
from .multiview import IdentityCandidate, IdentityStatus, CertaintyLevel


class StructuralObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1,max_length=100)
    photo_index: int = Field(ge=1)
    family: Literal["wall", "window", "roof", "terrace", "stair", "parapet", "support", "opening", "unknown"]
    function: Literal["enclose", "daylight", "weather_cover", "platform", "level_transfer",
                      "edge_protection", "bearing", "passage", "unknown"]
    part: Literal["corner", "edge", "center", "head", "foot", "junction"]
    host: str | None = None  # scene/Survey object hypothesis, not a local pixel ID
    plane: str | None = None
    relations: dict[str, str] = Field(default_factory=dict,max_length=12)
    point: NormalizedImagePoint
    region: NormalizedImageRegion | None = None

    @model_validator(mode="after")
    def check_localization(self):
        r=self.region
        if r and not (r.x0<=self.point.x<=r.x1 and r.y0<=self.point.y<=r.y1):
            raise ValueError("Point falls outside its evidence region.")
        return self


def semantic_correspondences(observations):
    """Match only reciprocal unique identities with explicit spatial support.

    Relations must refer to shared architectural anchors, not relative screen
    positions. Results can guide investigation but cannot enter the explicit
    landmark-to-camera bridge without independent identity verification.
    """
    pairs = []
    ids = {x.id for x in observations}
    if len(ids) != len(observations):
        raise ValueError("Duplicate observation IDs.")
    options = {}
    for a,b in combinations(observations,2):
        if a.photo_index==b.photo_index or a.family=="unknown" or (a.family,a.part)!=(b.family,b.part):
            continue
        if a.function!=b.function and "unknown" not in (a.function,b.function):
            continue
        if not a.host or a.host!=b.host or (a.plane and b.plane and a.plane!=b.plane):
            continue
        shared = a.relations.keys() & b.relations.keys()
        if any(a.relations[k]!=b.relations[k] for k in shared):
            continue
        # Two *distinct* spatial anchors, rather than duplicated labels.
        anchors=set(a.relations[k] for k in shared)-{a.host}
        if len(anchors)<2:
            continue
        score=len(anchors)+int(bool(a.plane and a.plane==b.plane))
        rows=((a,b),(b,a))
        for x,y in rows:
            options.setdefault((x.id,y.photo_index),[]).append((score,y.id))
        pairs.append((a,b,score,sorted(anchors)))
    result=[]
    for a,b,score,anchors in pairs:
        if all(sum(s>=score for s,_ in options[k])==1
               for k in ((a.id,b.photo_index),(b.id,a.photo_index))):
            result.append({"candidate":IdentityCandidate(id=f"{a.id}|{b.id}",observation_ids=[a.id,b.id],
                               status=IdentityStatus.LIKELY_SAME,certainty=CertaintyLevel.PLAUSIBLE,
                               corroborating_photo_indexes=sorted([a.photo_index,b.photo_index])),
                           "anchors":anchors,"independent_verification_required":True})
    return result


def detect_dark_apertures(gray):
    """Propose compact dark openings across several intensity thresholds.

    Local rectangularity is only a cue; a silhouette is not a window.
    The repeated arrangement or a semantically identified host is needed.
    """
    import cv2
    import numpy as np

    if not isinstance(gray,np.ndarray) or gray.dtype!=np.uint8 or gray.ndim!=2 or min(gray.shape)<64:
        raise ValueError("Expected uint8 grayscale image.")
    scale=min(1.,800/max(gray.shape))
    image=cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    h,w=image.shape
    rows=[]
    for factor in (.45,.58,.72,.84):
        t=float(np.median(image))*factor
        mask=cv2.morphologyEx(np.uint8(image<t)*255,cv2.MORPH_CLOSE,np.ones((9,7),np.uint8))
        for c in cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0]:
            x,y,b,d=cv2.boundingRect(c)
            if not (x>1 and y>1 and x+b<w-1 and y+d<h-1 and .025<b/w<.50 and .025<d/h<.30):
                continue
            fill=cv2.contourArea(c)/(b*d)
            if fill>=.56 and .40<=b/d<=2.6:
                rows.append(dict(box=(x/w,y/h,(x+b)/w,(y+d)/h),fill=fill,threshold=factor))
    def iou(a,b):
        x1,y1,x2,y2=a
        u1,v1,u2,v2=b
        common=max(0,min(x2,u2)-max(x1,u1))*max(0,min(y2,v2)-max(y1,v1))
        return common/max(1e-10,(x2-x1)*(y2-y1)+(u2-u1)*(v2-v1)-common)
    merged=[]
    for row in sorted(rows,key=lambda a:-a["fill"]):
        duplicate=next((x for x in merged if iou(x["box"],row["box"])>.48),None)
        if duplicate:
            duplicate["support"].add(row["threshold"])
            continue
        merged.append(dict(box=row["box"],fill=row["fill"],support={row["threshold"]}))
    return [dict(box=r["box"],fill=r["fill"],threshold_count=len(r["support"])) for r in merged[:40]]


def repeated_window_grid(points):
    """Propose an unambiguous two-column, two-row grid in a rectified plane.

    Order = upper left, upper right, lower left, lower right. No semantic
    identity is assigned by color alone. Repeated layouts are left unresolved.
    """
    scored=[]
    for group in combinations(points,4):
        a,b,c,d=sorted(group,key=lambda p:p["center"][1])
        a,b=sorted((a,b),key=lambda p:p["center"][0])
        c,d=sorted((c,d),key=lambda p:p["center"][0])
        ax,ay=a["center"];bx,by=b["center"];cx,cy=c["center"];dx,dy=d["center"]
        if min(bx-ax, dx-cx)<.19 or min(cy-ay,dy-by)<.17:
            continue
        err=abs(ay-by)+abs(cy-dy)+abs(ax-cx)+abs(bx-dx)
        widths=[p["width"] for p in (a,b,c,d)]
        heights=[p["height"] for p in (a,b,c,d)]
        if err>.13 or min(widths)<.055 or min(heights)<.07 or max(widths)>1.65*min(widths) or max(heights)>1.65*min(heights):
            continue
        variation=(max(widths)-min(widths))+(max(heights)-min(heights))
        support=sum(p["threshold_count"] for p in (a,b,c,d))
        scored.append((err+.4*variation-.009*support,(a,b,c,d)))
    scored.sort(key=lambda t:t[0])
    if not scored or (len(scored)>1 and scored[1][0]-scored[0][0]<.025):
        return None
    return scored[0][1]


def discover_structural_landmarks(photos, *, client, model):
    """Opt-in image interpretation and auditable candidate matching.

    A caller must authorize images for this provider. Output stays unverified;
    no coordinates or claims cross into the explicit geometry bridge.
    """
    import json
    from .openai_provider import MAX_VISION_PHOTOS, _data_url

    class Investigation(BaseModel):
        model_config=ConfigDict(extra="forbid")
        observations: list[StructuralObservation] = Field(max_length=100)

    if not model.strip() or not 1<=len(photos)<=MAX_VISION_PHOTOS:
        raise ValueError("Invalid model or image count.")
    if (any(not p.content or p.media_type not in {"image/jpeg","image/png","image/webp"} for p in photos)
            or sum(len(p.content) for p in photos)>30_000_000):
        raise ValueError("Image type or byte budget exceeded.")
    inputs=[]
    for i,photo in enumerate(photos,1):
        inputs.extend(({"type":"input_text","text":f"Photo {i}"},
                       {"type":"input_image","image_url":_data_url(photo),"detail":"high"}))
    result=client.responses.create(
        model=model,
        instructions=("Look for stationary architectural junctions in every indexed photograph, including "
                      "wall corners, window frames, roof and eave corners, edges of terraces and stairs, "
                      "parapets and supports. Only propose a point when its pixel location is visible. "
                      "Compare alternate functions, notably drainage, passage, protection and bearing; "
                      "use unknown if undecidable. Label a host and plane only when supported, never invent a hidden edge. "
                      "Use shared spatial anchors for relations only when grounded in visible incidence, e.g. "
                      "joins_landing identifies the same landing, not a local photo ID or left/right directions. "
                      "Keep distinct windows or repeated posts distinct. Use normalized image points and local box regions. "
                      "Your result is a proposal, not independent review or camera calibration."),
        input=[{"role":"user","content":inputs}],
        text={"format":{"type":"json_schema","name":"structural_landmark_proposals",
                        "schema":Investigation.model_json_schema(),"strict":False}},
    )
    observations=Investigation.model_validate(json.loads(result.output_text)).observations
    if any(row.photo_index>len(photos) for row in observations):
        raise ValueError("Landmark outside the supplied set.")
    pairs=semantic_correspondences(observations)
    return {"source":"model_proposed","observations":[o.model_dump(mode="json") for o in observations],
            "candidates":[{**x,"candidate":x["candidate"].model_dump(mode="json")} for x in pairs],
            "camera_status":"not_calibrated"}
