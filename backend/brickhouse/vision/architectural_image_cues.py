"""Appearance and projective cues, not facade identity or physical scale."""
from __future__ import annotations

from itertools import combinations
import cv2 as cv
import numpy as np


def _check(rgb):
    if not isinstance(rgb,np.ndarray) or rgb.dtype!=np.uint8 or rgb.ndim!=3 or rgb.shape[2]!=3 or min(rgb.shape[:2])<16:
        raise ValueError("RGB must be a uint8 H×W×3 image of at least 16×16")


def line_segments(rgb, *, max_count=160):
    """Rank finite LSD segments; avoid making any assumption about level."""
    _check(rgb)
    h,w=rgb.shape[:2]
    factor=min(1.,900/max(w,h))
    im=cv.resize(rgb,(round(w*factor),round(h*factor)),interpolation=cv.INTER_AREA)
    gray=cv.cvtColor(im,cv.COLOR_RGB2GRAY)
    raw=cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(gray)[0]
    if raw is None:
        return np.empty((0,2,2))
    raw=raw.reshape(-1,2,2)
    span=np.linalg.norm(raw[:,1]-raw[:,0],axis=1)
    ix=np.argsort(-span)
    ix=ix[span[ix]>=max(12,.025*max(gray.shape))][:max_count]
    return (raw[ix]+.5)/np.array([gray.shape[1]/w,gray.shape[0]/h])-.5


def _norm_alpha(x):
    return np.mod(x+np.pi/2,np.pi)-np.pi/2


def _ray_errors(lines,p):
    s=lines[:,1]-lines[:,0]
    g=p-lines.mean(axis=1)
    div=np.linalg.norm(s,axis=1)*np.linalg.norm(g,axis=1)
    sine=np.divide(np.abs(s[:,0]*g[:,1]-s[:,1]*g[:,0]),div,out=np.ones(len(s)),where=div>1.e-9)
    return np.degrees(np.arcsin(np.clip(sine,0,1)))


def _fit_direction(lines,image_wh,tag):
    """Fit on checkerboard cells, then challenge on disjoint source regions."""
    w,h=image_wh
    arc=np.degrees(_norm_alpha(np.arctan2(*(lines[:,1]-lines[:,0])[:,::-1].T))) if len(lines) else np.array([])
    rows=lines[(abs(arc)<=36) if tag=="across_image" else (abs(arc)>=54)]
    if not len(rows):
        return {"axis":tag,"status":"unresolved","fit":0,"hold":0}
    cells=np.clip((rows.mean(axis=1)/[w,h]*6).astype(int),0,5)
    split=cells.sum(axis=1)%2==0
    q,r=rows[split],rows[~split]
    result={"axis":tag,"status":"unresolved","fit":len(q),"hold":len(r)}
    if len(q)<4 or len(r)<4:
        return result
    homogeneous=np.c_[q.reshape(-1,2),np.ones(2*len(q))].reshape(-1,2,3)
    p=np.cross(homogeneous[:,0],homogeneous[:,1])
    options=[]
    for i,j in combinations(range(min(len(q),40)),2):
        hv=np.cross(p[i],p[j])
        if abs(hv[2])<1.e-7:
            continue
        v=hv[:2]/hv[2]
        nd=(v-[w/2,h/2])/max(w,h)
        # Near/interior meetings may belong to a hipped roof, but this
        # model does not call them a principal facade vanishing direction.
        if not .48<=np.linalg.norm(nd)<=18:
            continue
        e=_ray_errors(q,v)
        count=int(np.sum(e<=4.))
        if count>=4:
            options.append((count,-np.median(e),v))
    ds=q[:,1]-q[:,0]
    candidate=np.median(_norm_alpha(np.arctan2(ds[:,1],ds[:,0])-(0 if tag=="across_image" else np.pi/2)))
    candidate+=0 if tag=="across_image" else np.pi/2
    rr=r[:,1]-r[:,0]
    parallel=np.degrees(abs(_norm_alpha(np.arctan2(rr[:,1],rr[:,0])-candidate)))
    result.update(parallel_hold_support=int(sum(parallel<=4)),parallel_hold_median_deg=float(np.median(parallel)))
    if options:
        _,_,point=max(options,key=lambda o:(o[0],o[1]))
        errs=_ray_errors(r,point)
        good=errs<=4
        if good.sum()>=4 and len(np.unique(cells[~split][good],axis=0))>=3:
            result.update(hold_supported=int(sum(good)),hold_median_angle_deg=float(np.median(errs)),
                          finite_beats_parallel=bool(sum(good)>sum(parallel<=4)+1),
                          status="candidate_perspective_not_camera_calibration")
    if result["status"]=="unresolved" and sum(parallel<=4)>=4:
        result.update(status="parallel_image_direction",hold_supported=int(sum(parallel<=4)))
    return result


def view_cues(rgb):
    lines=line_segments(rgb)
    return {"segments":len(lines),"directions":[_fit_direction(lines,rgb.shape[1::-1],t)
                 for t in ("across_image","uprights_image")],
            "scope":"Image directions only; may mix planes/buildings. No camera pose or measured angles."}


def _repetition(long_axis):
    p=np.asarray(sorted(long_axis),float)
    merged=[]
    for value in p:
        if not merged or value-merged[-1]>.032:
            merged.append(value)
    gap=np.diff(merged)
    if len(gap)<3 or gap.max()>.48:
        return None
    mid=np.median(gap)
    mad=np.median(abs(gap-mid))
    if mid>0 and mad/mid<.29:
        return {"localized_spacing_fraction":float(mid),"repetitions":len(merged),
                "scope":"Repeated image edges only; not count of physical bars or steps."}
    return None


def part_cues(rgb, box, depth=None):
    """Describe a proposed object without converting appearance into ontology."""
    _check(rgb)
    h,w=rgb.shape[:2]
    x,y,r,b=np.round(np.asarray(box,float)).astype(int)
    x,y,r,b=max(0,x),max(0,y),min(w,r),min(h,b)
    if r-x<16 or b-y<16:
        return {"status":"too_small_at_native_resolution"}
    roi=rgb[y:b,x:r]
    lab=cv.cvtColor(roi,cv.COLOR_RGB2LAB).astype(float)
    dx=np.diff(lab,axis=1).reshape(-1,3)
    dy=np.diff(lab,axis=0).reshape(-1,3)
    d=np.concatenate((dx,dy))
    hot=np.linalg.norm(d,axis=1)>=9.
    d=d[hot]
    color=np.linalg.norm(d[:,1:],axis=1)
    mid=np.median(lab.reshape(-1,3),axis=0)
    lines=line_segments(roi,max_count=65)
    a=lines[:,1]-lines[:,0]
    ang=np.degrees(abs(_norm_alpha(np.arctan2(a[:,1],a[:,0]))))
    cx,cy=lines.mean(axis=1).T if len(lines) else (np.empty(0),np.empty(0))
    appearance={
        "status":"image_cues_only","projected_width_to_height":float((r-x)/(b-y)),
        "segments":len(lines),"across_orientation_count":int(sum(ang<=14)),
        "upright_orientation_count":int(sum(ang>=76)),
        "across_edge_spacing":_repetition(cy[ang<=14]/(b-y)),
        "upright_edge_spacing":_repetition(cx[ang>=76]/(r-x)),
        "median_lab_8bit":[float(v) for v in mid],
        "chromatic_edge_fraction":float(np.mean(color>=8.)) if len(d) else None,
        "luminance_only_edge_fraction":float(np.mean((np.abs(d[:,0])>=12)&(color<5))) if len(d) else None,
        "material_caveat":"Luminance-only boundaries may be shadow, same-color material, or depth. No material assignment.",
    }
    if depth is not None:
        depth=np.asarray(depth)
        if depth.shape!=(h,w):
            raise ValueError("Depth must share original RGB pixel coordinates.")
        val=depth[y:b,x:r]
        known=val[np.isfinite(val)]
        observed=depth[np.isfinite(depth)]
        if len(known) and len(observed):
            a,c=np.quantile(observed,[.1,.9])
            span=c-a
            if span>0:
                u,v=np.quantile(known,[.2,.8])
                appearance["relative_inverse_depth_rank"]=float(np.mean(observed<=np.median(known)))
                appearance["relative_inverse_depth_spread_over_image"]=float((v-u)/span)
    return appearance


def repeated_aperture_candidates(rgb, host_corners):
    """Test repeated entities in a supplied perspective-rectified host plane.

    The host is an explicit assumption. Independent tone preprocessing and
    slight host perturbations stress segmentation, not physical camera poses.
    Four compact dark rectangles are never interpreted as four windows solely
    because this function returns them.
    """
    from brickhouse.vision.structural_landmarks import detect_dark_apertures,repeated_window_grid

    _check(rgb)
    corners=np.asarray(host_corners,dtype=np.float32)
    if corners.shape!=(4,2) or not np.isfinite(corners).all() or abs(cv.contourArea(corners))<100.:
        raise ValueError("Expected ordered nondegenerate host quadrilateral")
    extent=600
    square=np.array([[0,0],[extent-1,0],[extent-1,extent-1],[0,extent-1]],np.float32)
    reference=cv.getPerspectiveTransform(corners,square)
    spread=np.ptp(corners,axis=0)
    options=[]
    for name,offset,rgb_normalize in (("luma",np.zeros((4,2)),False),("contrast",np.zeros((4,2)),True),
                          ("host_sensitivity",np.array([[.012,-.015],[-.008,.012],[.006,.010],[-.010,-.006]]),False)):
        frame=cv.getPerspectiveTransform(np.float32(corners+offset*spread),square)
        rendered=cv.warpPerspective(rgb,frame,(extent,extent))
        gray=cv.cvtColor(rendered,cv.COLOR_RGB2GRAY)
        if rgb_normalize:
            gray=cv.createCLAHE(clipLimit=1.8,tileGridSize=(6,6)).apply(gray)
        rows=detect_dark_apertures(gray)
        for r in rows:
            x,y,a,b=r["box"]
            r.update(center=((x+a)/2,(y+b)/2),width=a-x,height=b-y)
        found=repeated_window_grid(rows)
        if found is None:
            options.append((name,None))
            continue
        def remap(box):
            x,y,a,b=box
            loc=np.array([[x,y],[a,y],[a,b],[x,b]])*extent
            q=cv.perspectiveTransform(loc[None],reference@np.linalg.inv(frame))[0]/extent
            return np.r_[q.min(axis=0),q.max(axis=0)]
        options.append((name,np.array([remap(r["box"]) for r in found])))
    primary=options[0][1]
    result={"scope":"2D layout, not counts/roles outside the supplied visible host",
            "tested_preprocessings":len(options),"supported_preprocessings":sum(v is not None for _,v in options),
            "status":"no_repeat_group_or_sensitive", "boxes_in_review_frame":[]}
    if primary is None:
        return result
    groups=[b for _,b in options if b is not None]
    centers=lambda b:(b[:,:2]+b[:,2:])/2
    drifts=[float(np.max(np.linalg.norm(centers(primary)-centers(b),axis=1))) for b in groups]
    if len(groups)>=2 and max(drifts)<=.035:
        result.update(status="repeat_proposal_consistent", max_center_drift_fraction=max(drifts),
                      boxes_in_review_frame=np.median(groups,axis=0).tolist())
    return result
