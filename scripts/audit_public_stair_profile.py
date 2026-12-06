"""Public Sceaux porch: disjoint-view visual check of a straight stair with splay."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from brickhouse.spatial_stairs import Boundary, Flight, inspect_stairs
from scripts.benchmark_independent_house import write_json

# Public JPEG reviews, measured in the shared image-width 1420 raster.
# Endpoints are approximate projected masonry edges, not surveyed lengths.
WITNESSES={
    "100_7104.JPG":{"top":((669,804),(768,804)), "bottom":((615,849),(825,853))},
    "100_7105.JPG":{"top":((635,821),(736,825)), "bottom":((565,870),(804,877))},
}


def pixel_width(pair):
    return float(np.linalg.norm(np.subtract(*pair)))


def scan(path,marks):
    with Image.open(path) as src:
        im=ImageOps.exif_transpose(src).convert("L")
        im.thumbnail((1420,1420),Image.Resampling.LANCZOS)
    xy=np.concatenate(tuple(np.asarray(v) for v in marks.values()))
    x0,y0=xy.min(axis=0)
    x1,y1=xy.max(axis=0)
    gray=np.array(im)[y0:y1+1,x0:x1+1]
    result=cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(gray)[0]
    lines=[] if result is None else result[:,0]
    near_horizontal=[]
    for a,b,c,d in lines:
        dx,dy=c-a,d-b
        if abs(dx)>=.19*gray.shape[1] and abs(dy)<=.15*abs(dx):
            near_horizontal.append((b+d)/2)
    result=[]
    for y in sorted(near_horizontal):
        if not result or y-result[-1]>2:
            result.append(float(y))
    top,bottom=(pixel_width(marks[k]) for k in ("top","bottom"))
    return {"image_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "partition":"fit" if path.name=="100_7104.JPG" else "reserve_photo",
            "apparent_top_to_bottom_width":top/bottom,
            "raster_crops_long_horizontal_edge_groups":len(result),
            "interpretation":"Tread/head joints are not counted as steps; shadows and rails may contribute."}


def run(directory):
    cues={name:scan(directory/name,marks) for name,marks in WITNESSES.items()}
    protected=tuple(Boundary(0,side,0.,.66,0.,"guardrail") for side in ("left","right"))
    flights=inspect_stairs((Flight((0.,-.66,0.),(0.,0.,.35),1.,9),),boundaries=protected,
                           radius=.20,headroom=.95,tolerance=.025,min_tread=.06,max_riser=.05)
    return {
        "dataset":"openMVG Sceaux", "cues":cues,
        "proposal":{
            "family":flights["configuration"],"state":flights["status"],
            "walkway_scope":"A central straight path at symbolic scale; full width and step count are not inferred.",
            "footprint":"Two photos favor examining splay rather than committing to a rectangular outline; perspective contributes.",
            "owner_measurements_used":0,
        },
    }


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sceaux",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    write_json(args.output,run(args.sceaux))
