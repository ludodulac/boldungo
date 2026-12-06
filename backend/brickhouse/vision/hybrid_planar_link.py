"""Conservative plane-specific links when a full rigid scene join fails."""
from __future__ import annotations

import cv2 as cv
import numpy as np


def plane_coordinates(vertices, normal):
    polygon=np.asarray(vertices,float)
    origin=polygon.mean(axis=0)
    axis=polygon[1]-polygon[0]
    axis/=np.linalg.norm(axis)
    normal=np.asarray(normal,float)/np.linalg.norm(normal)
    cross=np.cross(normal,axis)
    cross/=np.linalg.norm(cross)
    basis=np.stack((axis,cross),axis=1)
    return origin,basis,normal,(polygon-origin)@basis


def single_plane_link(tracks, polygon_uv, *, fit_view, hold_view, threshold=.045):
    """Fit image→plane on one source view and test a different source view.

    tracks maps each source anchor view to (target_norm_xy, local_plane_xy).
    The plane contour is bounded. Geometry stays in the already observed frame.
    A successful link applies to this plane only and does not calibrate a camera.
    """
    poly=np.asarray(polygon_uv,dtype=float)
    scale=float(np.linalg.norm(np.ptp(poly,axis=0)))
    if not np.isfinite(scale) or scale<=1.e-7:
        raise ValueError("Degenerate surface extent")
    ax,ay=map(np.asarray,tracks[fit_view]); bx,by=map(np.asarray,tracks[hold_view])
    def tiles(p):
        return np.clip(np.floor(p*8),0,7).astype(int)
    ac,bc=tiles(ax),tiles(bx)
    fit=(ac.sum(axis=1)%2)==0
    hold=(bc.sum(axis=1)%2)==1
    row={"status":"insufficient_cross_view_support","fit_view":fit_view,"challenge_view":hold_view,
         "fit":int(fit.sum()),"reserve":int(hold.sum()),
         "fit_tiles":int(len(np.unique(ac[fit],axis=0))),"reserve_tiles":int(len(np.unique(bc[hold],axis=0)))}
    if row["fit"]<12 or row["reserve"]<8 or min(row["fit_tiles"],row["reserve_tiles"])<3:
        return row,None
    cv.setRNGSeed(7)
    try:
        H,used=cv.findHomography(ax[fit],ay[fit],cv.USAC_MAGSAC,.025*scale,maxIters=10000)
    except cv.error:
        H,used=None,None
    if H is None or used is None or not np.isfinite(H).all() or abs(np.linalg.det(H))<1.e-10:
        return {**row,"status":"degenerate_fit"},None
    pred=cv.perspectiveTransform(bx[hold][None],H)[0]
    error=np.linalg.norm(pred-by[hold],axis=1)/scale
    median=float(np.median(error))
    p90=float(np.quantile(error,.9))
    ratio=float(np.mean(error<=threshold))
    row.update(inliers=int(used.sum()),median_fraction=median,p90_fraction=p90,within_fraction=ratio)
    if row["inliers"]<max(8,int(.60*row["fit"])) or median>threshold or p90>2*threshold or ratio<.65:
        return {**row,"status":"plane_transfer_rejected"},None
    return {**row,"status":"one_plane_relative_candidate","global_camera_validated":False},H
