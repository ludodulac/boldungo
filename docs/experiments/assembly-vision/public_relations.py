"""Generate role hypotheses from concurrent components in local detector boxes.

This module proposes work descriptions rather than certifying identities. Box
containment is not physical attachment, and images are not assumed calibrated.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class Patch:
    role: str
    b: tuple[float,float,float,float]
    score: float

    @property
    def w(self):return self.b[2]-self.b[0]
    @property
    def h(self):return self.b[3]-self.b[1]
    @property
    def center(self):return ((self.b[0]+self.b[2])*.5,(self.b[1]+self.b[3])*.5)
    @property
    def area(self):return self.w*self.h


def overlap_1d(a,b,c,d):
    return max(0.,min(b,d)-max(a,c))


def shared(a,b):
    return overlap_1d(a.b[0],a.b[2],b.b[0],b.b[2])*overlap_1d(a.b[1],a.b[3],b.b[1],b.b[3])


def boxes(base, extra):
    """Deduplicate copies from overlapping prompt vocabularies."""
    opts=[]
    for row in (base,extra):
        for d in row.get("candidates",()):
            if d["agreement"]["count"]<2 or d["score"]<.26:
                continue
            b=tuple(v/row["width" if i%2==0 else "height"] for i,v in enumerate(d["box_xyxy"]))
            p=Patch(d["role"],b,float(d["score"]))
            if p.area<=0 or p.w<=0 or p.h<=0:
                continue
            opts.append(p)
    result=[]
    for p in sorted(opts,key=lambda p:-p.score):
        if any(q.role==p.role and shared(p,q)/(p.area+q.area-shared(p,q))>.65 for q in result):
            continue
        result.append(p)
    return result


def infer_frame(b):
    def group(*r):return [p for p in b if p.role in r]
    turrets=[]
    for v in group("tower"):
        # A window physically hosted by this volume is not proved by the box: a
        # nearby façade or detached building can project into its outline.
        apertures=[p for p in group("window") if shared(p,v)/p.area>=.80 and
                  .065<p.w/v.w<.55 and .055<p.h/v.h<.52 and p.center[1] > v.b[1]+.23*v.h]
        caps=[p for p in group("roof") if .58<p.w/v.w<1.38 and
              overlap_1d(p.b[0],p.b[2],v.b[0],v.b[2])/min(p.w,v.w)>=.70 and
              v.b[1]-.12*v.h<=p.b[1]<=v.b[1]+.23*v.h and p.b[3]<=v.b[1]+.49*v.h]
        if apertures and caps:
            turrets.append(dict(body=v.b, aperture=apertures[0].b, cap=caps[0].b,
                hypothesis="a fenestrated volume with an independent crown is more plausible than a bare post",
                unresolved=["opening depth","other facade facets","load path","cross-view identity"]))
    porch=[]
    for v in group("porch"):
        # Reject building-sized false proposals; abstain if a clear cavity is
        # not supported independently. Never infer clear air from dark pixels.
        if v.area>.55:continue
        roofs=[p for p in group("roof","eave") if v.b[1]-.10*v.h<=p.center[1]<=v.b[1]+.40*v.h and
              overlap_1d(p.b[0],p.b[2],v.b[0],v.b[2])/v.w>=.60]
        posts=[p for p in group("column","post") if p.w/v.w<.3 and p.h/v.h>.36 and shared(p,v)/p.area>.72]
        if roofs and len(posts)>=2:
            distinct=any(abs(a.center[0]-c.center[0])>.13*v.w for i,a in enumerate(posts) for c in posts[i+1:])
            if distinct:
                porch.append(dict(body=v.b, cover=roofs[0].b, posts=[p.b for p in posts],
                                  state="provisional_cover_on_supports",space_under="unknown"))
    return {"turret":turrets,"porch":porch}


def detect_relations(base, extra=None):
    rows=[]
    other={v["view"]:v for v in (extra or {}).get("views",[])}
    for view in base["views"]:
        rows.append({"view":view["view"],
                     **infer_frame(boxes(view,other.get(view["view"],{})))})
    return {"frames":rows,
            "counts":{k:sum(bool(r[k]) for r in rows) for k in ("turret","porch")},
            "promotion":"none; lack of independently registered photos does not permit identity or depth claims",
            "pediment":"abstain; opposite slopes or one dormer box do not prove a facade-roof join"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("detections",type=Path)
    p.add_argument("--extra",type=Path);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    o=detect_relations(json.loads(a.detections.read_text()),json.loads(a.extra.read_text()) if a.extra else None)
    a.out.write_text(json.dumps(o,indent=2,ensure_ascii=False)+"\n")
    print(o["counts"])
