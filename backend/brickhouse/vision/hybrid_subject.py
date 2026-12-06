"""Conservative building/context proposals for local multiview experiments.

The masks are proposals, not labels of architectural ownership. In particular,
a neighboring building can have the same appearance and must not be joined to
the reconstruction on this basis. Keep full-frame evidence available.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import math

import numpy as np


@dataclass(frozen=True)
class SubjectProposal:
    subject_mask: np.ndarray
    context_mask: np.ndarray
    crop_xyxy: tuple[int, int, int, int]
    confidence: float
    status: str
    ground_context_mask: np.ndarray
    sky_mask: np.ndarray
    focus_crop_xyxy: tuple[int, int, int, int]


def _border_connected(binary, border, cv):
    _, comps = cv.connectedComponents(np.ascontiguousarray(binary, dtype=np.uint8))
    ids = np.unique(comps[border])
    return np.isin(comps,np.setdiff1d(ids,[0]))


def _kernel(pixels, cv):
    n=max(1,int(round(pixels)))
    n += 1-n%2
    return cv.getStructuringElement(cv.MORPH_ELLIPSE,(n,n))


def _dilate(m,k,cv):
    return cv.dilate(m.astype(np.uint8),k)!=0


def _choose_components(mask, cv):
    """Select an image subject by support and framing, not semantic identity."""
    h,w=mask.shape
    n, labels, stats, centers = cv.connectedComponentsWithStats(mask.astype(np.uint8),connectivity=8)
    scores=[]
    for i in range(1,n):
        x,y,cw,ch,area=stats[i]
        if area < h*w*.012:
            continue
        cx,cy=centers[i]/np.array([w,h])
        center_penalty=1-.48*abs(cx-.5)-.20*abs(cy-.46)
        # Repeated windows can be highly structured without being a building.
        span=max(.35,min(1.,cw/w/.30,ch/h/.27))
        scores.append((float(area*center_penalty*span),i))
    if not scores:
        return mask & False, 0.
    scores.sort(reverse=True)
    best,i=scores[0]
    return labels==i, float(scores[1][0]/best if len(scores)>1 else 0.)


def _classical(rgb, cv):
    """Find a central structural region without a learned model.

    This names *candidates*: the bottom residual is context, not a terrain
    classification, and a top-connected colour is not proof of sky.
    """
    h,w=rgb.shape[:2]
    base=min(h,w)
    a=rgb.astype(np.float32)/255
    red,green,blue=np.moveaxis(a,-1,0)
    hsv=cv.cvtColor(rgb,cv.COLOR_RGB2HSV)
    sat=hsv[:,:,1]
    light=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    g=sat>35
    veg=(green-red>.022)&(green-blue>.025)&g
    cool=(blue-red>.042)&(blue-green>.010)
    yy,xx=np.mgrid[:h,:w]
    # Only use a top-connected cool region. A blue façade is not eliminated
    # because it happens to contain blue; long line evidence can reclaim it.
    top=(yy<.05*h)
    sky=_border_connected(cool & (yy<.73*h),top,cv)
    lsd=cv.createLineSegmentDetector(cv.LSD_REFINE_STD)
    lines=lsd.detect(light)[0]
    canvas=np.zeros((h,w),np.uint8)
    ys=[]; xs=[]; lengths=[]
    if lines is not None:
        for x0,y0,x1,y1 in lines.reshape(-1,4):
            length=math.hypot(x1-x0,y1-y0)
            if length<.038*base:
                continue
            mx,my=(x0+x1)/2,(y0+y1)/2
            iy,ix=min(h-1,max(0,int(my))),min(w-1,max(0,int(mx)))
            if veg[iy,ix] and length<.13*base:
                continue
            if (sky[iy,ix] and length<.17*base) or my>.94*h:
                continue
            # Weakly prefer locations below sky and away from final foreground.
            weight=length*(1.0 if .10*h<my<.81*h else .54)
            cv.line(canvas,(int(x0),int(y0)),(int(x1),int(y1)),255,
                    thickness=max(1,round(base*.011)))
            xs += [x0,x1]; ys += [y0,y1]; lengths += [weight,weight]
    if len(xs)<10 or canvas.mean()<.35:
        return np.zeros((h,w),bool), sky, np.zeros((h,w),bool), 0.
    # Hints are dilated and supported centrally; no colour-based deletion from
    # the original observation. The board and context still retain all pixels.
    dist=cv.distanceTransform(255-canvas, cv.DIST_L2, 5)
    influence=dist<base*.087
    acc=np.argsort(ys)
    c=np.cumsum(np.asarray(lengths)[acc]); cy=np.asarray(ys)[acc]
    q0=cy[np.searchsorted(c,c[-1]*.050)]; q1=cy[np.searchsorted(c,c[-1]*.89)]
    xacc=np.argsort(xs); xc=np.cumsum(np.asarray(lengths)[xacc]); cx=np.asarray(xs)[xacc]
    xl=cx[np.searchsorted(xc,xc[-1]*.025)]; xr=cx[np.searchsorted(xc,xc[-1]*.975)]
    focus=(yy>=q0-.12*base)&(yy<=q1+.09*base)&(xx>=xl-.09*base)&(xx<=xr+.09*base)
    base_seed=(influence & focus & ~veg & (~sky | (dist<base*.023)))
    closed=cv.morphologyEx(base_seed.astype(np.uint8),cv.MORPH_CLOSE,_kernel(.13*base,cv))!=0
    subject,ambiguity=_choose_components(closed,cv)
    ys,xs=np.where(subject)
    if not len(xs):
        return subject,sky,np.zeros_like(subject),0.
    # Fill small unmodelled façade courtyards in the support envelope. Keep
    # top-connected sky even when a line follows a building eave.
    ys,xs=np.where(subject)
    hull=cv.convexHull(np.c_[xs,ys].astype(np.int32))
    shape=np.zeros((h,w),np.uint8)
    cv.fillConvexPoly(shape,hull,1)
    subject=subject | ((shape!=0)&~sky&~veg)
    area=subject.mean()
    conf=np.clip(.28 + min(area,.55)*.34 + min(len(lengths),60)/60*.11-.22*ambiguity,0,.58)
    # This preserves low non-sky raster areas as a terrain/approach hypothesis,
    # irrespective of whether the pixels later qualify as support.
    ground=(yy>=min(h-1,ys.min()+.52*(ys.max()-ys.min())))&~sky&~subject
    return subject,sky&~subject,ground,float(conf)


ADE20K_LABELS = {
    # IDs pinned to nvidia/segformer-b0-finetuned-ade-512-512 config. Do not
    # implicitly reuse these IDs for reductions/alternative label sets.
    "building": (1,25), "sky": (2,), "wall": (0,),
    "attachment": (8,14,38,53,58,59,86,95,106),
    "terrain": (3,6,9,11,13,16,29,34,46,52,54,68,91,94),
}


def _semantic(labels, cv):
    h,w=labels.shape
    base=min(h,w)
    sky=labels==2
    primary=np.isin(labels,ADE20K_LABELS["building"])
    wall=labels==0
    fallback=primary.sum()<.015*h*w
    if fallback:
        primary=wall
    candidate=cv.morphologyEx(primary.astype(np.uint8),cv.MORPH_CLOSE,
                              _kernel(base*.044,cv))!=0
    subject,ambiguity=_choose_components(candidate,cv)
    if not subject.any():
        return subject,sky,np.isin(labels,ADE20K_LABELS["terrain"]),0.
    nearby=_dilate(subject,_kernel(base*.135,cv),cv)
    secondary=np.isin(labels,ADE20K_LABELS["attachment"])|wall
    subject |= nearby&secondary
    # Enclosing tiny voids helps avoid the arbitrary loss of trim and
    # attachments but never marks a disconnected large masonry site as certain.
    subject=cv.morphologyEx(subject.astype(np.uint8),cv.MORPH_CLOSE,
                           _kernel(.037*base,cv))!=0
    subject &= ~sky
    ground=np.isin(labels,ADE20K_LABELS["terrain"])&~subject&~sky
    conf=(.85 if not fallback else .50)-.37*ambiguity
    conf *= min(1., subject.mean()/.13)
    return subject,sky,ground,float(conf)


def _focus_crop(subject, ground, confidence):
    """Experimental tighter crop; retain most structural pixels and ground.

    Never use this as a segmentation boundary. Inference conducted on this
    crop must map its output back to the full input with the exact ROI.
    """
    h,w=subject.shape
    full=(0,0,w,h)
    if confidence<.52:
        return full
    yy,xx=np.where(subject)
    if len(xx)<.08*w*h:
        return full
    xmin,xmax=np.quantile(xx,[.018,.982]); ymin,ymax=np.quantile(yy,[.018,.982])
    x0=max(0,math.floor(xmin-.042*w)); x1=min(w,math.ceil(xmax+.042*w+1))
    y0=max(0,math.floor(ymin-.048*h)); y1=min(h,math.ceil(ymax+.095*h+1))
    kept=lambda m:float(m[y0:y1,x0:x1].sum())/max(1,int(m.sum()))
    while ground.any() and kept(ground)<.36 and y1<h:
        y1=min(h,y1+max(1,round(h*.03)))
    if kept(subject)<.93 or (ground.any() and kept(ground)<.36):
        return full
    if (x1-x0)*(y1-y0)>.95*w*h:
        return full
    return (x0,y0,x1,y1)


def estimate_subject(rgb: np.ndarray, *, semantic_labels: np.ndarray | None = None) -> SubjectProposal:
    """Return original-coordinate masks and a safe, invertible crop candidate.

    Optional ADE20K labels must correspond pixel-for-pixel to the same RGB
    frame. Supplying no labels uses a lightweight, local line/color heuristic.
    The input is never uploaded, mutated, blacked out or written to disk.
    """
    import cv2 as cv

    if not isinstance(rgb,np.ndarray) or rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8:
        raise ValueError("RGB must have shape (height, width, 3) and dtype uint8")
    H,W=rgb.shape[:2]
    if min(H,W)<32:
        raise ValueError("Image is too small to propose a building crop")
    if semantic_labels is not None:
        if (semantic_labels.shape!=(H,W) or semantic_labels.dtype.kind not in "ui"
                or semantic_labels.min()<0 or semantic_labels.max()>=150):
            raise ValueError("Expected original-size ADE20K label IDs in [0, 149]")
    ratio=min(1.,640/max(H,W))
    h,w=max(32,round(H*ratio)),max(32,round(W*ratio))
    small=cv.resize(rgb,(w,h),interpolation=cv.INTER_AREA) if (h,w)!=(H,W) else rgb
    if semantic_labels is None:
        subject,sky,ground,confidence=_classical(small,cv)
        source="line_color_candidate"
        threshold=.43
    else:
        labels=cv.resize(semantic_labels.astype(np.uint8),(w,h),interpolation=cv.INTER_NEAREST) if (h,w)!=(H,W) else semantic_labels
        subject,sky,ground,confidence=_semantic(labels,cv)
        source="semantic_candidate"
        threshold=.52
    def restore(mask):
        return cv.resize(mask.astype(np.uint8),(W,H),interpolation=cv.INTER_NEAREST)!=0
    subject=restore(subject)
    sky=restore(sky)&~subject
    ground=restore(ground)&~subject&~sky
    context=~(subject|sky)
    bounds=(0,0,W,H)
    status="uncertain_full_frame"
    y,x=np.where(subject)
    if len(x) and confidence>=threshold and .075<subject.mean()<.87:
        # Keep a generous shoulder and a longer terrain apron; never cut past
        # any subject pixel. Width/height are frame-based (not owner measures).
        pad_side=.105*W
        x0=max(0,math.floor(x.min()-pad_side)); x1=min(W,math.ceil(x.max()+pad_side+1))
        y0=max(0,math.floor(y.min()-H*.095)); y1=min(H,math.ceil(y.max()+H*.165+1))
        if (x1-x0)*(y1-y0)<.955*W*H:
            bounds=(x0,y0,x1,y1)
            status=source
        else:
            status="subject_present_full_frame"
    focus=_focus_crop(subject,ground,confidence)
    for m in (subject,context,ground,sky):
        m.setflags(write=False)
    return SubjectProposal(subject,context,bounds,round(confidence,4),status,ground,sky,focus)


def load_local_ade20k(model_dir: Path):
    """Load optional pretrained NVIDIA SegFormer-B0 from an existing path only.

    Returns a callable RGB -> uint8 labels at the original pixel dimensions.
    Uses local safetensors, not pickle, hub requests, or a pipeline service.
    """
    if not (Path(model_dir)/"config.json").is_file() or not (Path(model_dir)/"model.safetensors").is_file():
        raise FileNotFoundError("Place the ADE20K config and safetensors in the local model directory")
    import torch
    from transformers import SegformerForSemanticSegmentation

    model=SegformerForSemanticSegmentation.from_pretrained(
        str(Path(model_dir).resolve()),local_files_only=True,use_safetensors=True,
        trust_remote_code=False,
    ).to("cpu").eval()
    names=model.config.id2label
    if model.config.num_labels!=150 or any(names.get(i)!=s for i,s in {0:"wall",1:"building",2:"sky",25:"house"}.items()):
        raise ValueError("Wrong pretrained semantic label space")
    def segment(rgb):
        import cv2 as cv
        h,w=rgb.shape[:2]
        ratio=512/max(h,w)
        sh,sw=(max(32,round(d*ratio/32)*32) for d in (h,w))
        frame=cv.resize(rgb,(sw,sh),interpolation=cv.INTER_AREA if ratio<=1 else cv.INTER_LINEAR)
        t=torch.as_tensor(frame.copy(),dtype=torch.float32).permute(2,0,1)/255.
        mean=torch.tensor([.485,.456,.406])[:,None,None]
        std=torch.tensor([.229,.224,.225])[:,None,None]
        with torch.inference_mode():
            result=model(pixel_values=((t-mean)/std).unsqueeze(0))
            # Bounded intermediate (512×512 max × 150), independent of input
            # camera resolution. Nearest upscale thereafter keeps label IDs.
            logits=torch.nn.functional.interpolate(result.logits,size=(sh,sw),mode="bilinear",align_corners=False)
            small=logits.argmax(dim=1)[0].numpy().astype(np.uint8)
        return cv.resize(small,(w,h),interpolation=cv.INTER_NEAREST)
    return segment
