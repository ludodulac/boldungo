"""Blind, role-separated architectural diagnosis on the five real house photos.

Uses the last blind scene as reproducible starting point, not owner measurements
or other 3D source geometry. Photo marks below are coarse, manually reviewed
thumbnail loci; they are not a calibration or part identification.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from itertools import product
from pathlib import Path
from statistics import median

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from brickhouse.photo_scene_v2_render import diagnostic_mesh, _box, _quad
from brickhouse.render_inspection import Camera, MeshObject, inspect_views, render_views
from brickhouse.scene.photo_investigation import rectangle_aspect
from brickhouse.scene.recursive_photo_inquiry import investigate
from brickhouse.vision.architectural_priority import compare_architecture, evidence_from_comparison, inspect_architecture
from brickhouse.vision.photo_render_comparison import compare_view, mask_from_labels, render_label_evidence
from scripts import benchmark_blind_house as blind
from scripts import benchmark_recursive_house as previous
from scripts.benchmark_exterior_spatial import _write_obj
from scripts.investigate_street_photo import run_automatic


GARDEN_SIZE = (700, 315)
RIGHT_SIZE = (342, 760)
RIGHT_WALL = ((49, -23), (296, 215), (305, 516), (42, 614))
RIGHT_OPENINGS = {
    "facing_high_aperture": ((231, 183), (260, 205), (260, 282), (232, 273)),
    "facing_low_aperture": ((247, 466), (277, 470), (277, 516), (247, 528)),
}
GARDEN_UNKNOWN_APERTURES = ("rear-left dark rectangle under first window, partly hidden",
                             "rear-right dark rectangle above the balustrade, lower edge hidden")
FASCIA = ((263,190),(444,194),(477,202),(473,213),(266,205))
RAIL = ((262,149),(444,150),(478,164),(473,200),(267,193))
# P5 is not used to select the staircase. Wall anchors only determine its proxy
# camera; the independent lower-flight trace is used only to challenge picks.
P5_EAVE = ((155,155),(285,275))
P5_UPPER = ((169,213),(192,231),(190,291),(166,282))
P5_ROUTE = ((213,572),(103,450))
P3_ROUTE = ((79,256),(154,205))
PORTAL = {"4":{"visible_opening":((115,394),(201,389),(193,566),(112,574)),
               "alternate":"open recess vs through passage; up to the visible back only"},
          "5":{"visible_opening":((217,423),(291,418),(288,552),(219,556)),
               "alternate":"same opening suggested by paired jambs and cover; no metric view"}}
BASE_SETTINGS = {**previous.PROFILES["rail_return_taller"], "stair_parapets": True}
CAMERAS = (*blind.CAMERAS, Camera("passage",(-16,25,5.4),(.2,5.7,2.1),13,focal_px=1020))


def opening_regions(skew=0):
    """Reviewed P2 rectangle with sensitivity to an extrapolated near eave."""
    wall = np.asarray(RIGHT_WALL, np.float32)
    wall[0,1] += skew
    h = cv2.getPerspectiveTransform(wall, np.float32(((0,0),(1,0),(1,1),(0,1))))
    found = {}
    for key, polygon in RIGHT_OPENINGS.items():
        uv = cv2.perspectiveTransform(np.asarray([polygon],np.float32),h)[0]
        u0,v0=uv.min(axis=0)
        u1,v1=uv.max(axis=0)
        if not (0 < u0 < u1 < 1 and 0 < v0 < v1 <= 1.01):
            raise ValueError(f"{key} does not lie in the provisional wall plane: {uv}")
        found[key] = (float(u0),float(v0),float(u1), min(float(v1), .985))
    return found


def with_openings(mesh, wall, rectangles):
    w,d,h = (wall[k] for k in ("width","depth","height"))
    ops = [{"opening_id":k,"level_id":"main","type":"UNKNOWN","x_m":u0*d,
            "width_m":(u1-u0)*d,"height_m":(v1-v0)*h,"sill_above_floor_m":(1-v1)*h}
           for k,(u0,v0,u1,v1) in rectangles.items()]
    walls, omitted = diagnostic_mesh({"building":{"footprint":{"width_m":w,"depth_m":d},
                            "levels":[{"level_id":"main","floor_z_m":0,"height_m":h}]},
                            "facades":[{"side":"RIGHT","openings":ops}]})
    siding = next(o for o in walls if o.object_id == "facade:RIGHT")
    mesh = tuple(o for o in mesh if o.object_id != siding.object_id)
    for k,(u0,v0,u1,v1) in rectangles.items():
        x=w-.014*h # recessed witness, explicitly neither glass nor a vent label
        a,b=u0*d,u1*d
        low,high=(1-v1)*h,(1-v0)*h
        mesh += (MeshObject(k,_quad((x,a,low),(x,b,low),(x,b,high),(x,a,high)),(78,84,86)),)
    return (*mesh, MeshObject(siding.object_id,siding.triangles,(229,223,202)))


def with_masonry(mesh, wall, *, kind):
    """Competing transverse interfaces under an unchanged landing slab."""
    if kind == "open_frame":
        return mesh
    d,h = wall["depth"],wall["height"]
    x0=-.27*h; mouth=d*1.04; outer=x0+.022*h
    deck_bottom=h*(.36-.027)
    band=.024*h
    left=outer+.032*h
    right=-.049*h
    members=[
        ("masonry-outer-jamb",(outer,left,mouth-band,mouth,0,deck_bottom)),
        ("masonry-inner-jamb",(right,0,mouth-band,mouth,0,deck_bottom)),
        ("masonry-lintel",(left,right,mouth-band,mouth,deck_bottom-.043*h,deck_bottom))
    ]
    if kind == "solid_screen":
        members += [("masonry-infill",(left,right,mouth-band,mouth,0,deck_bottom-.043*h))]
    elif kind != "passage":
        raise ValueError(f"Unknown masonry type {kind}")
    return (*mesh, *(MeshObject(k,_box(*bounds),(210,201,181)) for k,bounds in members))


def with_deck_depth(mesh, wall, factor):
    # The wall-side edge remains at x=0. Only wood components move; masonry,
    # route, and roof cannot be improved through by-products of this hypothesis.
    if factor <= 0:
        raise ValueError("Deck factor must be positive")
    return tuple(MeshObject(o.object_id,tuple(tuple((x*factor,y,z) for x,y,z in tri)
                 for tri in o.triangles),o.rgb) if o.object_id.startswith("wood-") else o for o in mesh)


def routes(wall):
    d,h=wall["depth"],wall["height"]
    a,b,c=np.array([[-.42*h,1.28*d,0],[-.17*h,1.28*d,.16*h],[-.17*h,1.04*d,.36*h]])
    origin = tuple(tuple(p) for p in (a,b,c))
    variants={"reference":origin}
    # Detour amount is dimensionless relative to the blind envelope. Vary only
    # the departure direction, leaving the turn and the landing contact fixed.
    for delta in (-.26,-.16,-.08,.08,.16,.26):
        v=a+np.array((0,delta*d,0))
        variants[f"start_y_{delta:+.2f}"]=(tuple(v),tuple(b),tuple(c))
    return variants


def with_route(mesh, wall, route):
    mesh=tuple(o for o in mesh if not o.object_id.startswith(("symbolic-stair","stair-parapet")))
    h=wall["height"]
    for i,(start,end) in enumerate(zip(route,route[1:])):
        p,q=np.asarray(start),np.asarray(end)
        v=q-p
        offset=np.array([-v[1],v[0],0.])
        offset*=h*.057 / np.linalg.norm(offset)
        mesh += (MeshObject(f"symbolic-stair-run-{i}",
                 _quad(p-offset,q-offset,q+offset,p+offset),(184,173,149)),)
        if i==0:
            up=np.array([0,0,h*.125])
            for s in (-1,1):
                a,b=p+s*offset,q+s*offset
                far=s*offset*.37
                aa,bb=a+far,b+far
                mesh += (MeshObject(f"stair-parapet-proxy-{s}", _quad(a,b,b+up,a+up)
                         +_quad(aa,bb,bb+up,aa+up)+_quad(a,aa,aa+up,a+up)
                         +_quad(b,bb,bb+up,b+up)+_quad(a+up,b+up,bb+up,aa+up)
                         +_quad(a,b,bb,aa),(216,210,194)),)
    return mesh


def p5_cameras(wall):
    d,h=wall["depth"],wall["height"]
    # P5 lens remains unknown. Eave and upper-opening contacts only, no stair
    # coordinates in this fit, no imported dimensions. Reject mirrored solutions.
    xyz=np.float64([(0,d,h),(0,0,h),(.01,d*.945,h*.91),(.01,d*.815,h*.91),
                   (.01,d*.815,h*.68),(.01,d*.945,h*.68)])
    uv=np.float64([*P5_EAVE,*P5_UPPER])
    for focal in (420.,650.,900.):
        k=np.float64([[focal,0,171],[0,focal,380],[0,0,1]])
        ok,rvec,tvec=cv2.solvePnP(xyz,uv,k,None,flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok:
            continue
        r,_=cv2.Rodrigues(rvec); eye=(-r.T@tvec).ravel()
        if eye[0]>=0 or eye[1]<d*.5:
            continue
        proj,z=cv2.projectPoints(xyz,rvec,tvec,k,None)[0].reshape(-1,2), (xyz@r.T+tvec.ravel())[:,2]
        rms=float(np.sqrt(np.mean(np.sum((proj-uv)**2,axis=1))))
        if rms<=22 and np.min(z)>0:
            yield focal,k,rvec,tvec,rms


def stair_trials(wall):
    """Keep projected directional improvement distinct from true 3D validation."""
    result={}
    cameras=list(p5_cameras(wall))
    for label,route in routes(wall).items():
        p3=[];p5=[]
        for yaw in (.11,.22,.33):
            cam=previous.wall_camera(wall,yaw)
            pred=[previous.project(cam,p) for p in route[:2]]
            comparison=compare_view({"stairs":P3_ROUTE},{"stairs":pred},projection="proxy",partition="fit")
            p3.append(comparison["metrics"]["stair_direction"]["angle_deg"])
        for f,k,r,t,rms in cameras:
            xyz=np.float64(route[:2])
            rotation,_=cv2.Rodrigues(r)
            depths=(xyz@rotation.T+t.ravel())[:,2]
            if min(depths) <= 0:
                p5.append({"focal_px":f,"anchor_rms_px":rms,"angle_error_deg":None,
                           "status":"route behind camera under this pose"})
                continue
            pred=cv2.projectPoints(xyz,r,t,k,None)[0].reshape(-1,2)
            result_row=compare_view({"stairs":P5_ROUTE},{"stairs":pred},projection="proxy",partition="holdout")
            p5.append({"focal_px":f,"anchor_rms_px":rms,
                       "angle_error_deg":result_row["metrics"]["stair_direction"]["angle_deg"]})
        result[label]={"P3_angle_error_deg":p3,"P5_checks":p5,
                       "route_xyz_provisional":route}
    baseline=median(result["reference"]["P3_angle_error_deg"])
    best=min(result,key=lambda n:median(result[n]["P3_angle_error_deg"]))
    prior, new=result["reference"]["P5_checks"],result[best]["P5_checks"]
    supported=bool(prior and all(a["angle_error_deg"] is not None and b["angle_error_deg"] is not None
                   and b["angle_error_deg"]<=a["angle_error_deg"]-1
                   for a,b in zip(prior,new,strict=True)))
    return {"trials":result,"fit_best":best,"fit_baseline_median_deg":baseline,
            "fit_best_median_deg":median(result[best]["P3_angle_error_deg"]),
            "independent_proxy_agrees":supported,"validated":False,
            "geometry_selected":"reference",
            "why":"P5 uses a non-metric proxy, excluded from fitting; reconstruction remains undetermined"}


def deck_trials(mesh, wall):
    refs={"deck_fascia":previous.polygon(FASCIA), "guardrail":previous.polygon(RAIL),
          "mixed":previous.polygon(previous.P3["terrace"])}
    result={}
    z=.33*wall["height"]
    taller_rail=tuple(MeshObject(o.object_id,tuple(tuple((x,y,z+(a-z)*1.5) for x,y,a in t)
                      for t in o.triangles),o.rgb) if o.object_id.startswith("wood-rail") else o for o in mesh)
    for name,candidate in {"unchanged":mesh,"shallower":with_deck_depth(mesh,wall,.70),
                           "deeper":with_deck_depth(mesh,wall,1.30),"rail_only":taller_rail}.items():
        scores=[]
        for yaw in (.11,.22,.33):
            cam=previous.wall_camera(wall,yaw)
            evidence=render_label_evidence(candidate,cam,width=GARDEN_SIZE[0],height=GARDEN_SIZE[1])
            rail=mask_from_labels(evidence,"wood-rail")
            deck=mask_from_labels(evidence,"wood-deck")
            bands={"deck_fascia":deck,"guardrail":previous.terrace_envelope(rail),
                   "mixed":previous.terrace_envelope(deck | rail)}
            scores.append({key:compare_view({"terrace":refs[key]},{"terrace":band},
                          projection="proxy",partition="fit")["metrics"]["terrace"] for key,band in bands.items()})
        result[name]={"scores":scores,"fascia_median_iou":median(s["deck_fascia"]["iou"] for s in scores),
                      "rail_median_iou":median(s["guardrail"]["iou"] for s in scores),
                      "mixed_median_iou":median(s["mixed"]["iou"] for s in scores),
                      "slab_changed": next(o for o in candidate if o.object_id=="wood-deck") !=
                                      next(o for o in mesh if o.object_id=="wood-deck")}
    return {"profiles":result,"wood_deck_depth_selected":None,
            "why":"P3 has a possible return but only approximate perspective; opposite beam and contact are not independently aligned."}


def _row(metric, component, *, loss=None, view_id, sha=None, evidence_id, projection="unknown", partition="fit", reason=None):
    return {"metric":metric,"component":component,"loss":loss,"projection":projection,
            "partition":partition,"view_id":view_id,"photo_source_id":sha,
            "alignment_id":None if projection=="unknown" else view_id,
            "evidence_id":evidence_id,"reason":reason}


def write_json(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def frames_for(mesh, out, name):
    size=(980,720)
    frames=render_views(mesh,CAMERAS,width=size[0],height=size[1])
    review=inspect_views(mesh,CAMERAS,frames,width=size[0],height=size[1])
    if not review["render_consistent"]:
        raise ValueError("Comparison frames disagree with the model")
    for frame in frames:
        if any(min(p.bounds_px[:2])<=0 or p.bounds_px[2]>=size[0]-1 or p.bounds_px[3]>=size[1]-1
               for p in frame.object_pixels if p.bounds_px):
            raise ValueError(f"{name}/{frame.camera.view_id} clipped")
        (out/f"{name}-{frame.camera.view_id}.png").write_bytes(frame.image_png)
    _write_obj(out/f"{name}.obj",mesh)
    return frames,review


def board(out, names, views, title, labels, stem):
    im=Image.new("RGB",(1760,85+485*len(views)),"#f5f6f8")
    draw=ImageDraw.Draw(im)
    heading=ImageFont.truetype("DejaVuSans.ttf",30)
    font=ImageFont.truetype("DejaVuSans.ttf",24)
    draw.text((34,15),title,font=heading,fill="#28323b")
    for i,label in enumerate(labels):
        draw.text((34+i*880,54),label,font=font,fill="#374853")
    for row,(view, label) in enumerate(views):
        images=[Image.open(out/f"{n}-{view}.png").convert("RGB") for n in names]
        coords=np.concatenate([np.argwhere(np.any(np.asarray(tile)!=(245,246,248),axis=2))
                               for tile in images])
        y0,x0=coords.min(axis=0)-17; y1,x1=coords.max(axis=0)+18
        for col,tile in enumerate(images):
            tile=tile.crop((x0,y0,x1,y1))
            tile.thumbnail((827,441))
            im.paste(tile,(col*880+(880-tile.width)//2,117+row*485))
            draw.text((34+col*880,90+row*485),label,font=font,fill="#535c66")
    im.save(out/f"{stem}.webp",quality=89)


def _groups(mesh):
    prefixes = {
        "walls":("facade:", "gable:"), "roof":("roof:",),
        "wood_deck":("wood-deck",), "wood_support":("wood-support",),
        "wood_brace":("wood-brace",), "guardrail":("wood-rail",),
        "masonry":("masonry-", "landing-outer-return"),
        "landing":("landing-slab",), "stair":("symbolic-stair",),
        "parapets":("landing-parapet","stair-parapet"), "chimney":("chimney-",),
        "terrain":("terrain-",),
        **{key:(key,) for key in RIGHT_OPENINGS},
    }
    return {key:tuple(o.object_id for o in mesh if o.object_id.startswith(p))
            for key,p in prefixes.items()}


def modeled_components(mesh, wall, frames):
    from brickhouse.vision.architectural_components import ContactProbe, inspect_components

    h,d=wall["height"],wall["depth"]
    z=(.33-.018)*h
    groups=_groups(mesh)
    joints=(
        ContactProbe("wood_post_under_deck","wood_support","wood_deck",((-.24*h,d*.37,z),)),
        ContactProbe("stair_arrives_at_landing","stair","landing",((-.17*h,d*1.04,h*.36),)),
        ContactProbe("nominal_jamb_at_slab","masonry","landing",
                     ((-.06*h,.5*(1.04+1.04-.024*h/d)*d,h*(.36-.027)),)),
        ContactProbe("support_reaches_local_grade","wood_support","terrain",()),
        ContactProbe("chimney_has_roof_host","chimney","roof",()),
    )
    renders=tuple(render_label_evidence(mesh, f.camera, width=680,height=490)
                  for f in frames if f.camera.view_id in {"terrasse","rue","passage"})
    return inspect_components(mesh,groups,renders=renders,contacts=joints,
        axes={"wood_deck":(0,1),"guardrail":(0,1),"landing":(1,0),"masonry":(1,0)})


def priority_rows(mesh, wall, sources, ranks, *, route_key, deck_key, passage_kind):
    out=[]
    for i,yaw in enumerate((.11,.22,.33)):
        cam=previous.wall_camera(wall,yaw)
        _, prediction=previous.model_p3(mesh,cam,wall)
        comparison=compare_view(previous.photo_p3(),prediction,projection="proxy",
                                partition="fit",view_id=f"P3-{i}",alignment_id=f"eaves-{i}",
                                photo_source_id=sources[2])
        rows=evidence_from_comparison(comparison)
        out.extend(row for row in rows if row["metric"]!="stair_direction")
        for key,metric in (("deck_fascia","deck_fascia"),("guardrail","guardrail")):
            loss=ranks["deck"]["profiles"][deck_key]["scores"][i][key]["loss"]
            out.append(_row(metric,"terrace",loss=loss,view_id=f"P3-{i}",sha=sources[2],
                            evidence_id=f"P3-{key}-mask",projection="proxy",
                            reason="Projected edge/fascia only, not a 3D plan measurement" if key=="deck_fascia" else None))
        deg=ranks["stair"]["trials"][route_key]["P3_angle_error_deg"][i]
        out.append(_row("stair_direction","stair",loss=deg/180,view_id=f"P3-{i}",sha=sources[2],
                        evidence_id="P3-ordered-flight",projection="proxy"))
    for i,result in enumerate(ranks["stair"]["trials"][route_key]["P5_checks"]):
        deg=result["angle_error_deg"]
        out.append(_row("stair_direction","stair",loss=deg/180 if deg is not None else None,
                        view_id=f"P5-pose-{i}",sha=sources[4],evidence_id="P5-ordered-flight",
                        projection="proxy",partition="holdout"))
    for metric, role, source, why in (
        ("massing","building","P4","The rear extent is not constrained by an unoccluded silhouette"),
        ("orientation","building","P5","Compass and complete camera chain not established"),
        ("building_position","building","P2","No multi-view datum ties site to house"),
        ("deck_width","terrace","P3","Fascia extent is not its true longitudinal width"),
        ("deck_footprint","terrace","P3","Top and hidden attachment edge are not observed"),
        ("deck_depth","terrace","P4","Opposite edge obscured or out of frame"),
        ("deck_height","terrace","P3","Local grade under deck is unknown"),
        ("support_position","terrace","P3","One post seen, axes and depth not established"),
        ("support_contact","terrace","P3","Ground contact visually occluded; modeled contact separate"),
        ("terrain_levels","terrain","P2","Street–façade contact and relative levels not measured"),
        ("chimney_roof_contact","chimney","P1","Possible chimney silhouette; host not established"),
        ("opening_host","chimney","P5","Different views not linked to the same roof protrusion"),
        ("opening_presence","garden-low-openings","P3","Two dark regions partly occluded; don't invent sill heights"),
    ):
        out.append(_row(metric,role,view_id=source,sha=sources[int(source[1:])-1],
                        evidence_id=f"{source}-review-{metric}",partition="holdout" if source=="P5" else "fit",
                        reason=why))
    by_id={o.object_id for o in mesh}
    for key in RIGHT_OPENINGS:
        out.append(_row("opening_presence",key,loss=float(key not in by_id),view_id="P2",sha=sources[1],
                        evidence_id=f"P2-{key}-photographic-candidate",projection="proxy",
                        reason="Match of component existence only; aperture type and true position are unresolved"))
    for source in ("4","5"):
        # A hole without any front wall is not a masonry passage. Distinguish
        # its bounding volume from the unobstructed nominal interior.
        out.append(_row("masonry_volume","landing-passage",loss=float(passage_kind=="open_frame"),
                        view_id=f"P{source}",sha=sources[int(source)-1],
                        evidence_id=f"P{source}-cover-jambs",projection="proxy",
                        partition="holdout" if source=="5" else "fit"))
    throat=_nominal_passage(mesh,wall)
    out.append(_row("passage_clearance","landing-passage",
                    loss=throat["blocked"]/throat["rays"],
                    view_id="nominal-portal-void", evidence_id="modeled-portal-module",
                    projection="model",reason="Bounded horizontal throat ray bundle, not full route clearance"))
    return out


def _nominal_passage(mesh, wall):
    """Check a horizontal throat ray bundle against actual triangles.

    This tests the modeled throat only, not conditions behind it or compliance.
    """
    h,d = wall["height"],wall["depth"]
    xs=np.linspace(-.19*h,-.075*h,num=5)
    zs=np.linspace(.09*h,.23*h,num=5)
    y0,y1=d*1.04+.03*h,d*1.04-.06*h
    blocked=set()
    for obj in mesh:
        if not obj.object_id.startswith(("masonry", "landing-outer-return","landing-slab",
                                         "symbolic-stair", "stair-parapet")):
            continue
        for tri in obj.triangles:
            a,b,c=np.array(tri)
            yz=np.column_stack(((b-a)[[0,2]],(c-a)[[0,2]]))
            if abs(np.linalg.det(yz))<1e-10:
                continue
            for i,(x,z) in enumerate(product(xs,zs)):
                u,v=np.linalg.solve(yz,np.array([x,z])-a[[0,2]])
                if u>=-1e-9 and v>=-1e-9 and u+v<=1.000000001:
                    y=a[1]+u*(b[1]-a[1])+v*(c[1]-a[1])
                    if y1<=y<=y0:
                        blocked.add(i)
    return {"rays":len(xs)*len(zs),"blocked":len(blocked),"scope":"nominal throat only"}


def run(out, directory=blind.BENCH):
    raw=blind.build(directory=directory)
    dimensions=raw["cycles"]["reviewed"]["wall"]
    sources=raw["photo_sha256"]
    regions=raw["front_regions"]
    baseline=blind.model(dimensions,regions,True,True,annex_variant=BASE_SETTINGS)[0]
    apertures=with_openings(baseline,dimensions,opening_regions())
    passage=with_masonry(apertures,dimensions,kind="passage")
    filled=with_masonry(apertures,dimensions,kind="solid_screen")
    ratio, conditioning=rectangle_aspect(RIGHT_WALL,RIGHT_SIZE,(320,420,520,650,800,1000,1300),
                                         corner_px=12)
    ranks={"stair":stair_trials(dimensions),"deck":deck_trials(baseline,dimensions),
           "main_side_aspect":{"source":"P2 reviewed extrapolation; base on sloped ground is not a horizontal datum",
                               "ratio_interval":asdict(ratio) if ratio else None,
                               "pinhole_sensitivity":conditioning,
                               "conditional_side_depth_m":dimensions["height"]*ratio.center if ratio else None,
                               "geometry_changed":False,
                               "reason":"The ground edge and eave contact are not the two edges of an established rectangle."}}
    best=ranks["stair"]["fit_best"]
    candidate=with_route(passage,dimensions,routes(dimensions)[best])
    meshes={"00-fdb843e":baseline,"01-openings":apertures,
            "02-open-mouth":passage,"03-stair-fit-only":candidate}
    layouts=[("00-fdb843e","reference","open_frame",baseline),
             ("01-openings","reference","open_frame",apertures),
             ("02-open-mouth","reference","passage",passage),
             ("03-stair-fit-only",best,"passage",candidate),
             ("04-filled-rejected","reference","solid_screen",filled)]
    audits={k:inspect_architecture(priority_rows(m,dimensions,sources,ranks,route_key=r,
             deck_key="unchanged",passage_kind=t)) for k,r,t,m in layouts}
    component,checks,hashes={}, {}, {}
    for name,mesh in meshes.items():
        frames,review=frames_for(mesh,out,name)
        component[name]=modeled_components(mesh,dimensions,frames)
        hashes[name]={"scene_sha256":review["scene_sha256"],"views":{f.camera.view_id:f.image_sha256 for f in frames}}
    for name,a,b in (("opening_cycle","00-fdb843e","01-openings"),
                     ("masonry_cycle","01-openings","02-open-mouth"),
                     ("stair_cycle","02-open-mouth","03-stair-fit-only"),
                     ("filled_screen","02-open-mouth","04-filled-rejected")):
        checks[name]=compare_architecture(audits[a],audits[b])
    signals=run_automatic(directory)["observations"]
    signals.update({"opening":{"aperture_candidate":True,"missing_render_candidate":True},
                 "chimney":{"roof_protrusion":True},"masonry":{"solid_volume_candidate":True},
                 "stair":{"route_candidate":True},"terrace":{"platform_candidate":True}})
    signals["terrain"]["ground_contact_candidate"]=True
    investigation=investigate(signals,max_questions=115,max_rounds=6)
    return {
        "mode":"no_owner_dimensions","owner_measurements_used":0,
        "photo_sha256":sources,"blind_width":raw["revised_width"],"wall":dimensions,
        "observations":{"right_opening_candidates_P2":RIGHT_OPENINGS,
                        "right_uv_sensitivity":{skew:opening_regions(skew) for skew in (-12,0,12)},
                        "masonry_opening_P4_P5":PORTAL,"uncut_garden_candidates_P3":GARDEN_UNKNOWN_APERTURES,
                        "verified_canonical_terrain":False,"verified_chimney_host":False},
        "ranked_experiments":ranks,"priorities":audits,"scene_components":component,"decisions":checks,
        "visible_right_openings": {
            name:sum(p["views"].get("rue",{}).get("visible_pixels",0)>0 for key,p in rows["components"].items()
                     if key in RIGHT_OPENINGS) for name,rows in component.items()},
        "nominal_modeled_void":{name:_nominal_passage(m,dimensions) for name,m in (
                                ("open_frame",apertures),("open_mouth",passage),("filled",filled))},
        "investigation":investigation,"canonical_scene_changed":False,"render_revisions":hashes
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    opt=parser.parse_args()
    opt.output.mkdir(parents=True,exist_ok=False)
    report=run(opt.output)
    write_json(opt.output/"priority-blind.json",report)
    board(opt.output,("00-fdb843e","02-open-mouth"),
          (("terrasse","Côté jardin"),("rue","Côté rue"),("passage","Vers le passage"),
           ("facade","Façade avant")),
          "Maison entière : ouvertures et masse maçonnée",("Avant (fdb843e)","Variante provisoire"),
          "maison-entiere-avant-apres")
    board(opt.output,("01-openings","02-open-mouth"),
          (("passage","Vers le passage"),("arriere","Vue arrière"),("terrasse","Côté jardin")),
          "Essai de raccordement sous le palier",("Ouvertures seules","Ajout des jambages et du linteau"),
          "maconnerie-avant-apres")
    board(opt.output,("02-open-mouth","03-stair-fit-only"),
          (("terrasse","Côté jardin"),("passage","Vers le passage"),("arriere","Vue arrière")),
          "Essai de rotation du départ d’escalier",("Départ conservé","Variante non retenue"),
          "escalier-controle-independant")


if __name__=="__main__":
    main()
