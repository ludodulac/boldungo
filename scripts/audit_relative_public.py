"""Public transfer: compare image-space and perspective-corrected ratios.

SIFT correspondences outside manually reviewed public evaluation landmarks fit
the transform. Each candidate is frozen before scoring those labelled points.
A planar warp does not reconstruct depth or prove that relief points are coplanar.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps


# Coordinates refer to images resized to width 655, approximately one visual
# selection pixel, not a survey. Same order in each view for each facade.
# Sceaux: outer nave window 2, window 3, central portal and first-floor window.
# Herz: central outer portal jambs, inner door jambs, left jamb height, statue.
MARKS = {
    "sceaux": {
        "reference": "100_7104.JPG",
        "views": {
            "100_7104.JPG": [(218,356),(239,356),(259,355),(280,355),(321,368),(347,368),(326,289),(326,250)],
            "100_7101.JPG": [(200,375),(219,375),(247,375),(267,375),(312,380),(336,380),(316,297),(316,256)],
            "100_7108.JPG": [(194,385),(207,385),(230,385),(246,385),(291,399),(314,399),(293,303),(293,258)],
        },
        "ratios": {"adjacent_window_widths": ((0,1),(2,3)), "portal_to_window_width": ((4,5),(2,3))},
    },
    "herz": {
        "reference": "0005.png",
        "views": {
            "0005.png": [(262,333),(476,341),(318,349),(400,352),(269,314),(269,223),(345,55),(345,111)],
            "0002.png": [(438,273),(587,282),(452,283),(519,284),(440,260),(437,154),(490,20),(489,60)],
            "0007.png": [(149,311),(376,311),(224,332),(302,333),(155,289),(151,214),(240,58),(239,106)],
        },
        "ratios": {"door_width_to_outer_portal": ((2,3),(0,1)), "statue_to_jamb_visible_height": ((6,7),(4,5))},
        "partially_visible": {"0002.png": (6,7)},
    },
}


def _image(path, width):
    with Image.open(path) as source:
        im = ImageOps.exif_transpose(source).convert("L")
        return np.asarray(im.resize((width, round(im.height*width/im.width)), Image.Resampling.LANCZOS))


def _keys(path, width, marks):
    pixels = _image(path,width)
    mask = np.full(pixels.shape, 255, np.uint8)
    for x,y in marks:
        cv.circle(mask, (round(x),round(y)), round(width*.027), 0,-1)
    return cv.SIFT_create(nfeatures=7500).detectAndCompute(pixels, mask)


def _matches(k1, d1, k2, d2):
    if d1 is None or d2 is None:
        return np.empty((0,2)),np.empty((0,2))
    match = cv.BFMatcher()
    def good(a,b):
        return {q.queryIdx:q.trainIdx for group in match.knnMatch(a,b,k=2) if len(group)>=2
                for q,r in [group] if q.distance<.72*r.distance}
    f,b = good(d1,d2),good(d2,d1)
    pairs = [(i,j) for i,j in f.items() if b.get(j)==i]
    return np.asarray([k1[i].pt for i,j in pairs]), np.asarray([k2[j].pt for i,j in pairs])


def _map(points, matrix):
    if matrix is None:
        return None
    h = np.column_stack((points,np.ones(len(points)))) @ matrix.T
    return h[:,:2]/h[:,2:]


def ratios(points, defs):
    def width(pair):
        a,b = pair
        return float(np.linalg.norm(points[a]-points[b]))
    return {k:width(a)/width(b) for k,(a,b) in defs.items()}


def _eval(model, observed, reference, defs, width, partial=()):
    if model is None or not np.isfinite(model).all():
        return None
    warped = _map(observed,model)
    if not np.isfinite(warped).all():
        return None
    ref = ratios(reference,defs)
    rr = ratios(warped,defs)
    unavailable={k for k,groups in defs.items() if any(i in partial for pair in groups for i in pair)}
    error = np.linalg.norm(warped-reference,axis=1)[[i for i in range(len(reference)) if i not in partial]]
    return {"ratios":{k:v for k,v in rr.items() if k not in unavailable},
            "ratio_absolute_error":{k:abs(rr[k]-ref[k]) for k in ref if k not in unavailable},
            "partially_visible_ratio_excluded":sorted(unavailable),
            "landmark_median_width_fraction":float(np.median(error)/width),
            "landmark_p90_width_fraction":float(np.quantile(error,.9)/width)}


def run(name, directory, width):
    cfg = MARKS[name]
    pp = {k: np.asarray(v,dtype=float)*width/655 for k,v in cfg["views"].items()}
    reference = cfg["reference"]
    base, ds = _keys(directory/reference,width,pp[reference])
    results = {}
    for fname, p in pp.items():
        if fname==reference:
            continue
        k,d = _keys(directory/fname,width,p)
        src,dst = _matches(k,d,base,ds)
        fits = {}
        if len(src)>=8:
            affine, mask = cv.estimateAffine2D(src,dst,method=cv.RANSAC,ransacReprojThreshold=width*.004)
            if affine is not None:
                fits["affine"] = (np.vstack([affine,[0,0,1]]),int(mask.sum()))
            warp, mask = cv.findHomography(src,dst,cv.RANSAC,width*.004)
            if warp is not None:
                fits["projective"] = (warp,int(mask.sum()))
        partial=cfg.get("partially_visible",{}).get(fname,())
        t = _eval(np.eye(3),p,pp[reference],cfg["ratios"],width,partial)
        # Native ratio is meaningful as a baseline, but not a point transport.
        t.pop("landmark_median_width_fraction")
        t.pop("landmark_p90_width_fraction")
        results[fname] = {
            "hash":hashlib.sha256((directory/fname).read_bytes()).hexdigest(),
            "tentative_fit_matches":len(src),
            "native":t,
            "mapped":{k:{"fit_inliers":n,"reserve":_eval(v,p,pp[reference],cfg["ratios"],width,partial)}
                      for k,(v,n) in fits.items()},
        }
    return {"reference":reference,
            "reference_hash":hashlib.sha256((directory/reference).read_bytes()).hexdigest(),
            "reference_projected_ratios":ratios(pp[reference],cfg["ratios"]),
            "separate_views":results}


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--sceaux",required=True,type=Path)
    arg.add_argument("--herz",required=True,type=Path)
    arg.add_argument("--output",required=True,type=Path)
    cfg=arg.parse_args()
    cv.setNumThreads(1)
    cv.setRNGSeed(137)
    output={n:{str(w):run(n,d,w) for w in (655,1000)} for n,d in (("sceaux",cfg.sceaux),("herz",cfg.herz))}
    cfg.output.write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
