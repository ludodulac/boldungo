"""Measure screened masonry cues on public photographs; never estimate a metric stair.

Receives only a local directory of the five named public source files. Pixel
windows are manually reviewed from the reference photographs, not learned.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

SOURCES = {
    "sceaux": "https://github.com/openMVG/ImageDataset_SceauxCastle",
    "fleckenstein": "https://commons.wikimedia.org/wiki/File:Outside_staircase_of_Château_du_Fleckenstein_01.jpg",
    "fontainebleau": "https://commons.wikimedia.org/wiki/File:FontainebleauStairs.jpg",
    "passage": "https://commons.wikimedia.org/wiki/File:Kilmahew_Castle_-_short_passage_beneath_staircase_-_geograph.org.uk_-_1594755.jpg",
    "kilmahew-overview": "https://commons.wikimedia.org/wiki/File:Kilmahew_Castle_-_SW_corner_-_geograph.org.uk_-_1594750.jpg",
}

# Pixel marks in the 800-px-wide review frame. Only the visible profile is
# measured; a short rail is not a stair-length or topology estimate.
CURVE = np.array([(565,800),(585,804),(610,804),(633,798),(655,787),(671,774),(678,757)],float)
LANES = {
    "sceaux": (378,457,433,495),
    "fleckenstein": (312,744,450,1035),
}

def read(path: Path, width: int) -> np.ndarray:
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("L")
        return np.asarray(im.resize((width, round(im.height*width/im.width)), Image.Resampling.LANCZOS), float)

def held_profile(points: np.ndarray) -> dict:
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 7 or not np.isfinite(points).all() or len(np.unique(points[:, 0])) < 7:
        raise ValueError("need seven distinct finite abscissae")
    x,y=points.T
    x=(x-x.mean())/np.ptp(x)
    fit=np.arange(len(x))%2 == 0
    values={}
    for d,key in ((1,"line"),(2,"quadratic")):
        coeff=np.polyfit(x[fit],y[fit],d)
        values[f"{key}_reserved_median_px"]=float(np.median(np.abs(np.polyval(coeff,x[~fit])-y[~fit])))
    return {"fit_marks":int(fit.sum()),"reserved_marks":int((~fit).sum()),**values}

def repeated_rows(a: np.ndarray) -> list[int]:
    """Screen rows where the three side-by-side lanes agree on a local edge."""
    if a.ndim != 2 or min(a.shape)<6:
        raise ValueError("unsuitable lane")
    gradients=np.array([np.median(np.diff(p,axis=0),axis=1) for p in np.array_split(a,3,axis=1)])
    score=np.median(np.abs(gradients),axis=0)
    threshold=max(3.,float(np.percentile(score,82)))
    return [i for i in range(1,len(score)-1)
            if score[i]>=threshold and score[i]>score[i-1] and score[i]>=score[i+1]
            and (np.sum(gradients[:,i]>1.)>=2 or np.sum(gradients[:,i]<-1.)>=2)]

def opening_cue(gray: np.ndarray, scale: float) -> dict:
    """Compare the void candidate with flanking masonry; darkness not a veto alone."""
    def region(x,y,w,h):
        b=tuple(int(round(v*scale)) for v in (x,y,x+w,y+h))
        return gray[b[1]:b[3],b[0]:b[2]]
    # Pinned regions at the entrance. Include the darker upper face to
    # demonstrate that a dark patch by itself is not a physical opening.
    p=region(462,401,70,100)
    l=region(365,401,45,100)
    r=region(583,401,45,100)
    inside=region(463,272,77,87)
    return {
        "opening_lower_median":float(np.median(p)),
        "left_jamb_median":float(np.median(l)),
        "right_jamb_median":float(np.median(r)),
        "opening_upper_inner_face_median":float(np.median(inside)),
        "through_depth_confirmed_by_photometry":False,
    }

def audit(directory: Path) -> dict:
    records={}
    for k in SOURCES:
        path=directory/f"{k}.jpg"
        records[k]={"source":SOURCES[k],"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    for width in (800,1200):
        s=width/800
        for name,box in LANES.items():
            a=read(directory/f"{name}.jpg",width)
            x0,y0,x1,y1=map(lambda u:int(round(u*s)),box)
            rows=repeated_rows(a[y0:y1,x0:x1])
            records[name][str(width)]={"visible_repetition_candidates":len(rows),
                                        "not_stair_count":True}
        records["fontainebleau"][str(width)]=held_profile(CURVE*s)
        records["passage"][str(width)]=opening_cue(read(directory/"passage.jpg",width),s)
    records["kilmahew-overview"]["visibility"]="vegetation masks part of the stair; detailed photograph independently describes the opening; no geometric inference from this crop"
    return {"widths_px":[800,1200],
            "scope":"Visible projected cues; no lengths, hidden topology, or traversal certification.",
            "records":records}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-dir",type=Path,required=True)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    msg=json.dumps(audit(args.public_dir),indent=2,ensure_ascii=False)+"\n"
    if args.out:
        args.out.write_text(msg)
    else:
        print(msg,end="")

if __name__=="__main__":
    main()
