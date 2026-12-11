"""Evidence between RGB proposals and architectural hypotheses (not metric 3D)."""
from __future__ import annotations

from itertools import combinations
import numpy as np


MASK_IDS = {
    "wall": {0, 1, 25},
    "window": {8}, "door": {14, 58},
    "post": {42}, "steps": {53, 59, 121},
    "deck": {3, 91}, "ground": {6, 9, 11, 13, 46, 52, 94},
}
# Weak support only; the fixed pixel vocabulary has no roof/beam classes.
FRACTION = {"wall": .38, "window": .16, "door": .17, "post": .19,
            "steps": .24, "deck": .31, "ground": .52}


def iou(a, b):
    x,y,u,v = a
    X,Y,U,V = b
    shared = max(0, min(u,U)-max(x,X))*max(0,min(v,V)-max(y,Y))
    total = max(0,u-x)*max(0,v-y)+max(0,U-X)*max(0,V-Y)-shared
    return shared/total if total else 0.


def _clip(box, shape):
    h,w = shape
    x,y,u,v = box
    return int(np.clip(round(x),0,w)),int(np.clip(round(y),0,h)),int(np.clip(round(u),0,w)),int(np.clip(round(v),0,h))


def fuse(candidates, masks, depth, challenge):
    """No image positions or instance names are supplied. Votes are not probabilities."""
    if masks.ndim != 2 or not (masks.shape == depth.shape == challenge.shape):
        raise ValueError("Pixel evidence must share a raster.")
    evidence = []
    for c in candidates:
        role = c["role"]
        x,y,u,v = _clip(c["box_xyxy"], masks.shape)
        if min(u-x,v-y) < 6:
            continue
        sx,sy = max(1,(u-x)//12),max(1,(v-y)//12)
        patch = masks[y+sy:v-sy,x+sx:u-sx]
        fraction = float(np.mean(np.isin(patch,list(MASK_IDS[role])))) if role in MASK_IDS else None
        repeat = c["agreement"]["both_vocabularies"] and c["agreement"]["both_rasters"]
        # Semantic mask may promote a repeated but lower scoring proposal; if
        # classes disagree it can never turn an unconfirmed proposal into fact.
        supported = fraction is not None and fraction >= FRACTION[role]
        keep = repeat or (supported and c["agreement"]["count"] >= 2)
        evidence.append({**c,"semantic_fraction":fraction,"repeated":bool(repeat),
                         "keep":bool(keep),"same_role_multimethod":bool(supported and keep)})
    for c in evidence:
        if c["role"] not in {"window","door"} or not c["keep"]:
            continue
        for d in evidence:
            if d["role"] in {"door","window"} and d["role"] != c["role"] and d["keep"] and iou(c["box_xyxy"],d["box_xyxy"]) > .58:
                if not c["same_role_multimethod"] or d["same_role_multimethod"]:
                    c["opening_ambiguous"] = True
                    break
    return evidence


def normalized_nearness(z):
    lo, hi = np.quantile(z,[.05,.95])
    return (z-lo)/(hi-lo) if hi > lo else np.zeros_like(z,dtype=float)


def pixel_contact(a, b, near, alternate, kind):
    """Projected contact only. A similarly dark or coincident patch cannot certify a join."""
    ap, bp = a["box_xyxy"], b["box_xyxy"]
    aw,ah=ap[2]-ap[0],ap[3]-ap[1]
    bw,bh=bp[2]-bp[0],bp[3]-bp[1]
    cx=(ap[0]+ap[2])/2
    overlap=max(0,min(ap[2],bp[2])-max(ap[0],bp[0]))
    if overlap < .2*min(aw,bw) or not bp[0] <= cx <= bp[2]:
        return None
    h,w=near.shape
    if kind == "post_head":
        if ah < 1.8*aw or bw < 1.3*bh:
            return None
        ya,yb=ap[1],bp[3]
        offset=max(3,min(7,round(aw/3)))
        pa,pb=(cx,ya+offset),(cx,yb-offset)
    elif kind == "threshold":
        if a.get("opening_ambiguous"):
            return None
        ya,yb=ap[3],bp[1]
        offset=4
        pa,pb=(cx,ya-offset),(cx,yb+offset)
    else:
        raise ValueError("Unknown contact")
    if abs(ya-yb) > max(8,.07*ah):
        return None
    def gap(z):
        def sample(point):
            x,y=map(round,point)
            return np.median(z[y-2:y+3,x-2:x+3]) if 2 <= x < w-2 and 2 <= y < h-2 else np.nan
        return float(abs(sample(pa)-sample(pb)))
    values = [gap(near),gap(alternate)]
    if not np.isfinite(values).all() or max(values) > .10:
        return None
    return {"pixels":[list(pa),list(pb)],"projected_gap_px":round(abs(ya-yb),2),
            "normalized_inverse_depth_gaps":[round(g,4) for g in values],
            "state":"candidate_2d_contact_not_structural_proof"}


def recessed_between_posts(a, b, near, alternate):
    """Propose recession if both rasters agree. This cannot prove a traversable void."""
    ax,ay,au,av=a["box_xyxy"]
    bx,by,bu,bv=b["box_xyxy"]
    if ax>bx:
        return recessed_between_posts(b,a,near,alternate)
    if min((av-ay)/max(1,au-ax),(bv-by)/max(1,bu-bx))<2.8:
        return None
    y0,y1=max(ay,by),min(av,bv)
    H,W=near.shape
    span=bx-au
    if y1-y0<24 or span<.04*W or abs(av-bv)>.16*max(av-ay,bv-by):
        return None
    mid=y0+(.30*(y1-y0)); end=y0+.7*(y1-y0)
    def patch(z,x0,x1):
        x,y,u,v=_clip((x0,mid,x1,end),z.shape)
        return float(np.median(z[y:v,x:u])) if u-x>=2 and v-y>=2 else float("nan")
    separations=[]
    for z in [near,alternate]:
        r=patch(z,au+.32*span,bx-.32*span)
        ds=[patch(z,ax+.2*(au-ax),au-.2*(au-ax))-r,
            patch(z,bx+.2*(bu-bx),bu-.2*(bu-bx))-r]
        if not np.isfinite(ds).all() or min(ds)<.055:
            return None
        separations.append([round(d,4) for d in ds])
    return {"box":[au,mid,bx,end],"nearer_posts_than_center":separations,
            "state":"possible_recess_occupancy_unknown"}


def relations(proposals, depth, challenge):
    near, alt = map(normalized_nearness,(depth,challenge))
    roles={}
    for i,c in enumerate(proposals):
        if c["keep"]:
            roles.setdefault(c["role"],[]).append((i,c))
    output=[]
    for r1,r2,kind in [("post","beam","post_head"),("door","deck","threshold")]:
        for ai,a in roles.get(r1,[]):
            for bi,b in roles.get(r2,[]):
                x=pixel_contact(a,b,near,alt,kind)
                if x:
                    output.append({**x,"relation":kind,"proposals":[ai,bi]})
    for (ai,a),(bi,b) in combinations(roles.get("post",[]),2):
        x=recessed_between_posts(a,b,near,alt)
        if x:
            output.append({**x,"relation":"post_recess","proposals":[ai,bi]})
    return output


def repeated_nosings(box, segments):
    """Dominant sequence of near-horizontal edges *within* an already proposed stair.

    Room trim, rails or board seams can mimic this cue; it neither counts the
    whole staircase nor infers its slope in metres.
    """
    x,y,u,v = box
    W,H=u-x,v-y
    if min(W,H)<12:
        return None
    lines=[]
    for a,b,c,d in segments:
        if c<a:
            a,b,c,d=c,d,a,b
        run=c-a
        if not (x<=a<c<=u and y<=min(b,d)<=max(b,d)<=v and run>=max(8,W*.085) and abs(d-b)<=.14*run):
            continue
        lines.append(((b+d)/2,a,c))
    reps=[]
    for l in sorted(lines,key=lambda q: q[1]-q[2]):
        # A thick tread edge often gives a pair of near-coincident segments.
        if all(abs(l[0]-p[0])>=max(2.5,H*.035) for p in reps):
            reps.append(l)
    reps=sorted(reps)
    if len(reps)>28:
        return None
    choices=[]
    for A,B,C in combinations(reps,3):
        gaps=np.diff([A[0],B[0],C[0]])
        if min(gaps)<max(4,H*.07) or max(gaps)>H*.43 or max(gaps)>min(gaps)*1.32:
            continue
        spans=[p[2]-p[1] for p in (A,B,C)]
        if min(spans)*3<max(spans):
            continue
        centers=[(p[1]+p[2])/2 for p in (A,B,C)]
        if max(centers)-min(centers)>.43*W:
            continue
        score=sum(spans)/(3*W)-abs(gaps[1]-gaps[0])/H
        choices.append((score,A,B,C))
    if not choices:
        return None
    _,*best=max(choices)
    return {"edges_yx0x1":[[round(float(z),2) for z in p] for p in best],
            "state":"repeated_projected_edges_not_confirmed_stair"}
