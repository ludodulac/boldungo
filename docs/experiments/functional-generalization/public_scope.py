"""Flag off-subject patches without making a neighbor disappear from evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from public_geometry import image_array, meshes, render_from_view
from PIL import Image, ImageDraw
import numpy as np
import cv2 as cv


def _overlap(a, b):
    return max(0.,min(a[2],b[2])-max(a[0],b[0]))*max(0.,min(a[3],b[3])-max(a[1],b[1]))


def _area(b):
    return _overlap(b,b)


def demote(detections, patches):
    candidates = {}
    for frame in detections["views"]:
        w,h = frame["width"],frame["height"]
        normalized = []
        for obj in frame["candidates"]:
            if obj["role"] != "building" or obj["score"] < .4:
                continue
            b = [max(0.,min(1.,p/s)) for p,s in zip(obj["box_xyxy"], (w,h,w,h), strict=True)]
            if _area(b) < .015:
                continue
            normalized.append((obj["score"],b))
        ranked = sorted(normalized,key=lambda p:(-p[0],p[1]))
        if ranked:
            s,a = ranked[0]
            alternatives = [(t,b) for t,b in ranked[1:] if s-t <= .075
                            and _overlap(a,b)/min(_area(a),_area(b)) < .30]
            candidates[frame["view"]] = (a, [b for _,b in alternatives])
    classified = []
    for p in patches:
        member = "unassigned"
        bb = p["box"]
        view = candidates.get(p["view"])
        if view and _area(bb) > 0:
            a,rivals = view
            ratios = [_overlap(bb,b)/_area(bb) for b in (a,*rivals)]
            if max(ratios) < .25:
                member = "outside_building_proposals"
            elif not rivals and ratios[0]>=.75:
                member = "inside_single_building_proposal"
            else:
                member = "ambiguous_building_membership"
        classified.append({**p,"membership_evidence":member})
    return classified


def make_compare(path, images, depth_file, before, scoped, groups):
    data = np.load(depth_file)
    panel = Image.new("RGB",(1620,1320),(235,240,244))
    draw = ImageDraw.Draw(panel)
    width,height=520,235
    for i,photo in enumerate(images):
        a = i+1
        rgb = image_array(photo)
        scale=min(width/rgb.shape[1],height/rgb.shape[0])
        ww,hh=round(rgb.shape[1]*scale),round(rgb.shape[0]*scale)
        source=cv.resize(rgb,(ww,hh),interpolation=cv.INTER_AREA)
        group=next(g for g in groups if a in g)
        rows=[source]
        for patches in (before, scoped):
            bg=np.full_like(source,248)
            result=render_from_view(bg,patches,i,source.shape,data["masks"],data["k"],data["rt"],group)
            rows.append(result)
        for j,(im,label) in enumerate(zip(rows,(f"P{a} | photo", "Tout rattacher", "Hors sujet mis a part"),strict=True)):
            x=10+j*540+(width-ww)//2;y=i*261+(height-hh)//2
            panel.paste(Image.fromarray(im),(x,y))
            draw.text((10+j*540,i*261+240),label,fill=(28,52,68))
    panel.save(path,quality=90)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry",type=Path)
    parser.add_argument("detections",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--depth",type=Path)
    parser.add_argument("--images",nargs=5,type=Path)
    args = parser.parse_args()
    if bool(args.depth)!=bool(args.images):
        parser.error("Provide --depth with --images for a comparative render")
    args.output.mkdir(parents=True,exist_ok=True)
    data = json.loads(args.geometry.read_text())
    patches = demote(json.loads(args.detections.read_text()),data["patches"])
    for state in ("inside_single_building_proposal", "outside_building_proposals",
                  "ambiguous_building_membership","unassigned"):
        folder = args.output/state
        folder.mkdir(exist_ok=True)
        meshes(folder,[p for p in patches if p["membership_evidence"]==state], data["groups"])
    (args.output/"scope.json").write_text(json.dumps({state: [p["id"] for p in patches if p["membership_evidence"]==state]
                       for state in sorted({p["membership_evidence"] for p in patches})},indent=2)+"\n")

    if args.images:
        make_compare(args.output/"scope-comparison.jpg",args.images,args.depth,data["patches"],
                     [p for p in patches if p["membership_evidence"]=="inside_single_building_proposal"],
                     data["groups"])


if __name__=="__main__":
    main()
