"""Measure isolated roles, local contacts and cross-view matches without feeding review boxes."""
import argparse
from collections import Counter
import hashlib
from itertools import combinations
import json
from pathlib import Path
import cv2 as cv
import numpy as np
from brickhouse.vision.architectural_bridge import fuse, iou, normalized_nearness, relations, repeated_nosings

BASE=Path(__file__).parent
MANIFEST=BASE.parent/"sources.json"

def pair(a,b):
    kp,dp=a
    kq,dq=b
    if dp is None or dq is None:
        return None, {"mutual":0,"state":"insufficient_textural_overlap"}
    bf=cv.BFMatcher()
    def unique(f,t):
        return {m.queryIdx:m.trainIdx for hit in bf.knnMatch(f,t,k=2)
                if len(hit)==2 for m,n in [hit] if m.distance < .75*n.distance}
    ab,ba=unique(dp,dq),unique(dq,dp)
    mutual=[(i,j) for i,j in sorted(ab.items()) if ba.get(j)==i]
    if len(mutual)<18:
        return None, {"mutual":len(mutual),"state":"insufficient_textural_overlap"}
    p,q=(np.float64([k[i].pt for i in ids]) for k,ids in [(kp,[i for i,j in mutual]),(kq,[j for i,j in mutual])])
    # Hold a distributed, deterministic subset out of the fit. Do not recover
    # camera scale or assume one plane from good image registration.
    train=np.arange(len(p))%4!=0
    F,_=cv.findFundamentalMat(p[train],q[train],cv.USAC_MAGSAC,1.75,.999,5000)
    if F is None or F.shape!=(3,3):
        return None, {"mutual":len(p),"state":"fit_failed"}
    pH=np.c_[p,np.ones(len(p))]; qH=np.c_[q,np.ones(len(q))]
    l2=pH@F.T; l1=qH@F
    d=np.abs(np.sum(qH*l2,axis=1))/np.maximum(np.sqrt((l1[:,:2]**2+l2[:,:2]**2).sum(1)),1e-8)
    good=d<1.6
    support=np.count_nonzero(good&~train)
    area=lambda xy: cv.contourArea(cv.convexHull(xy.astype("float32"))) if len(xy)>=3 else 0
    coverage=min(area(p[good&~train]),area(q[good&~train]))
    verified=support>=6 and support/(~train).sum()>=.60 and coverage>=800
    row={"mutual":len(mutual),"holdout":int((~train).sum()),"holdout_inliers":int(support),
         "min_holdout_hull_px2":round(coverage,1),
         "state":"local_two_view_support" if verified else "weak_or_degenerate_overlap"}
    return (p[good],q[good]) if verified else None, row

def same_object(matches, a, b):
    """Same role + distributed texture inside both masks' boxes, not exhaustive 3D identity."""
    p,q=matches
    def inside(p,box):
        x,y,u,v=box
        return (p[:,0]>=x)&(p[:,0]<=u)&(p[:,1]>=y)&(p[:,1]<=v)
    found=[]
    for i,c in enumerate(a):
        if not c["keep"] or c["role"] not in {"window","door","post","beam"}:
            continue
        for j,d in enumerate(b):
            if not d["keep"] or c["role"]!=d["role"]:
                continue
            mask=inside(p,c["box_xyxy"])&inside(q,d["box_xyxy"])
            def spread(k, box):
                x,y,u,v=box
                return float(np.prod(np.ptp(k,axis=0)/[u-x,v-y]))
            if mask.sum()>=5 and min(spread(p[mask],c["box_xyxy"]),spread(q[mask],d["box_xyxy"]))>.075:
                found.append({"role":c["role"],"proposals":[i,j],"matched_texture":int(mask.sum())})
    # Repeated objects are ambiguous, not arbitrary merge opportunities.
    return [x for x in found if all(sum(y["proposals"][side]==x["proposals"][side] for y in found)==1 for side in (0,1))]

def benchmark(rows, review, mode):
    pos,neg=review["targets"],review["negative"]
    details=[]
    # Only role/region-specific references. Stable greedy 1:1 assignment.
    edges=[]
    for i,(v,r,_,b) in enumerate(pos):
        for j,c in enumerate(rows[v]["proposals"]):
            s=iou(c["box_xyxy"],b)
            if eligible(c,mode) and s>=.35 and c["role"]==r:
                edges.append((s,i,v,j))
    chosen={}; used=set()
    for s,i,v,j in sorted(edges,reverse=True):
        if i not in chosen and (v,j) not in used:
            chosen[i]=(j,round(s,3))
            used.add((v,j))
    for i,(v,r,name,b) in enumerate(pos):
        conf=[c["role"] for c in rows[v]["proposals"] if eligible(c,mode) and c["role"]!=r and iou(c["box_xyxy"],b)>=.45]
        details.append({"view":v,"role":r,"name":name,"hit":chosen.get(i),"wrong_labels_on_region":sorted(set(conf))})
    negatives=[{"view":v,"role":r,"name":name,"hit":any(eligible(c,mode) and c["role"]==r and iou(c["box_xyxy"],b)>=.28 for c in rows[v]["proposals"])}
               for v,r,name,b in neg]
    return {"by_role":{r:{"right":sum(d["hit"] is not None for d in details if d["role"]==r),
                         "missed":sum(d["hit"] is None for d in details if d["role"]==r),
                         "confused_regions":sum(bool(d["wrong_labels_on_region"]) for d in details if d["role"]==r)}
                        for r in sorted({p[1] for p in pos})},
            "negative_hits":sum(d["hit"] for d in negatives),
            "positive_details":details,"negative_details":negatives,
            "proposals_outside_positive_assignment":sum(eligible(p,mode) for v in rows.values() for p in v["proposals"])-len(chosen)}

def eligible(c,mode):
    if mode=="union": return True
    if mode=="detector_stable": return c["repeated"]
    return c["keep"] and not c.get("opening_ambiguous")

def review_depth(view, z, alt, checks):
    """The human's 2D reference appears only here, after proposals and relations."""
    out=[]
    for v,n,p,q in checks:
        if v != view:
            continue
        def region(raster, point):
            x,y=point
            return float(np.median(raster[y-2:y+3,x-2:x+3]))
        gaps=[round(region(a,p)-region(a,q),4) for a in map(normalized_nearness,(z,alt))]
        out.append({"name":n,"near_minus_far":gaps,
                    "state":"same_order" if min(gaps)>.035 else "opposite_order" if max(gaps)<-.035 else "unresolved"})
    return out


def score_relations(views, review):
    out=[]
    for view,relation,name,witness in review:
        found=views[view]["relations"]
        def near(r):
            if r["relation"]!=relation:
                return False
            if len(witness)==4:
                return iou(r["box"], witness)>=.25
            return np.linalg.norm(np.mean(r["pixels"],axis=0)-witness)<25
        out.append({"view":view,"relation":relation,"name":name,
                    "hit":any(near(r) for r in found)})
    return out


def run(photos, detector_json, dense, alternate):
    expected={i["id"]:i["sha256"] for i in json.loads(MANIFEST.read_text())["images"]}
    files=sorted(photos.glob("*.jpg"))
    if set(expected)!={p.stem for p in files}:
        raise ValueError("Wrong set of images")
    model=json.loads(detector_json.read_text())
    if model.get("complete") is not True:
        raise ValueError("Detector output not complete")
    detector_rows=model["views"]
    if len(detector_rows)!=len(files):
        raise ValueError("Proposal set does not match photos")
    rows={}; keys={}
    sift=cv.SIFT_create(nfeatures=2200)
    for i,(path,d) in enumerate(zip(files,detector_rows,strict=True),start=1):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected[path.stem] or d["view"]!=i:
            raise ValueError("Input identity mismatch")
        with np.load(dense/f"p{i}.npz") as pack:
            seg,z=pack["semantic_labels"],pack["depth"]
        alternate_z=np.load(alternate/f"{path.stem}.npy")
        if seg.shape!=(d["height"],d["width"]):
            raise ValueError("Rasters misaligned")
        ps=fuse(d["candidates"],seg,z,alternate_z)
        rows[path.stem]={"proposals":ps,"relations":relations(ps,z,alternate_z),
                        "seconds_dino":d["runtime_seconds"],
                        "dense_top_ids":dict(Counter(seg.ravel().astype(int).tolist()).most_common(8))}
        gray=cv.imread(str(path),cv.IMREAD_GRAYSCALE)
        segs=cv.createLineSegmentDetector().detect(gray)[0]
        if segs is not None:
            rows[path.stem]["stair_edge_sequences"]=[
                {"proposal":j,**seq} for j,c in enumerate(ps) if c["keep"] and c["role"]=="steps"
                if (seq:=repeated_nosings(c["box_xyxy"],segs.reshape(-1,4))) is not None]
        keys[path.stem]=sift.detectAndCompute(gray,None)
    review=json.loads((BASE/"review.json").read_text())
    for i,view in enumerate(rows,start=1):
        with np.load(dense/f"p{i}.npz") as pack:
            rows[view]["ordinal_check"]=review_depth(view,pack["depth"],np.load(alternate/f"{view}.npy"),review["ordinal_depth"])
    pairs=[]
    for a,b in combinations(rows,2):
        matches,note=pair(keys[a],keys[b])
        if matches is not None:
            note["instance_hypotheses"]=same_object(matches,rows[a]["proposals"],rows[b]["proposals"])
        pairs.append({"views":[a,b],**note})
    return {"views":rows,"pairs":pairs,"reviewed_relations":score_relations(rows,review["relations"]),
            "benchmarks":{mode:benchmark(rows,review,mode)
                          for mode in ("union","detector_stable","fusion")},
            "input_sha256":expected}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("photos","detector","dense","challenge","output"):
        p.add_argument(name,type=Path)
    opt=p.parse_args()
    cv.setNumThreads(2)
    cv.setRNGSeed(7)
    opt.output.write_text(json.dumps(run(opt.photos,opt.detector,opt.dense,opt.challenge),indent=2,allow_nan=False)+"\n")
