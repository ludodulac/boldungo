"""Small real-photo corner test: lift two independently marked finite faces.

A roof-top/under-passage view is unavailable here. Face lifting is conditional
on a portal pose and rectilinear plane bracket, not registration to the house.
"""
from argparse import ArgumentParser
from pathlib import Path
import numpy as np
from brickhouse.vision.architectural_join import BoundedFace,candidate_face_joins
from scripts.benchmark_independent_house import validate_photos,write_json
from scripts.benchmark_independent_ouvrage import _reverse_pixels,portal_poses

# Per-side visible traces (omit feet obscured by pots). The side's inner edge
# is intentionally sampled separately from the face's outer edge.
SIDES={
    4: (((234,366),(251,357),(253,451),(231,450)),
        ((256,357),(316,390),(314,529),(259,459))),
    5: (((321,425),(346,419),(348,494),(324,495)),
        ((349,420),(382,438),(383,565),(352,498))),
}

def audit():
    all_rows=[]
    for height in (1.42,1.62,1.90):
        for view in (4,5):
            for mode in ("left_foot_reserved","all_corners"):
                for pose in portal_poses(view,height,mode=mode):
                    rgb=SIDES[view]
                    candidates=[]
                    a=_reverse_pixels(pose.camera,rgb[0],np.zeros(3),np.array((0.,1.,0.)))
                    if a is None:
                        continue
                    a=BoundedFace("front","masonry",tuple(map(tuple,a)))
                    for offset in (.52,.56,.61,.66,.72,.78):
                        b=_reverse_pixels(pose.camera,rgb[1],np.array((offset,0.,0.)),np.array((1.,0.,0.)))
                        if b is None:
                            continue
                        b=BoundedFace("side","masonry",tuple(map(tuple,b)))
                        possible=candidate_face_joins(a,b,tolerance=.12,min_length=.13)
                        candidates.append({"side_offset":offset,
                                           "best_interval":possible[0] if possible else None})
                    all_rows.append(dict(view=view,height=height,pose_mode=mode,
                                         focal=pose.camera.focal_px,candidates=candidates))
    return {"scope":"normalized aperture width, sensitivity only; tolerances are not metric",
            "results":all_rows}

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--photos",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    opts=p.parse_args()
    validate_photos(opts.photos)
    write_json(opts.out,audit())
