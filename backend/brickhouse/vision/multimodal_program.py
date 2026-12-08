"""Small, bounded interface from a vision model to the architecture compiler.

No code from the model is ever executed. The normalized input coordinates are
fractions of a named exterior face, not pixels or surveyed dimensions.
Evidence means a cited visual hypothesis, not a verified observation.
"""
from __future__ import annotations

import json
from math import isfinite
import re

from .local_assembly_review import thumbnail


IMAGE_PROMPT = """The images are different photographs of the SAME house, numbered in reading order.
Do not identify the building by name. Ignore foliage, people and neighbouring structures.
Use local sides: south is the main face you choose, west its LEFT from outside, east its RIGHT.
Do not infer compass directions or hidden walls. Everything is APPROXIMATE and relative to width.
First observe, then propose a building. Answer as compact JSON with these keys:
obs: up to 5 objects {v:photo number, k:one of roof, facade, support, space, opening, extension, n:visible cue in under 10 words}.
plan:{d:depth/main width, h:eave height/main width, roof:flat|gable|hip,
axis:x|y|unknown, rise:roof rise/main width, front:photo number,
openings:[[side, door|window|french_door, horizontal centre fraction, sill fraction, width fraction, height fraction], ... max 8],
works:[[side, raised_room|canopy|wing|terrace, x centre fraction, width fraction, outward depth fraction, photographed view], ... max 2]}.
Do not put a guessed back window or a solid under a clear gap. Use null for unknown d/h/rise, [] for unobserved openings/works.
Review roles, direction, relative proportions and what supports or connects to what in your cues.
Output an actual JSON object, not Markdown, and no invented dimensions in metres."""

REVIEW_PROMPT = """First image group: original photos. Last image group: your 3D render from other angles.
Identify up to three large geometric discrepancies, not colour or camera unless clearly an issue.
For each state the photo number, visible clue, rendered error, and alternative construction.
Look separately for wrong roof/overall mass, wrong direction or proportion, and whether spaces under
a canopy or raised floor are open or wrongly filled. Say unknown when the evidence is hidden.
Give concrete reconstruction instructions and explain the architectural relation to keep."""

_KINDS = {"roof", "facade", "support", "space", "opening", "extension"}
_SIDES = ("south", "east", "north", "west")
_ROLES = {"door", "window", "french_door"}
_WORKS = {"raised_room", "canopy", "wing", "terrace"}
_LIMIT = 12_000


def decode(raw):
    """No literal-eval, repair guesses, numeric NaN, or multiple objects."""
    if not isinstance(raw, str) or len(raw)>_LIMIT:
        raise ValueError("model answer is not bounded JSON")
    raw=raw.strip()
    if raw.startswith("```json") and raw.endswith("```"):
        raw=raw[7:-3].strip()
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj: raise ValueError("duplicate key")
            obj[k]=v
        return obj
    try:
        row=json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))
    except (ValueError, RecursionError) as e:
        raise ValueError("model answer is not one JSON object") from e
    if not isinstance(row, dict):
        raise ValueError("model answer is not an object")
    return row


def fraction(x, lo=0., hi=1.):
    return float(x) if type(x) in (float,int) and isfinite(x) and lo<=x<=hi else None


def _safe(v, values):
    return isinstance(v,str) and v in values


def _face_box(side,u,d,z,w,t,h,host_w,host_d):
    span=host_w if side in ("south","north") else host_d
    along=(u-.5)*span
    xyz={
      "south":(along-w/2,-host_d/2-d,z,along+w/2,-host_d/2-d+t,z+h),
      "north":(-along-w/2,host_d/2+d-t,z,-along+w/2,host_d/2+d,z+h),
      "east":(host_w/2+d-t,along-w/2,z,host_w/2+d,along+w/2,z+h),
      "west":(-host_w/2-d,-along-w/2,z,-host_w/2-d+t,-along+w/2,z+h),
    }[side]
    return [round(x,6) for x in xyz[:3]],[round(x,6) for x in xyz[3:]]


def normalize(row, *, view_count=5):
    """Translate valid claims; explicitly record missing dimensions/defaults."""
    if type(view_count) is not int or not 1<=view_count<=5:
        raise ValueError("need one through five view slots")
    plan=row.get("plan")
    if not isinstance(plan,dict):
        raise ValueError("no geometry plan proposed")
    views=[f"P{i}" for i in range(1,view_count+1)]
    warnings=[]
    def photo(idx):
        return views[idx-1] if type(idx) is int and 1<=idx<=len(views) else None
    d,h=fraction(plan.get("d"),.25,2.4),fraction(plan.get("h"),.13,1.8)
    if d is None: warnings.append("depth unresolved; dimensionless scaffold default .75")
    if h is None: warnings.append("height unresolved; dimensionless scaffold default .55")
    d=.75 if d is None else d
    h=.55 if h is None else h
    roof=plan.get("roof")
    if not _safe(roof,{"flat","gable","hip"}):
        raise ValueError("unresolved roof form; do not emit a visual success")
    axis=plan.get("axis")
    if not _safe(axis,{"x","y"}):
        axis="x"
        if roof!="flat":warnings.append("roof ridge direction unknown; axis x scenario only")
    rise=fraction(plan.get("rise"),.025,.8) if roof!="flat" else 0.
    if rise is None:
        rise=.24
        warnings.append("roof rise unresolved; provisional .24 scenario")
    front=photo(plan.get("front"))
    if not front:
        warnings.append("reference face unresolved; no view-dependent apertures trusted")
    observations=[]
    if isinstance(row.get("obs"),list):
        for j,r in enumerate(row["obs"][:8]):
            if (isinstance(r,dict) and photo(r.get("v")) and _safe(r.get("k"),_KINDS)
                    and isinstance(r.get("n"),str) and 1<=len(r["n"])<=220):
                observations.append(dict(id=f"vlm-{j+1}",view=photo(r["v"]),kind=r["k"],
                                         note=r["n"],status="deduced"))
    def evidence(view, kinds):
        return [r["id"] for r in observations if r["view"]==view and r["kind"] in kinds]
    openings=[]
    if front and isinstance(plan.get("openings"),list):
        for j,r in enumerate(plan["openings"][:8]):
            if not isinstance(r,list) or len(r)!=6 or not _safe(r[0],_SIDES) or not _safe(r[1],_ROLES):
                warnings.append("malformed opening withheld"); continue
            side,role=r[:2]
            u,z,w,t=[fraction(x) for x in r[2:]]
            if any(x is None for x in (u,z,w,t)) or min(w,t)<.02 or not .005<u-w/2<u+w/2<.995 or z+t>=.995:
                warnings.append("out-of-face opening withheld"); continue
            if side!="south":
                warnings.append("non-front opening without registered side withheld"); continue
            ev=evidence(front,{"opening","facade"})
            if not ev:
                warnings.append("opening without a cited front-face observation withheld"); continue
            if any(min(u+w/2,o["u"]+o["width"]/2)>max(u-w/2,o["u"]-o["width"]/2)
                   and min((z+t)*h,o["z"]+o["height"])>max(z*h,o["z"]) for o in openings):
                warnings.append("overlapping opening withheld");continue
            openings.append(dict(id=f"opening-{j+1}",side=side,role=role,u=u,z=z*h,width=w,height=t*h,evidence=ev))
    works=[]
    if isinstance(plan.get("works"),list):
        for j,r in enumerate(plan["works"][:2]):
            if not isinstance(r,list) or len(r)!=6 or not _safe(r[0],_SIDES) or not _safe(r[1],_WORKS):
                warnings.append("malformed work withheld"); continue
            side,form=r[:2]
            u,w,dep=fraction(r[2],.05,.95),fraction(r[3],.08,.95),fraction(r[4],.04,.8)
            ev=evidence(photo(r[5]),{"extension","space","support"})
            if u is None or w is None or dep is None or u-w/2<0 or u+w/2>1 or not ev:
                warnings.append("ungrounded or out-of-face work withheld");continue
            span=1. if side in ("south","north") else d
            dim=w*span
            z=(.4 if form=="raised_room" else .62)*h
            comps=[]
            def solid(id,role,u,w,dtop,t,zb,height):
                lo,hi=_face_box(side,u,dtop,zb,w,t,height,1.,d)
                comps.append(dict(id=id,role=role,shape="box",min=lo,max=hi))
            if form=="wing":
                solid("body","wall",u,dim,dep,dep,0,h*.72)
            else:
                solid("body","platform" if form!="raised_room" else "wall",u,dim,dep,dep,z,
                      h*(.42 if form=="raised_room" else .07))
                p=min(.025,dim*.11,dep*.25)
                for k,offset in enumerate((-.38*w,.38*w)):
                    solid(f"post-{k+1}","support",u+offset,p,dep-.02,p,0,z)
                lo,hi=_face_box(side,u,dep-.035,.008,dim*.55,max(.016,dep-.04),z-.012,1.,d)
                comps.append(dict(id="space",role="clear_space",shape="void",min=lo,max=hi))
            works.append(dict(id=f"work-{j+1}",kind="volume" if form in ("wing","raised_room") else
                              "porch" if form=="canopy" else "terrace",components=comps,evidence=ev))
    return {"views":views,"observations":observations,
            "house":{"width":1.,"depth":d,"height":h,"roof":{"kind":roof,"axis":axis,"rise":rise},
                     "openings":openings,"works":works},
            "hypotheses":[{"id":"local-envelope","note":"dimensionless local model suggestion","evidence":[x["id"] for x in observations]}],
            "decisions":[{"note": "Unknown parts remain provisional; no external georeference or measured scale.",
                          "evidence":[x["id"] for x in observations]}]}, warnings


def provisional_roof_from_description(text):
    """Last-resort visible scaffold, never recover dimensions or hidden works.

    A plain reply that says pitched may start a gable hypothesis, but it does
    not distinguish hip/gable, and its direction isn't a registered ridge.
    This path is labelled explicitly and never repairs truncated JSON.
    """
    if not isinstance(text,str) or len(text)>_LIMIT:
        raise ValueError("unusable description")
    match=re.search(r"^\s*1\s*[.)]\s*([^\n]+)",text, re.M)
    line=match.group(1).strip() if match else ""
    words=line.casefold()
    if not line or len(line)>200 or "not sure" in words or "unknown" in words:
        raise ValueError("no roof hypothesis in the model description")
    if re.search(r"\b(flat|gable|hipped)\b",words):
        token=re.search(r"\b(flat|gable|hipped)\b",words).group(1)
        roof={"flat":"flat","gable":"gable","hipped":"hip"}[token]
    elif re.search(r"\bpitched\b",words):
        roof="gable" # one generic scenario, not the shape detected
    else:
        raise ValueError("no roof hypothesis in the model description")
    program,warning=normalize({"plan":{"roof":roof}})
    program["hypotheses"][0]["note"]="Provisional scaffold from a plain local roof description: "+line
    warning.append("prose-only scaffold; missing footprint/roof type not measured; no layout or openings inferred")
    return program,warning
