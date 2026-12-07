"""Offline terrace-face challenge. P3 fit/held bands are not independent views.

Review corridors constrain an automatic line detector; they are not landmarks
from the owner. Distinguish a photographed turn from its uncalibrated plan angle.
The benchmark does not promote a geometry into the main house mesh.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from io import BytesIO
from math import acos, degrees, hypot, isfinite
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from brickhouse.render_inspection import Camera, render_views, scene_sha256
from brickhouse.spatial_terraces import Deck, Rail, Support, analyze_terrace
from scripts.benchmark_independent_house import PHOTOS, validate_photos, write_json
from scripts.benchmark_independent_timber_module import RASTER3, RASTER4, TimberSpec, build_timber, outline


@dataclass(frozen=True)
class Corridor:
    a: tuple[float, float]
    b: tuple[float, float]
    band_px: float
    angle_deg: float
    min_fragment_px: float = 12.


@dataclass(frozen=True)
class Trace:
    a: tuple[float, float]
    b: tuple[float, float]
    coverage: float
    fragments: int

    @property
    def axis(self):
        return np.asarray(self.b)-self.a


P3 = {
    # Two families used to hypothesize directions, followed by held underside.
    "guard_front": Corridor((366,205),(594,205),5.,6.),
    "guard_return": Corridor((608,204),(653,230),5.,8.),
    "fascia_front": Corridor((382,261),(600,266),5.,6.),
    "fascia_return": Corridor((611,268),(642,277),5.,8.),
    "underside_front": Corridor((399,276),(610,280),4.,6.),
    "underside_return": Corridor((613,281),(648,289),5.,9.),
    "brace_left": Corridor((503,281),(536,316),7.,14.),
    "brace_right": Corridor((544,317),(581,282),7.,14.),
    "post": Corridor((541,285),(541,397),8.,6.),
}
P4 = {
    "underside": Corridor((329,474),(377,482),6.,8.),
    "brace": Corridor((339,487),(370,521),6.,13.),
    "post": Corridor((377,507),(376,603),5.,8.),
}
P5 = {
    "guard": Corridor((369,424),(388,436),5.,12.),
    "occluder": Corridor((369,443),(371,496),5.,8.),
}
CONFIGS = ((1.,False,False),(.8,True,False),(.72,False,True),(1.,True,True))


def angle_delta(left, right):
    left, right = np.asarray(left, float), np.asarray(right, float)
    scale = np.linalg.norm(left)*np.linalg.norm(right)
    if not isfinite(scale) or scale < 1e-10:
        raise ValueError("two finite nonzero axes required")
    return degrees(acos(float(np.clip(abs(np.dot(left, right))/scale, 0, 1))))


def _detect(rgb, scale=1., flip=False, contrast=False):
    height, width = rgb.shape[:2]
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    if contrast:
        gray = cv.createCLAHE(clipLimit=1.5, tileGridSize=(8,8)).apply(gray)
    if scale != 1.:
        gray = cv.resize(gray, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
    if flip:
        gray = np.ascontiguousarray(gray[:, ::-1])
    raw = cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(gray)[0]
    if raw is None:
        return np.empty((0,2,2), float)
    raw = raw.reshape(-1,2,2).astype(float)
    if flip:
        raw[:,:,0] = gray.shape[1]-1-raw[:,:,0]
    # OpenCV resizing coordinates are centered in destination cells.
    raw[:,:,0] = (raw[:,:,0]+.5)*width/gray.shape[1]-.5
    raw[:,:,1] = (raw[:,:,1]+.5)*height/gray.shape[0]-.5
    return raw


def trace_corridor(segments, corridor: Corridor):
    """Fit one coherent edge rather than averaging layers or repeated slats."""
    a, b = np.array(corridor.a), np.array(corridor.b)
    length = np.linalg.norm(b-a)
    along = (b-a)/length
    lateral = np.array((-along[1],along[0]))
    candidates = []
    for sample in segments:
        positions = (sample-a)@along
        offsets = (sample-a)@lateral
        direction = sample[1]-sample[0]
        if (np.linalg.norm(direction)<corridor.min_fragment_px
            or max(abs(offsets))>corridor.band_px
            or max(positions)<0 or min(positions)>length
            or angle_delta(direction,along)>corridor.angle_deg):
            continue
        candidates.append((sample,positions))
    if not candidates:
        return None

    # Competing seeds do not mix the bottom and top sides of the same thin rail.
    # Require parallel alignment and the same small distance to an infinite line.
    proposals = []
    for seed, _ in candidates:
        axis = seed[1]-seed[0]
        normal = np.array((-axis[1],axis[0]))/np.linalg.norm(axis)
        group = [(s,p) for s,p in candidates if max(abs((s-seed[0])@normal))<=1.65
                 and angle_delta(s[1]-s[0], axis)<=7.]
        bins = [t for t in (np.arange(20)+.5)*length/20
                if any(min(p)-.6<=t<=max(p)+.6 for _,p in group)]
        pts = np.concatenate([s for s,_ in group])
        direction, offset = np.polyfit((pts-a)@along,(pts-a)@lateral,1)
        low, high = map(float,(min((pts-a)@along),max((pts-a)@along)))
        u, v = tuple(a+low*along+(offset+direction*low)*lateral), tuple(a+high*along+(offset+direction*high)*lateral)
        proposals.append(((len(bins),high-low,-abs(offset)),Trace(u,v,len(bins)/20,len(group))))
    return max(proposals,key=lambda item:item[0])[1]


def line_intersection(one: Trace, two: Trace):
    mat = np.column_stack((one.axis,-two.axis))
    if abs(np.linalg.det(mat)) <= 1e-7*np.linalg.norm(one.axis)*np.linalg.norm(two.axis):
        return None
    s, _ = np.linalg.solve(mat,np.asarray(two.a)-one.a)
    return np.asarray(one.a)+s*one.axis


def conditional_calibration(front_vp, return_vp, width, height):
    """Show why two photograph directions alone cannot fix their plan angle."""
    center = np.array(((width-1)/2,(height-1)/2))
    x, y = np.asarray(front_vp)-center, np.asarray(return_vp)-center
    f2 = -float(np.dot(x,y))
    focal_grid = width*np.linspace(.60,1.64,41)
    conditional_angles = [angle_delta((*x,f),(*y,f)) for f in focal_grid]
    if f2 > 0 and focal_grid[0] <= f2**.5 <= focal_grid[-1]:
        conditional_angles.append(90.)
    return {
        "assumptions":["zero skew","square pixels","centered principal point",
                       "same parallel direction within each selected band pair","both axes horizontal"],
        "trial_focal_grid_px":[float(focal_grid[0]),float(focal_grid[-1])],
        "conditional_acute_direction_angle_deg":[min(conditional_angles),max(conditional_angles)],
        "orthogonal_if_focal_px": f2**.5 if f2 > 0 else None,
        "calibrated":False,
    }


def held_face_check(traces, raster_size=RASTER3):
    """Training directions on two distinct bands; challenge on third band."""
    names = ("guard_front","guard_return","fascia_front","fascia_return",
             "underside_front","underside_return")
    if any(traces.get(k) is None for k in names):
        return {"state":"insufficient_visible_bands"}
    gf, gr, ff, fr, uf, ur = (traces[k] for k in names)
    vp = line_intersection(gr,fr)
    if vp is None or np.linalg.norm(vp-np.asarray(ur.a))<1e-7:
        return {"state":"return_direction_unstable"}
    front_vp = line_intersection(gf,ff)
    front_model = gf.axis if front_vp is None else front_vp-np.asarray(ur.a)
    errors = {
        "separate_return_deg": angle_delta(ur.axis,vp-np.asarray(ur.a)),
        "straight_front_deg": angle_delta(ur.axis,uf.axis),
        "single_face_vp_deg": None if np.linalg.norm(front_model) < 1e-7 else angle_delta(ur.axis,front_model),
    }
    crease = [line_intersection(a,b) for a,b in ((gf,gr),(ff,fr),(uf,ur))]
    crease_step = [float(hypot(*(v-u))) for u,v in zip(crease,crease[1:]) if u is not None and v is not None]
    return {"state":"held_band_compared","errors":errors,
            "return_vanishing_point_xy":tuple(vp),
            "front_vanishing_point_xy":None if front_vp is None else tuple(front_vp),
            "conditional_calibration":None if front_vp is None else conditional_calibration(front_vp,vp,*raster_size),
            "band_turn_deg":[angle_delta(a.axis,b.axis) for a,b in ((gf,gr),(ff,fr),(uf,ur))],
            "crease_xy":[None if t is None else tuple(t) for t in crease],
            "crease_image_step_px":crease_step,
            "plan_angle_recovered":False,"held_return_origin_supplied":True}


def _link(a, b, *, max_extrapolation_px):
    if a is None or b is None:
        return {"state":"unknown"}
    cross = line_intersection(a,b)
    if cross is None:
        return {"state":"parallel_or_ambiguous"}
    def extension(s):
        t = np.dot(cross-s.a,s.axis)/np.dot(s.axis,s.axis)
        return float(max(0,-t,t-1)*np.linalg.norm(s.axis))
    distance = max(extension(a),extension(b))
    return {"state":"projected_contact_candidate" if distance<=max_extrapolation_px else "unresolved_extension",
            "contact_xy":tuple(cross),"max_segment_extension_px":distance}


def _trial_shapes():
    # Keep the same off-centre post center in projection relative to the visible
    # straight front length; proposed alternate chamfers alter the unknown end.
    variants = {"right_angle": TimberSpec(post_x=.72),
                "oblique_mild": TimberSpec(post_x=.72*(1-.04),bevel_x=.04,bevel_y=.16),
                "oblique_wide": TimberSpec(post_x=.72*(1-.06),bevel_x=.06,bevel_y=.165)}
    rows, meshes = {}, {}
    for name,spec in variants.items():
        poly = outline(spec)
        mesh = build_timber(spec)
        meshes[name] = mesh
        p = (spec.post_x,spec.depth*spec.post_depth)
        report = analyze_terrace(
            Deck(name,poly,spec.height,spec.deck_thickness,"wood"),
            supports=(Support("approximate_load_line_axis",p,spec.height-spec.deck_thickness),),
            rails=tuple(Rail(str(i),poly[i],poly[(i+1)%len(poly)],spec.height) for i in range(1,len(poly))),
            tolerance=.002,
        )
        rows[name] = {"parameters":asdict(spec),"scene_sha256":scene_sha256(mesh),
                      "plan":poly,"same_projected_post_fraction_prior":spec.post_x/(1-spec.bevel_x),
                      "acute_plan_angle_vs_front_deg":angle_delta((1.,0.),(spec.bevel_x,spec.bevel_y or spec.depth)),
                      "inspection":report}
    return rows, meshes


def _private_board(output, images, traces, meshes):
    canvas=Image.new("RGB",(2390,1720),"#eff2f5")
    draw=ImageDraw.Draw(canvas)
    normal=ImageFont.truetype("DejaVuSans.ttf",25)
    title=ImageFont.truetype("DejaVuSans.ttf",44)
    draw.text((40,27),"Terrasse bois : faces observées et formes 3D concurrentes",font=title,fill="#18333f")
    palette={"guard":"#46fff3","fascia":"#ffdf31","underside":"#ff884e","brace":"#ff67ac","post":"#aeed5c","occluder":"#77b3ff"}
    for i, crop, origin, name in (
        (3,(342,190,667,410),(40,120),"P3 · retour, sous-face réservée, poteau et deux bras"),
        (4,(299,403,390,607),(1015,120),"P4 · liaison sous-face, bras, poteau"),
        (5,(345,399,390,509),(1665,120),"P5 · bord masqué par la maçonnerie"),
    ):
        im=Image.fromarray(images[i])
        annotation=ImageDraw.Draw(im)
        for key,t in traces[i].items():
            if t:
                annotation.line((t.a,t.b),palette[key.split("_")[0]],width=2)
        im=im.crop(crop)
        im.thumbnail((910,550))
        ratio=min(910/im.width,550/im.height)
        im=im.resize((int(im.width*ratio),int(im.height*ratio)),Image.Resampling.NEAREST)
        canvas.paste(im,(origin[0],origin[1]+35))
        draw.text(origin,name,font=normal,fill="#18333f")
    draw.text((40,750),"Vues à caméra fixe. Les deux retours obliques sont envisagés, non mesurés.",font=normal,fill="#18333f")
    cameras=(Camera("perspective",(2.25,2.1,1.15),(.5,.2,.3),1.32),
             Camera("plan",(.5,.2,3),(.5,.2,0),1.32,up=(0,1,0)))
    for i,(name,mesh) in enumerate(meshes.items()):
        x=40+i*785
        titles=("Angle droit","Oblique étroit","Oblique large")
        draw.text((x,805),titles[i],font=normal,fill="#18333f")
        for j,view in enumerate(render_views(mesh,cameras,width=752,height=410)):
            with Image.open(BytesIO(view.image_png)) as image:
                canvas.paste(image,(x,850+j*420))
    canvas.save(output,quality=92)


def run(photos, *, private_board=None):
    images={}
    for i in (3,4,5):
        with Image.open(photos[i]) as im:
            images[i]=np.asarray(ImageOps.exif_transpose(im).convert("RGB").resize(
                RASTER3 if i==3 else RASTER4,Image.Resampling.LANCZOS))
    profiles=[]
    for scale,flip,contrast in CONFIGS:
        traces={}
        for i,corridors in ((3,P3),(4,P4),(5,P5)):
            lines=_detect(images[i],scale,flip,contrast)
            traces[i]={name:trace_corridor(lines,c) for name,c in corridors.items()}
        if not profiles:
            baseline=traces
        checks={
            "P3_left_to_soffit":_link(traces[3]["brace_left"],traces[3]["underside_front"],max_extrapolation_px=10),
            "P3_left_to_post":_link(traces[3]["brace_left"],traces[3]["post"],max_extrapolation_px=10),
            "P3_right_to_soffit":_link(traces[3]["brace_right"],traces[3]["underside_front"],max_extrapolation_px=10),
            "P3_right_to_post":_link(traces[3]["brace_right"],traces[3]["post"],max_extrapolation_px=10),
            "P4_brace_to_soffit":_link(traces[4]["brace"],traces[4]["underside"],max_extrapolation_px=12),
            "P4_brace_to_post":_link(traces[4]["brace"],traces[4]["post"],max_extrapolation_px=12),
        }
        profiles.append({"scale":scale,"flip":flip,"contrast":contrast,"P3_face":held_face_check(traces[3]),
                         "support_projections":checks,
                         "P5_guard_to_occluder":_link(traces[5]["guard"],traces[5]["occluder"],max_extrapolation_px=22),
                         "traces":{f"P{i}":{k:asdict(t) if t else None for k,t in v.items()} for i,v in traces.items()}})
    shapes,meshes=_trial_shapes()
    if private_board:
        _private_board(private_board,images,baseline,meshes)
    return {"owner_inputs":0,"metric_geometry_validated":False,"prior_geometry_imported":False,
            "orientation_measurements_are_image_only":True,
            "identifiable":["two projected faces when distinct return predicts held underside better",
                            "projected brace-to-deck and brace-to-post contact candidates where visible"],
            "unresolved":["right angle versus oblique in plan", "depth and bearing of supports",
                          "railing continuity behind masonry", "contact with main wall", "local terrain height",
                          "position of fascia and rail seams need not agree in projection"],
            "profiles":profiles,"plan_trials":shapes}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photos",type=Path,default=PHOTOS)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--private-board",type=Path,help="Local only: includes private photo crops")
    a=p.parse_args()
    write_json(a.output,run(validate_photos(a.photos),private_board=a.private_board))
