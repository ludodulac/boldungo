"""Generate private scratch-only held-cell MASt3R controls for VGGT challengers."""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image,ImageOps

from scripts import audit_mast3r_cpu as audit


def to_native(x, native_wh, crop_hw):
    w,h=native_wh
    wr,hr=(round(v*512/max(w,h)) for v in (w,h))
    dh,dw=crop_hw
    if dw!=2*((wr//2)//8)*8 or dh!=(2*((hr//2)//8)*8 if wr!=hr else 3*dw//4):
        raise ValueError("Unexpected official MASt3R crop")
    return (np.asarray(x)+[wr//2-dw//2,hr//2-dh//2]+.5)*np.array([w/wr,h/hr])-.5


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream",type=Path,required=True)
    parser.add_argument("--checkpoint",type=Path,required=True)
    parser.add_argument("--photos",type=Path,required=True)
    parser.add_argument("--scratch",type=Path,required=True)
    args=parser.parse_args()
    args.scratch.mkdir(parents=True,exist_ok=True)
    # This file deliberately contains private matched pixel positions: only
    # temporary local input to the other solver, never part of a Git artifact.
    if subprocess.run(["git","-C",str(args.scratch),"rev-parse","--is-inside-work-tree"],
                      capture_output=True,text=True).stdout.strip() == "true":
        parser.error("Scratch must be outside any Git checkout")
    args.checkpoint_sha256="e28f91b488554653e2b46ddae9c78c1143e0bcb2e27d3e26cdb0b717f1568eb2"
    args.private=[args.photos/f"{i:02d}-original.jpg" for i in range(3,6)]
    args.public=None; args.threads=2; args.posthoc_house_regions=False
    sizes=[]
    for p in args.private:
        with Image.open(p) as im:
            sizes.append(ImageOps.exif_transpose(im).size)
    rows={}
    def receive(_,i,j,hi,hj,uv):
        rows[f"{i+2}-{j+2}"]=np.c_[to_native(uv[:,:2],sizes[i-1],hi),
                                    to_native(uv[:,2:],sizes[j-1],hj)]
    audit.infer(args,inspect_reserved=receive)
    f=args.scratch/"sealed-mast.npz"
    with f.open("xb") as out:
        np.savez_compressed(out,**rows)
    f.chmod(0o600)


if __name__=="__main__":
    main()
