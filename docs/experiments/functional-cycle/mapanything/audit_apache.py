"""Evaluate saved predictions against independently extracted image features.

Supplied EPFL poses are used only by the audit, never the learned model.
No arrays, images, correspondences or absolute poses are included in output.
"""
import argparse
import json
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from audit_vggt_cpu import (
    diagnostics, held_out, mutual_sift, pixel_batch, projection_checks, rebase_features,
    sift_features,
)


def raster_warp(native_size, bounds):
    l, t, r, b = bounds
    sx, sy = (r - l) / native_size[0], (b - t) / native_size[1]
    return np.array([[sx, 0., l+(sx-1)/2], [0., sy, t+(sy-1)/2], [0., 0., 1.]])


def register(camera, projection):
    km, rm, cm, *_ = cv.decomposeProjectionMatrix(projection)
    qm = camera[:, :3]
    dm = -qm.T @ camera[:, 3]
    return km / km[2,2], rm, (cm[:3] / cm[3]).ravel(), qm, dm


def angle(cosine):
    return float(np.degrees(np.arccos(np.clip(cosine,-1,1))))


def external(z, files, projections, a, b, edge):
    """Fixed two-camera validation against calibrated external geometry."""
    prs = []
    for path, ref, bounds in zip(files, projections, z["masks"]):
        with Image.open(path) as im:
            native = ImageOps.exif_transpose(im).size
        p = raster_warp(native, bounds) @ np.loadtxt(ref)
        # Uniform sign for positive true depth (the provided datasets use input convention).
        prs.append(p / np.linalg.norm(p[2,:3]))
    p,q = prs
    _,ra,ca,ma,da=register(z["rt"][0],p)
    _,rb,cb,mb,db=register(z["rt"][1],q)
    c,e = ma @ (db-da), ra @ (cb-ca)
    if np.linalg.norm(c) < 1e-8:
        raise ValueError("estimated cameras collapsed")
    row={"rotation_error_deg":angle((np.trace((mb@ma.T)@(rb@ra.T).T)-1)/2),
         "baseline_direction_error_deg":angle(c@e/np.linalg.norm(c)/np.linalg.norm(e)),
         "predicted_to_reference_baseline_length":float(np.linalg.norm(c)/np.linalg.norm(e))}
    h=cv.triangulatePoints(p,q,a.T,b.T)
    hom_valid=np.abs(h[3])>1e-10
    x=p@h; y=q@h
    with np.errstate(divide="ignore", invalid="ignore"):
        ex=np.linalg.norm((x[:2]/x[2]).T-a,axis=1)
        ey=np.linalg.norm((y[:2]/y[2]).T-b,axis=1)
        xa=x[2]/h[3]; xb=y[2]/h[3]
    ai=np.rint(a).astype(int); bi=np.rint(b).astype(int)
    za=z["depth"][0,ai[:,1],ai[:,0]]; zb=z["depth"][1,bi[:,1],bi[:,0]]
    keep=hom_valid & (ex<=1.) & (ey<=1.) & (xa>0) & (xb>0) & (za>0) & (zb>0)
    row["matches_against_external_cameras"]=int(keep.sum())
    if not keep.any():
        return row
    row["rgb_on_external_matches"]=projection_checks(z["depth"],z["k"],z["rt"],0,1,a[keep],b[keep],edge)
    # Estimate one scale from source depth on even raster tiles only.
    tiles=np.floor(a/(edge/6)).astype(int)
    fit=keep & (tiles.sum(axis=1)%2==0)
    chk=keep & ~fit
    if fit.sum()>=10 and chk.sum()>=10:
        s=float(np.median(xa[fit]/za[fit]))
        row.update(depth_fit_samples=int(fit.sum()),depth_check_samples=int(chk.sum()),scale_fitted_to_first=s,
                   depth_check_relative_error_pct=[float(100*np.median(np.abs(s*v[chk]/true[chk]-1)))
                         for v,true in ((za,xa),(zb,xb))],
                   depth_check_unaligned_error_pct=[float(100*np.median(np.abs(v[chk]/true[chk]-1)))
                         for v,true in ((za,xa),(zb,xb))])
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arrays",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--projections",nargs=2)
    p.add_argument("--held")
    p.add_argument("images",nargs="+")
    args=p.parse_args()
    cv.setNumThreads(1)
    cv.setRNGSeed(871)
    z=np.load(args.arrays)
    if len(args.images)<2 or len(z["masks"])!=len(args.images):
        raise ValueError("specify each pose/depth source image, at least two")
    if len(args.images)!=2 and (args.projections or args.held):
        raise ValueError("external calibration audit currently expects just two sources")
    edge=max(z["depth"].shape[1:])
    paths=args.images+([args.held] if args.held else [])
    pix,bounds=pixel_batch(paths,756)
    hold_margin=z["masks"][0] if args.held else None # only identical raster public cameras are supported
    features=rebase_features(sift_features(pix,bounds),bounds,[*z["masks"]]+([hold_margin] if args.held else []))
    n=len(args.images)
    pairs=diagnostics(z["depth"],z["k"],z["rt"],features[:n],edge)
    row={"rgb_two_view":pairs[0],"scope":"Image-only model; independent RGB feature audit, not architectural verification."}
    if n>2:
        del row["rgb_two_view"]
        row["rgb_all_pairs"]=pairs
    if args.projections:
        a, b = features[:2]
        matches=mutual_sift(a[1],b[1])
        if len(matches)<16:
            row["external_camera_geometry"]={"status":"insufficient_rgb_matches","count":len(matches)}
        else:
            ix, iy = np.array(matches)[:,:2].astype(int).T
            row["external_camera_geometry"]=external(z,args.images,args.projections,a[0][ix],b[0][iy],edge)
    if args.held:
        row["unseen_photo"]=held_out(z["depth"],z["k"],z["rt"],features[:2],features[2],edge)
    args.out.write_text(json.dumps(row,indent=2,allow_nan=False)+"\n")
    print(json.dumps(row,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
