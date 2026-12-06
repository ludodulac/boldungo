"""Stationary 2D edge proposals with reproducible incident-line support."""
from __future__ import annotations

import itertools
from math import hypot

import numpy as np


def junction_graph(segments, *, crossing_sine=.35, max_gap=8., endpoint_gap=12.):
    """Return observation points and the indices of contributing segments.

    A pair has to meet close to a segment endpoint, preventing arbitrary
    crossings from turning emblems, fences or background lines into corners.
    Closely spaced observations retain the contributing pairs, not just a dot.
    """
    lines=np.asarray(segments,dtype=float).reshape(-1,2,2)
    if not np.isfinite(lines).all() or len(lines)>500:
        raise ValueError("Invalid line segment count or coordinates.")
    if not 0<crossing_sine<1 or min(max_gap,endpoint_gap)<0:
        raise ValueError("Invalid junction tolerances.")
    deltas=lines[:,1]-lines[:,0]
    lengths=np.linalg.norm(deltas,axis=1)
    graph=[]
    for i,j in itertools.combinations(range(len(lines)),2):
        a,b=lines[i],lines[j]
        ux,uy=deltas[i]
        vx,vy=deltas[j]
        den=ux*vy-uy*vx
        n,m=lengths[i],lengths[j]
        if min(n,m)<1 or abs(den)<crossing_sine*n*m:
            continue
        dx,dy=b[0]-a[0]
        t=(dx*vy-dy*vx)/den
        s=(dx*uy-dy*ux)/den
        if min(t,1-t)*n < -max_gap or min(s,1-s)*m < -max_gap:
            continue
        if min(abs(t),abs(1-t))*n>endpoint_gap and min(abs(s),abs(1-s))*m>endpoint_gap:
            continue
        x,y=a[0]+t*deltas[i]
        # Use the first measured intersection as the stable cluster point.
        # Each pair retains its own point for later geometric reinspection.
        neighbor=next((node for node in graph if hypot(x-node["point"][0],y-node["point"][1])<8),None)
        if neighbor is None:
            neighbor={"point":[float(x),float(y)],"support":[]}
            graph.append(neighbor)
        neighbor["support"].append({"segments":[i,j],"intersection":[float(x),float(y)]})
    return graph


def propose(image, *, crossing_sine=.35, max_segments=180):
    import cv2 as cv

    if not isinstance(image,np.ndarray) or image.dtype!=np.uint8 or image.ndim!=3 or image.shape[2]!=3 or min(image.shape[:2])<32:
        raise ValueError("Expected a uint8 BGR photograph.")
    if type(max_segments) is not int or not 1<=max_segments<=500:
        raise ValueError("Invalid segment budget.")
    scale=1000/max(image.shape[:2])
    image=cv.resize(image,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA if scale<1 else cv.INTER_LINEAR)
    lines=cv.createLineSegmentDetector().detect(cv.cvtColor(image,cv.COLOR_BGR2GRAY))[0]
    segments=[] if lines is None else [l.reshape(2,2) for l in np.asarray(lines).reshape(-1,4) if np.linalg.norm(l[:2]-l[2:])>=35]
    if len(segments)>max_segments:
        indexed=sorted(enumerate(segments),key=lambda q:-np.linalg.norm(q[1][0]-q[1][1]))[:max_segments]
        segments=[v for _,v in sorted(indexed,key=lambda q:q[0])]
    graph=junction_graph(segments,crossing_sine=crossing_sine)
    return {"scale":scale,"size":[image.shape[1],image.shape[0]],
            "segments":np.asarray(segments).tolist(),"junctions":[row["point"] for row in graph],"graph":graph}
