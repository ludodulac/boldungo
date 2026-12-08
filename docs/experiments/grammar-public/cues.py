"""Annotation-free proposals, deliberately not architectural labels."""
from dataclasses import dataclass
from math import atan2, cos, hypot, pi, sin
from pathlib import Path
import cv2
import numpy as np


@dataclass(frozen=True)
class Segment:
    xy: tuple
    angle: float
    length: float


def distance(a, b):
    return abs((a-b+pi/2) % pi-pi/2)


def segments(image):
    if image is None or image.ndim != 2:
        raise ValueError('expected grayscale photograph')
    scale = max(image.shape)
    raw = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD).detect(image)[0]
    result = []
    for x1, y1, x2, y2 in (() if raw is None else raw.reshape(-1,4)):
        length = hypot(x2-x1, y2-y1)
        if length >= .038*scale:
            result.append(Segment(tuple(map(float,(x1,y1,x2,y2))),atan2(y2-y1,x2-x1)%pi,length))
    return sorted(result,key=lambda r:-r.length)[:180]


def extract(image):
    items = segments(image)
    if not items:
        return {'axes': [], 'segments': [], 'corners': []}
    remaining = items.copy()
    axes = []
    for _ in range(4):
        if not remaining:
            break
        angle = max((i*pi/72 for i in range(72)),key=lambda a:sum(r.length for r in remaining if distance(r.angle,a)<pi/25))
        cluster = [r for r in remaining if distance(r.angle,angle)<pi/25]
        if len(cluster)<3:
            break
        center = atan2(sum(r.length*sin(2*r.angle) for r in cluster),
                       sum(r.length*cos(2*r.angle) for r in cluster))/2 % pi
        coverage = sum(r.length for r in cluster)/sum(r.length for r in items)
        axes.append({'degrees': round(center*180/pi,1), 'coverage': round(coverage,3), 'count': len(cluster)})
        remaining = [r for r in remaining if r not in cluster]
    # Near endpoint contact only; infinite-line intersections would invent corners.
    tol = max(image.shape)*.009
    corners = []
    for i, a in enumerate(items):
        for b in items[:i]:
            if distance(a.angle,b.angle)<pi/8:
                continue
            endpoints = [(hypot(x-u,y-v),(x+u)/2,(y+v)/2)
                         for x,y in (a.xy[:2],a.xy[2:]) for u,v in (b.xy[:2],b.xy[2:])]
            delta,x,y = min(endpoints)
            if delta<=tol and not any(hypot(x-u,y-v)<tol for u,v in corners):
                corners.append((round(x),round(y)))
    return {'axes': axes, 'segments': [tuple(round(x) for x in r.xy) for r in items],
            'corners': corners}


def overlay(image, cues):
    annotated = image.copy()
    for x,y,u,v in cues['segments']:
        cv2.line(annotated,(x,y),(u,v),(48,222,255),1,cv2.LINE_AA)
    for x,y in cues['corners']:
        cv2.circle(annotated,(x,y),3,(193,40,255),1,cv2.LINE_AA)
    return cv2.addWeighted(annotated,.82,image,.18,0)


def cross_view(first, second):
    """Diagnostic only: a single homography fitting held tracks suggests one visible
    plane (or camera rotation), not scene depth, architectural identity or calibration.
    """
    s = cv2.SIFT_create(nfeatures=1800)
    k1,d1=s.detectAndCompute(first,None);k2,d2=s.detectAndCompute(second,None)
    if d1 is None or d2 is None or min(len(d1),len(d2)) < 2:
        return {'reciprocal_matches':0, 'state':'insufficient'}
    def passing(a,b):
        matcher=cv2.BFMatcher()
        return {m.queryIdx:m.trainIdx for m,n in matcher.knnMatch(a,b,k=2) if m.distance < .75*n.distance}
    ab,ba=passing(d1,d2),passing(d2,d1)
    pairs=sorted((a,b) for a,b in ab.items() if ba.get(b)==a)
    count=len(pairs)
    if count < 10:return {'reciprocal_matches':count,'state':'insufficient'}
    first_xy=np.array([k1[a].pt for a,b in pairs],np.float64)
    second_xy=np.array([k2[b].pt for a,b in pairs],np.float64)
    idx=np.random.default_rng(59).permutation(count)
    # Minimum 4 held points even for short tracks; don't use holdout to select H.
    cut=min(3*count//4,count-4)
    train,held=idx[:cut],idx[cut:]
    cv2.setRNGSeed(59)
    H,fit=cv2.findHomography(first_xy[train],second_xy[train],cv2.RANSAC,3.0)
    if H is None:return {'reciprocal_matches':count,'state':'degenerate'}
    predicted=cv2.perspectiveTransform(first_xy[held,None],H).reshape(-1,2)
    err=np.linalg.norm(predicted-second_xy[held],axis=1)
    return {'state':'diagnostic', 'reciprocal_matches':count, 'train_inliers':int(fit.sum()),
            'held_points':len(held),'held_within_3px':int((err<=3.).sum()),'held_med_error_px':round(float(np.median(err)),2)}
