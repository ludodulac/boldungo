"""Re-run generic repetition cues on the three previously reviewed host planes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image,ImageOps

from brickhouse.vision.architectural_image_cues import repeated_aperture_candidates
from scripts.reconstruct_constructive_house import OBSERVATIONS,_paths


def run(paths):
    _paths(paths) # Freeze exact reviewed images, not arbitrary crops.
    output=[]
    for index,(path,obs) in enumerate(zip(paths,OBSERVATIONS),1):
        if "wall" not in obs:
            continue
        with Image.open(path) as src:
            rgb=np.array(ImageOps.exif_transpose(src).convert("RGB"))
        wh=np.array(rgb.shape[1::-1])
        factor=wh/obs["size"]
        host=np.float32(np.array(obs["wall"])*factor)
        estimate=repeated_aperture_candidates(rgb,host)
        boxes=estimate.pop("boxes_in_review_frame")
        match=[]
        # The review opening boxes are evaluated only after detecting, and
        # only compare the location (not semantic ground truth or metre units).
        if boxes:
            m=cv.getPerspectiveTransform(host,np.float32([[0,0],[1,0],[1,1],[0,1]]))
            truth=cv.perspectiveTransform(np.array(obs["openings"],dtype=float)*factor,m).mean(axis=1)
            for x,y,a,b in boxes:
                match.append(np.linalg.norm(truth-[(x+a)/2,(y+b)/2],axis=1))
        count=len({int(np.argmin(e)) for e in match if np.min(e)<=.065})
        output.append({"view":index,**estimate,"proposed_count":len(boxes),
                       "distinct_near_reviewed_apertures":count,
                       "used_reviewed_host_quad_only":True,"used_review_openings_to_fit":False,
                       "median_nearest_center_distance_fraction":float(np.median(np.min(match,axis=1))) if match else None})
    return {"owner_measurements_used":0,"geometry_or_object_identity_validated":False,"views":output}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    paths=[args.photos/f"{i:02d}-original.jpg" for i in range(1,6)]
    args.output.write_text(json.dumps(run(paths),indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
