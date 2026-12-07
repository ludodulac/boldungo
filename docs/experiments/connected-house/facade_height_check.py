"""Reproject relative window heights with held right bay and alternative photo corners."""
from pathlib import Path
import sys
import cv2 as cv
import numpy as np
import json

prior=Path(__file__).resolve().parents[1]/'visual-geometry-fusion'
sys.path.insert(0,str(prior))
from run_estimate import P1


def report():
    # Nominal transform is applied to high windows only. The targets for the
    # right window and the entire middle row were not used for this transform.
    rect=np.float32([[0,0],[1,0],[1,1],[0,1]])
    groups=[
        ('right_sill_and_head',[(335,377),(337,462)],[6.095,4.615],[6.565,5.045]),
        ('middle_row_not_modified',[(124,518),(121,587),(335,521),(334,592)],
         [3.955,2.625,3.955,2.625],[3.955,2.625,3.955,2.625]),
    ]
    summaries={}
    for name,pix,before,after in groups:
        pred=[(6.95-np.array(h))/7.06 for h in (before,after)]
        errors=[]
        for corners in P1:
            H=cv.getPerspectiveTransform(np.float32(corners),rect)
            uv=cv.perspectiveTransform(np.float32([pix]),H)[0,:,1]
            errors.append([100*float(np.sqrt(np.mean((p-uv)**2))) for p in pred])
        summaries[name]={'before_after_pp':[[round(t,2) for t in a] for a in errors],
                         'same_view_not_independent_camera':True}
    return summaries


if __name__=='__main__':print(json.dumps(report(),indent=2))
