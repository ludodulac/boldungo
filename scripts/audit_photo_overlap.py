"""Find unannotated 2D correspondences locally, before attempting calibration.

Optional dependency: opencv-python-headless. Reports aggregate evidence only;
no correspondences imply architectural identity, scale or metric camera poses.
"""
from __future__ import annotations

import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np


def audit_overlap(images):
    import cv2

    images = list(images)
    if not 3 <= len(images) <= 8:
        raise ValueError("Provide 3 to 8 distinct views.")
    if any(img is None or img.dtype != np.uint8 or img.ndim != 2 or min(img.shape) < 64 for img in images):
        raise ValueError("Expected uint8 grayscale images of at least 64×64.")
    sift = cv2.SIFT_create(nfeatures=3000)
    matcher = cv2.BFMatcher()
    features = []
    for image in images:
        scale = min(1.0, 1200/max(image.shape))
        if scale < 1:
            image = cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
        keys, desc = sift.detectAndCompute(image,None)
        features.append((image.shape, keys, desc))

    def ratio(a,b):
        if a is None or b is None or len(b)<2:
            return {}
        return {m.queryIdx:m.trainIdx for pair in matcher.knnMatch(a,b,k=2)
                if len(pair)==2 for m,n in [pair] if m.distance < .75*n.distance}

    def spread(pts, shape):
        if len(pts)<3:
            return 0.
        return cv2.contourArea(cv2.convexHull(pts))/(shape[0]*shape[1])

    pairs, stable = [], {}
    for i,j in combinations(range(len(images)),2):
        shape_a, a, da = features[i]
        shape_b, b, db = features[j]
        ab, ba = ratio(da,db), ratio(db,da)
        mutual = sorted((x,y) for x,y in ab.items() if ba.get(y)==x)
        p = np.float32([a[x].pt for x,_ in mutual])
        q = np.float32([b[y].pt for _,y in mutual])
        fit, planar = [], 0
        if len(mutual) >= 12:
            f, mask = cv2.findFundamentalMat(p,q,cv2.USAC_MAGSAC,1.5,.999,5000)
            if f is not None and f.shape==(3,3) and np.isfinite(f).all() and mask is not None:
                fit = np.flatnonzero(mask.ravel())
            _, hmask = cv2.findHomography(p,q,cv2.USAC_MAGSAC,2.0,maxIters=5000,confidence=.999)
            if hmask is not None and len(fit):
                # The planar model must explain the same inliers as F; a large
                # unrelated planar cluster is not evidence that these are planar.
                planar = int(np.count_nonzero(hmask.ravel()[fit]))
        count = len(fit)
        coverage = min(spread(p[fit],shape_a),spread(q[fit],shape_b)) if count else 0.
        status = "insufficient_support"
        if count >= 24 and count/len(mutual) >= .35 and coverage >= .02:
            status = "plane_dominated" if planar/count >= .8 else "pair_candidate"
            if status == "pair_candidate":
                stable[i,j] = {mutual[k][0]:mutual[k][1] for k in fit}
        pairs.append({"photos":[i+1,j+1], "mutual_matches":len(mutual), "epipolar_inliers":count,
                      "same_inliers_explained_by_plane":planar,
                      "min_inlier_coverage":round(coverage,4), "status":status})
    cycles = []
    for i,j,k in combinations(range(len(images)),3):
        ij, jk, ik = (stable.get(key,{}) for key in ((i,j),(j,k),(i,k)))
        tracks = sum(y in jk and jk[y]==ik.get(x) for x,y in ij.items())
        if tracks:
            cycles.append({"photos":[i+1,j+1,k+1],"cycle_consistent_tracks":tracks})
    return {"photos":len(images), "feature_counts":[len(k) for _,k,_ in features],
            "pairs":pairs, "triplets":cycles, "camera_status":"not_calibrated",
            "metric_scale_status":"unknown", "architectural_identity_status":"not_checked"}


def main():
    import cv2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos",type=Path,nargs="+")
    opts = parser.parse_args()
    if len({p.resolve() for p in opts.photos})!=len(opts.photos):
        parser.error("Provide distinct paths.")
    print(json.dumps(audit_overlap(cv2.imread(str(p),cv2.IMREAD_GRAYSCALE) for p in opts.photos),indent=2))


if __name__=="__main__":
    main()
