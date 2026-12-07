"""Dense orientation proposals from offline normal maps, not object labels.

Anchors are visible interiors selected before reconstruction. Unknown pixels
are left uncolored. Normal orientation alone never defines openings or depth.
"""
from argparse import ArgumentParser
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from scripts.benchmark_independent_house import validate_photos
from scripts.benchmark_oriented_surfaces import COLORS, ZONES, W, H, masks


def unit(a):
    return a / np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1e-8)


def angles(a,b):
    return np.degrees(np.arccos(np.clip(np.abs(np.sum(a*b,axis=-1)),0,1)))


def dense_labels(normals, allowed, anchors, *, stable_deg=13., near_deg=16., margin_deg=5.):
    """1..3 known orientation families, 4 stable inclination, 0 abstains."""
    normals=np.asarray(normals,float)
    if normals.ndim!=4 or normals.shape[-1]!=3 or normals.shape[0]<2 or len(anchors)!=3:
        raise ValueError("Expected multiple normal rasters and three camera-frame anchors")
    axes=unit(np.asarray(anchors,float))
    median=unit(np.median(normals,axis=0))
    stable=(np.isfinite(normals).all(axis=(0,3)) &
            (np.linalg.norm(normals,axis=-1)>.75).all(axis=0) &
            (angles(unit(normals),median).max(axis=0)<=stable_deg))
    ds = np.degrees(np.arccos(np.clip(np.abs(median@axes.T),0,1)))
    order=np.argsort(ds,axis=-1)
    first,second=np.take_along_axis(ds, order[...,:2],axis=-1).transpose(2,0,1)
    accept=stable&allowed&(first<=near_deg)&((second-first)>=margin_deg)
    family=np.where(accept,order[...,0]+1,0).astype(np.uint8)
    # Inclination relative to a provisional gravity axis. Vertical surfaces
    # at unfamiliar azimuths are NOT slopes: they stay unclassified.
    to_up=ds[...,2]
    family[(~accept)&stable&allowed&(to_up>=26)&(to_up<=62)]=4
    kernel=np.ones((3,3),np.uint8)
    return sum(i*cv.morphologyEx((family==i).astype(np.uint8),cv.MORPH_OPEN,kernel)
               for i in range(1,5)).astype(np.uint8)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--normals",required=True,type=Path)
    p.add_argument("--semantics",required=True,type=Path)
    p.add_argument("--photos",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    checked=validate_photos(args.photos)
    args.out.mkdir(parents=True,exist_ok=True)
    stats={}
    for v in (4,5):
        with np.load(args.normals/f"p{v}.npz",allow_pickle=False) as arrays:
            n=arrays["normals"]
        h,w=n.shape[1:3]
        with np.load(args.semantics/f"p{v}.npz",allow_pickle=False) as arrays:
            candidate=cv.resize(arrays["building_mask"].astype(np.uint8),(w,h),interpolation=cv.INTER_NEAREST)>0
        local=lambda key:masks(ZONES[v][key][1],(h,w),(0,0,w,h))
        anchor=np.stack([np.median(n[:,local(key)],axis=(0,1))
                         for key in ("house","portal_front","ground")])
        candidate |= local("ground")
        for key,(kind,_) in ZONES[v].items():
            if kind in {"hidden","opening"}:
                candidate &= ~local(key)
        lab=dense_labels(n,candidate,anchor)
        with Image.open(checked[v]) as original:
            image=ImageOps.exif_transpose(original).convert("RGB")
            rgb=np.array(image.resize((w,h),Image.Resampling.LANCZOS))
        for i,k in enumerate(("v-a","v-b","h","slope"),1):
            color=np.array(tuple(bytes.fromhex(COLORS[k][1:])))
            rgb[lab==i]=(rgb[lab==i]*.43+color*.57).astype(np.uint8)
        Image.fromarray(rgb).save(args.out/f"dense-p{v}.jpg",quality=95)
        stats[f"P{v}"]={str(i):int((lab==i).sum()) for i in range(1,5)}
        stats[f"P{v}"]["unclassified_candidate"]=int((candidate&(lab==0)).sum())
    (args.out/"dense.json").write_text(json.dumps(stats,indent=2)+"\n")


if __name__=="__main__":
    main()
