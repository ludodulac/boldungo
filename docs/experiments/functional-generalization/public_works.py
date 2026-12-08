"""Image-space structural evidence. No prepared instance IDs, masks or questions."""
from __future__ import annotations

import cv2 as cv
import numpy as np


def architectural_works(detections, originals):
    from public_geometry import xy_iou
    state,observations,debug={},[],[]
    for i,(frame,image) in enumerate(zip(detections["views"],originals,strict=True)):
        view=f"P{i+1}"
        width,height=frame["width"],frame["height"]
        img_h,img_w=image.shape[:2]
        comps=[]
        for c in sorted(frame["candidates"],key=lambda x:-x["score"]):
            bounds=np.clip(np.array(c["box_xyxy"])/[width,height,width,height],0,1)
            if np.prod(bounds[2:]-bounds[:2])<.0002:
                continue
            if any(d["role"]==c["role"] and xy_iou(bounds,q)>=.50 for d,q in comps):
                continue
            comps.append((c,bounds))
        for family,which,min_conf in (("stair","steps",.5),("terrace","deck",.48)):
            candidates=[(c,b) for c,b in comps if c["role"]==which and c["score"]>=min_conf]
            for j,(c,b) in enumerate(candidates,1):
                name=f"{view}.{family}{j}"
                obj={"family":family,"photo_region":{"view":view,"bbox":b.tolist()},
                     "role":which,"scope":"localized image proposal; no structural role assumed"}
                x,y,a,z=(b*np.array([img_w,img_h,img_w,img_h])).round().astype(int)
                crop=image[y:z,x:a]
                if min(crop.shape[:2])<10:
                    continue
                diagnostics={}
                if family=="stair":
                    h,w=crop.shape[:2]; f=min(1.,420/max(h,w))
                    patch=cv.cvtColor(cv.resize(crop,(round(w*f),round(h*f))),cv.COLOR_RGB2GRAY)
                    h,w=patch.shape
                    lines=cv.createLineSegmentDetector().detect(patch)[0]
                    if lines is None:
                        continue
                    rows=[]
                    for x,y,a,z in sorted(lines.reshape(-1,4).tolist(),key=lambda l:(l[1]+l[3])/2):
                        if abs(a-x)>=.28*w and abs(z-y)<=.22*abs(a-x):
                            mid=(y+z)/2/h
                            if not rows or mid-rows[-1]>=.09:
                                rows.append(mid)
                    if len(rows)<3:
                        diagnostics={"repeated_visible_tread_candidates":len(rows),"promoted":False}
                    else:
                        # Rows show a regular visible direction, but no photo
                        # proves how a hidden segment bends. Don't ask unless
                        # the role or layout conflicts with another observation.
                        diagnostics={"repeated_visible_tread_candidates":len(rows),"row_locations_2d":rows,
                                     "promoted":True,"unknown":"occluded turns and landing contacts"}
                else:
                    # An isolated rectangular detector box can be pavement,
                    # a low roof, a ledge or a deck. Retain the ambiguity, but
                    # do not manufacture a terrace from an adjacent rail label.
                    diagnostics={"promoted":False,"unknown":"bearing, access, boundary, and under-deck void"}
                if diagnostics["promoted"]:
                    state[name]=obj
                debug.append({"id":name,"family":family,**obj["photo_region"],"detector_score":c["score"],**diagnostics})
    return state,observations,debug
