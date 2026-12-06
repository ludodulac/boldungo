"""Local cross-view support for reviewed regions; not identity or scale proof.

Fit a fundamental matrix outside the question regions, then challenge the
photograph overlap on disjoint matches. Only aggregate outputs are shared.
"""
from __future__ import annotations

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from scripts import benchmark_independent_house as ref

# Coarse reviewed photographic regions, normalized in each native frame;
# not homologous points or labels and never used to set a dimension.
REGIONS = {
    "upper_parapet_wall": ((.08,.38,.80,.54),(.28,.44,.89,.58)),
    "lower_run": ((0.,.59,.23,.90),(.07,.58,.58,.87)),
    "under_landing": ((.32,.56,.58,.77),(.60,.57,.82,.77)),
    "timber_edge": ((.79,.44,.99,.61),(.91,.48,.99,.62)),
    "low_ground": ((.26,.85,.98,.98),(.46,.86,.98,.98)),
}


def has(box,p):
    return (p[:,0]>=box[0])&(p[:,1]>=box[1])&(p[:,0]<=box[2])&(p[:,1]<=box[3])


def gray(path,max_size):
    with Image.open(path) as src:
        im=ImageOps.exif_transpose(src).convert("L")
        im.thumbnail((max_size,max_size),Image.Resampling.LANCZOS)
        return np.array(im)


def audited_pair(a,b):
    cv.setRNGSeed(781)
    s=cv.SIFT_create(nfeatures=6500)
    k1,d1=s.detectAndCompute(a,None)
    k2,d2=s.detectAndCompute(b,None)
    if d1 is None or d2 is None:
        return {"status":"untextured_input"}
    matcher=cv.BFMatcher(cv.NORM_L2)
    def good(x,y):
        return {p.queryIdx:p.trainIdx for row in matcher.knnMatch(x,y,k=2)
                if len(row)==2 for p,q in [row] if p.distance<.79*q.distance}
    g1,g2=good(d1,d2),good(d2,d1)
    pairs=[(i,j) for i,j in sorted(g1.items()) if g2.get(j)==i]
    p=np.asarray([k1[i].pt for i,j in pairs],dtype=float).reshape(-1,2)
    q=np.asarray([k2[j].pt for i,j in pairs],dtype=float).reshape(-1,2)
    norm1=p/np.array(a.shape[::-1]); norm2=q/np.array(b.shape[::-1])
    fit=np.full(len(p),True)
    memberships={}
    for role,(r1,r2) in REGIONS.items():
        lhs,rhs=has(r1,norm1),has(r2,norm2)
        fit&=~(lhs|rhs)
        memberships[role]=(lhs,rhs)
    if fit.sum()<16:
        return {"status":"insufficient_context_matches","context_count":int(fit.sum())}
    f,inliers=cv.findFundamentalMat(p[fit],q[fit],cv.USAC_MAGSAC,1.3,.999,7000)
    if f is None or f.shape!=(3,3) or int(np.sum(inliers))<12:
        return {"status":"no_context_geometry","context_count":int(fit.sum())}
    u=np.c_[p,np.ones(len(p))]; v=np.c_[q,np.ones(len(q))]
    fu=u@f.T; fv=v@f
    d=(np.sum(v*fu,axis=1)**2/np.maximum(np.sum(fu[:,:2]**2+fv[:,:2]**2,axis=1),1e-14))**.5
    agrees=(d<=1.8)
    rows={role:{"endpoints_in_both_regions":int((lhs&rhs).sum()),
                "matches_at_most_1_8_px_from_context_epipolar":int((lhs&rhs&agrees).sum()),
                "one_sided_matches":int((lhs^rhs).sum())}
          for role,(lhs,rhs) in memberships.items()}
    return {"status":"local_overlap_only","context_fit_matches":int(fit.sum()),
            "context_model_inliers":int(inliers.sum()),"heldout_regions":rows,
            "note":"Disjoint matches, same two images. Epipolar support cannot prove a common semantic object or 3D contour."}


def _depth_summary(directory):
    if directory is None:
        return None
    rows={}
    for i in range(2):
        with np.load(directory/f"p{i+4}.npz",allow_pickle=False) as data:
            depth=data["depth"]; classes=data["semantic_labels"]
            height,width=depth.shape
            rows[f"P{i+4}"]={}
            for name,boxes in REGIONS.items():
                a,b,c,d=boxes[i]
                sl=(slice(round(height*b),round(height*d)),slice(round(width*a),round(width*c)))
                z=depth[sl]; label=classes[sl]
                vals,freq=np.unique(label,return_counts=True)
                order=np.argsort(-freq)[:3]
                rows[f"P{i+4}"][name]={
                    "relative_depth_interquartile_width_over_image":float(np.subtract(*np.percentile(z,[75,25]))/
                             max(np.subtract(*np.percentile(depth,[75,25])),1e-8)),
                    "most_common_semantic_labels_with_share":[[int(vals[j]),float(freq[j]/label.size)] for j in order],
                    "semantic_label_set":"ADE20K IDs, local coarse mask, not the role of this region",
                }
    return rows


def run(paths, depth_dir=None):
    return {
        "resolutions":{str(n):audited_pair(gray(paths[4],n),gray(paths[5],n)) for n in (900,1440)},
        "local_segmentation_and_inverse_depth":_depth_summary(depth_dir),
        "uncalibrated":True,"owner_dimensions_used":0,
    }


if __name__=="__main__":
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos",type=Path,default=ref.PHOTOS)
    p.add_argument("--depth-dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    ref.write_json(a.output,run(ref.validate_photos(a.photos),a.depth_dir))
