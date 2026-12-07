"""Measure visible projected stair edges; do not infer hidden or physical lengths.

Only the five pinned originals are consumed. Review corridors are keyed to
visible images, drawn without owner markups or model geometry. Corridor ends
bound the measurement rather than standing for physical endpoints.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from scripts.benchmark_independent_house import PHOTOS, validate_photos, write_json
from scripts.investigate_street_photo import edge_track, supporting_segments

# Positions are on a max-800px raster with unchanged aspect ratio.
# Separate opposite sides of lower run; upper corridor stops at obstruction.
TRACKS = {
    3: {
        "lower_near": ((91, 293), (142, 249)),
        "lower_far": ((105, 273), (149, 239)),
    },
    4: {
        "lower_near_clipped": ((12, 489), (70, 574)),
        "upper_apparent": ((23, 372), (123, 332)),
        "mouth_head": ((126, 412), (205, 411)),
        "mouth_right": ((210, 424), (207, 599)),
    },
    5: {
        "lower_near": ((102, 465), (213, 568)),
        "lower_far": ((151, 465), (263, 560)),
        "upper_apparent": ((145, 452), (190, 414)),
        "mouth_head": ((229, 444), (299, 442)),
        "mouth_right": ((302, 457), (303, 579)),
    },
}
# Two small foot regions capture potential riser edges, not full staircases.
FEET = {4: (0, 620, 35, 686), 5: (218, 607, 248, 638)}
WIDTHS = (5, 7, 9)


def angular_distance(a, b):
    """Angle between projected undirected lines, in degrees."""
    return float(abs((a-b+90) % 180-90))


def image_at_800(path):
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("RGB")
        im.thumbnail((800, 800), Image.Resampling.LANCZOS)
        return np.asarray(im)


def lsd(image):
    lines = cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(cv.cvtColor(image, cv.COLOR_RGB2GRAY))[0]
    return np.empty((0, 2, 2)) if lines is None else lines.reshape(-1, 2, 2)


def foot_bands(lines, box):
    a,b,c,d=box
    ys=[]
    for p,q in lines:
        if np.all((np.array([a,b]) <= [p,q]) & ([p,q] <= np.array([c,d]))):
            dx,dy=q-p
            if abs(dx)>=7 and abs(dy)<=.45*abs(dx):
                ys.append(float((p[1]+q[1])/2))
    bands=[]
    for y in sorted(ys):
        if not bands or y-bands[-1]>3:
            bands.append(y)
    return len(bands)


def assess_view(image, tracks, foot=None):
    segments=lsd(image)
    views={}
    for label,ends in tracks.items():
        rows=[]
        for width in WIDTHS:
            track=edge_track(image,ends,tolerance=width)
            held=supporting_segments(segments,track["endpoint_fit_px"],max_deviation=5.,max_angle=10.)
            rows.append({**{k:track[k] for k in ("screen_angle_deg","holdout_median_residual_px",
                                                 "samples_within_3px","locally_supported")},
                         "lsd_covered_fraction":held["covered_fraction_union"],"corridor_half_width_px":width})
        supported=[r for r in rows if r["locally_supported"] and r["lsd_covered_fraction"]>=.3]
        views[label]={"readings":rows,
             "angle_median_deg":float(np.median([r["screen_angle_deg"] for r in supported])) if len(supported)>=2 else None,
             "stable":len(supported)>=2}
    result={"edge_tracks":views}
    if foot:
        result["foot_horizontal_edge_bands"]=foot_bands(segments,foot)
        result["foot_bands_scope"]="Visible foot-region edge candidates; neither riser IDs nor a count."
    near=views.get("lower_near")
    far=views.get("lower_far")
    up=views.get("upper_apparent")
    for x,y,n in ((near,far,"lower_opposite_side_screen_angle_gap_deg"),(near,up,"lower_to_upper_screen_angle_gap_deg")):
        result[n]=(angular_distance(x["angle_median_deg"],y["angle_median_deg"])
                   if x and y and x["stable"] and y["stable"] else None)
    return result


def run(paths):
    views={}
    for i,photo in sorted(paths.items()):
        image=image_at_800(photo)
        views[f"P{i}"]=(assess_view(image,TRACKS[i],FEET.get(i)) if i in TRACKS else
                         {"scope":"No directly usable view of rear stair proportions."})
    return {"schema":"boldungo.relative-stair-photos.v1",
            "source":"Pinned originals only; manually scoped visible-pixel corridors; CPU LSD + alternating profile samples.",
            "views":views,
            "riser_count":"undetermined: repetitive horizontal appearance at foot does not identify a full run",
            "relative_physical_lengths":"undetermined: complete endpoints are unavailable and runs may turn in depth",
            "landing_extent":"undetermined: mouth/head and sloped rail lines do not locate the hidden horizontal slab edges",
            "hidden_join":"provisional: use parapet continuity and separate covered-mouth constraints, not image-space interpolation",
            "control_scope":"Alternating samples and distinct opposite-side edges are image evidence, not independent camera registration."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos",type=Path,default=PHOTOS)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    write_json(a.output,run(validate_photos(a.photos)))
