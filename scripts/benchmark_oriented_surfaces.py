"""Blind photo-to-surface experiment; photo evidence is reviewed before 3D fitting.

Only five hash-checked originals and optional local model predictions enter.
The small polygons are photo-only reviewer regions, not automatic segmentation
and not hidden ground truth. They intentionally leave edges/occlusions out of fits.
"""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
import json

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from brickhouse.vision.oriented_surfaces import (
    compare_planes, fit_patch, intersect_pixels, inverse_depth_normal, orientation_gap,
    project, ray_evidence, unproject,
)
from scripts.benchmark_independent_house import validate_photos

W, H = 405, 900
# XY coordinates in the 405 x 900 inspection raster, independently read from RGB.
# V-A/V-B refer to photo topology, not a compass heading or a fit constraint.
ZONES = {
    3: {
        "house": ("v-a", [(173,128),(264,92),(262,360),(172,357)]),
        "house_return": ("u", [(110,215),(134,206),(132,338),(109,350)]),
        "deck_front": ("u", [(155,552),(250,556),(250,577),(155,575)]),
        "deck_return": ("u", [(258,561),(272,578),(273,595),(258,580)]),
        "deck_rail": ("edge", [(149,427),(254,426),(279,474)]),
        "post": ("edge", [(227,648),(224,839)]),
        "under_deck_mask": ("hidden", [(154,580),(197,582),(199,693),(161,683)]),
        "step_cheek_fragment": ("u", [(60,685),(87,603),(82,670),(58,737)]),
    },
    4: {
        "house": ("v-a", [(177,187),(296,278),(294,334),(177,351)]),
        "house_return": ("v-b", [(7,116),(55,92),(55,215),(7,208)]),
        "portal_front": ("v-b", [(151,383),(236,364),(236,451),(152,452)]),
        "portal_return": ("v-a", [(261,370),(306,391),(307,558),(264,570)]),
        "upper_cheek": ("v-a", [(93,427),(139,402),(132,482),(95,501)]),
        "lower_inner": ("v-b", [(19,593),(43,633),(72,663),(68,750),(50,718),(19,671)]),
        "portal": ("opening", [(142,470),(230,466),(227,670),(152,672)]),
        "deep_panel": ("hidden", [(151,508),(184,505),(184,650),(161,645)]),
        "plant_mask": ("hidden", [(66,333),(87,345),(91,544),(73,555)]),
        "ground": ("h", [(210,758),(286,749),(340,824),(231,830)]),
        "lower_top": ("edge-inclined", [(1,552),(78,653)]),
        "wall_join": ("edge", [(253,356),(255,456)]),
        "deck_front": ("u", [(327,467),(397,496),(397,514),(327,490)]),
        "deck_rail": ("edge", [(321,393),(403,444)]),
    },
    5: {
        "house": ("v-a", [(238,275),(315,331),(313,404),(242,415)]),
        "house_return": ("v-b", [(124,222),(160,215),(159,321),(129,333)]),
        "portal_front": ("v-b", [(267,442),(343,427),(342,490),(269,491)]),
        "portal_return": ("v-a", [(353,431),(376,445),(378,589),(351,580)]),
        "upper_cheek": ("v-a", [(194,496),(221,476),(222,525),(206,536)]),
        "lower_outer": ("v-b", [(57,558),(115,551),(239,658),(241,704),(166,707),(75,684)]),
        "lower_inner": ("v-b", [(191,550),(213,560),(290,635),(292,692),(254,709),(254,638)]),
        "portal": ("opening", [(260,503),(335,500),(335,643),(308,643),(259,599)]),
        "deep_panel": ("hidden", [(267,528),(295,526),(291,590),(266,575)]),
        "plant_mask": ("hidden", [(224,405),(243,408),(248,549),(230,556)]),
        "ground": ("h", [(223,787),(295,743),(387,788),(357,844)]),
        "lower_top": ("edge-inclined", [(113,519),(246,638)]),
        "grade_edge": ("edge", [(55,688),(172,722),(246,727)]),
        "wall_join": ("edge", [(348,420),(350,495)]),
    },
}
COLORS = {"v-a": "#2795ed", "v-b": "#faa33c", "h": "#65d190", "slope": "#ad78e1",
          "opening": "#f24e82", "hidden": "#242635", "edge": "#ffe36e",
          "edge-inclined": "#cba1ff", "u": "#afb5c1"}
SURFACES = {"v-a", "v-b", "h", "slope", "u"}



def photos(paths):
    images = {}
    for i, p in enumerate(paths, 1):
        with Image.open(p) as raw:
            images[i] = ImageOps.exif_transpose(raw).convert("RGB").resize((W,H), Image.Resampling.LANCZOS)
    return images


def annotate(image, view, size=(W,H)):
    canvas = image.resize(size,Image.Resampling.LANCZOS).convert("RGBA")
    layer = Image.new("RGBA", canvas.size)
    draw = ImageDraw.Draw(layer)
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 12)
    z = [(name, kind, xy) for name, (kind, xy) in ZONES[view].items()]
    for idx, (name, kind, xy) in enumerate(z, 1):
        xy = [(int(x*size[0]/W),int(y*size[1]/H)) for x,y in xy]
        tint = tuple(bytes.fromhex(COLORS[kind][1:]))
        if kind.startswith("edge"):
            draw.line(xy, fill=tint + (245,), width=3)
            x, y = xy[0]
        else:
            draw.polygon(xy, fill=tint + ((125 if kind == "hidden" else 86),),
                         outline=tint + (220,), width=2)
            x, y = np.mean(xy,axis=0)
        if kind == "hidden":
            for px, py in xy:
                draw.ellipse((px-3,py-3,px+3,py+3),fill=(238,236,242,235))
        draw.ellipse((x-8,y-8,x+8,y+8),fill=(23,30,44,240))
        draw.text((x,y),str(idx),anchor="mm",fill="white",font=font)
    return Image.alpha_composite(canvas,layer).convert("RGB")


def masks(zone, shape=None, bounds=None):
    if shape is None:
        shape, bounds = (H,W), (0,0,W,H)
    l,t,r,b = bounds
    uv = (np.asarray(zone) + .5) * np.array([(r-l)/W,(b-t)/H]) + [l-.5,t-.5]
    img = np.zeros(shape, np.uint8)
    cv.fillPoly(img, [np.rint(uv).astype(np.int32)], 1)
    return img.astype(bool)


def rgb_pixels(mask, stride=1):
    y,x = np.nonzero(mask)
    return np.c_[x,y][::stride]


def transform_uv(uv, bounds, *, inverse=False):
    l,t,r,b = bounds
    ratio = np.array([(r-l)/W,(b-t)/H])
    origin = np.array([l,t])
    return ((uv+.5-origin)/ratio-.5 if inverse else (uv+.5)*ratio+origin-.5)


def mono_results(root):
    results = {}
    for view, map_ in ZONES.items():
        depth = cv.resize(np.load(root/f"p{view}.npz", allow_pickle=False)["depth"], (W,H))
        results[view] = {}
        for tag,(kind,polygon) in map_.items():
            if kind not in SURFACES:
                continue
            x,y = rgb_pixels(masks(polygon), stride=4).T
            vals = depth[y,x]
            low, high = np.quantile(depth[np.isfinite(depth)],[.05,.95])
            # Three unknown offset gauges: changing one can rotate the apparent normal.
            normals = []
            for focal,rho in ((630,.2),(770,.2),(945,.2),(770,.6),(770,1.)):
                K = np.array([[focal*(.20245 if view==3 else 1.),0,W/2],[0,focal,H/2],[0,0,1.]])
                normal = inverse_depth_normal((vals-low)/max(.00001,high-low)+rho,np.c_[x,y],K)
                if normal is not None:
                    normals.append(normal)
            if normals:
                results[view][tag] = round(max([orientation_gap(a,b) for a,b in combinations(normals,2)] or [0]),2)
    return results


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--photos",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--depth-anything",type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    # Validation reads original JPEGs only; no manifest/owner corrections.
    checked = validate_photos(args.photos)
    imgs = photos(checked.values())
    for view in ZONES:
        annotate(imgs[view],view,(900,405) if view==3 else (W,H)).save(args.out/f"zones-p{view}.jpg",quality=94)
    if args.depth_anything:
        mono = mono_results(args.depth_anything)
        (args.out/"mono.json").write_text(json.dumps(mono,indent=2)+"\n")


if __name__ == "__main__":
    main()
