"""Audit fixed visual control points only AFTER inference; no labels from SAM 2."""
import argparse
import json
from pathlib import Path

import numpy as np


def audit_masks(masks, inside, outside):
    masks = np.asarray(masks, dtype=bool)
    inside, outside = np.asarray(inside), np.asarray(outside)
    if masks.ndim != 3:
        raise ValueError('Expected boolean [n,h,w] mask stack')
    if not len(inside) or not len(outside):
        raise ValueError('Both positive and negative controls are required')
    h,w=masks.shape[1:]
    for points in (inside,outside):
        if points.ndim != 2 or points.shape[1]!=2 or not np.issubdtype(points.dtype,np.integer):
            raise ValueError('Controls must be [(x,y),...] integer coordinates')
        if ((points<0) | (points>=np.array([w,h]))).any():
            raise ValueError('Visual control outside image')
    pos=masks[:,inside[:,1],inside[:,0]].sum(axis=1)
    neg=masks[:,outside[:,1],outside[:,0]].sum(axis=1)
    good=np.flatnonzero((pos==len(inside)) & (neg==0))
    return dict(passes_all=int(len(good)), candidates=int(len(masks)),
                positives=len(inside), negatives=len(outside),
                matching_mask_indices=good.tolist(),
                largest_passes_all=bool(len(good) and good[0]==0))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('masks',type=Path)
    parser.add_argument('controls',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    arg=parser.parse_args()
    rows=[]
    for probe in json.loads(arg.controls.read_text()):
        with np.load(arg.masks/f'{probe["id"]}-masks.npz',allow_pickle=False) as f:
            counts=audit_masks(f['masks'],probe['inside'],probe['outside'])
        rows.append(dict(id=probe['id'],target=probe['target'],**counts))
    arg.out.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    main()
