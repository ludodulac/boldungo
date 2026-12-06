"""Fresh, unitless architectural hypotheses from five reviewed photographs.

The only inputs are image bytes. Pixel observations below refer to downsized
copies of those images, not a survey, a prior scene or physical measurements.
The uncertainty is structural: alternatives remain visible, not averaged.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from statistics import median

import numpy as np
from PIL import Image

from brickhouse.photo_scene_v2_render import _box, _quad
from brickhouse.render_inspection import MeshObject


# (width, height) of review copies; P3 is landscape. Boundaries hidden by garden
# clutter, crops and neighbouring walls are estimated and marked in the report.
OBSERVATIONS = (
    {"size": (405, 900), "wall": ((23,313),(373,281),(372,616),(5,607)),
     "ridge": (185,257),
     "openings": (((85,322),(137,318),(132,383),(78,390)),
                  ((250,310),(312,306),(311,374),(246,380)),
                  ((76,424),(129,421),(124,479),(71,481)),
                  ((248,424),(309,423),(306,486),(244,486)),
                  ((85,543),(119,542),(118,589),(82,592)),
                  ((235,532),(310,532),(312,623),(234,619))),
     "uncertainty": "right base behind plants; door supports ground datum only at front"},
    {"size": (405, 900), "wall": ((55,-22),(350,251),(361,615),(48,719)),
     "openings": (((274,213),(303,235),(304,332),(273,319)),
                  ((294,551),(331,556),(332,617),(294,619))),
     "uncertainty": "near roof corner above frame; street base not a common horizontal level"},
    {"size": (960, 432), "wall": ((334,54),(661,40),(660,373),(326,387)),
     "deck_front": ((354,270),(618,275)),
     "deck_return": ((618,275),(657,282)),
     "openings": (((355,74),(399,71),(401,139),(352,141)),
                  ((359,185),(393,184),(393,203),(359,203)),
                  ((540,179),(603,177),(603,204),(540,204))),
     "uncertainty": "base, left end of fascia and two lower sills masked"},
    {"size": (405, 900), "portal": ((140,464),(238,463),(232,704),(131,695)),
     "landing": ((139,363),(255,354),(319,390)),
     "undercroft": "negative space through opening visible; interior connection not measured",
     "uncertainty": "near stair cropped; opening partly behind vegetation and porch contents"},
    {"size": (405, 900), "parapet": ((284,650),(112,510),(211,431)),
     "portal": ((260,500),(344,496),(342,642),(259,651)),
     "stack_left": ((62,109),(105,85),(118,192),(52,197)),
     "stack_right": ((294,276),(318,270),(323,309),(291,312)),
     "uncertainty": "junction of neighbour and rear masonry; chimney ownership unresolved"},
)

PHOTO_IDS = (
    "81f064aa642f3e51c284473583e9c48016535177510b2cddde8f60676f87fa07",
    "490a9058e9de9b689860256e4b9bb22f16111256106cc48fd90612c5ae3c6ec3",
    "4b53ec191f74a9c9b4c29a960eb15af60c3ad3337e8c8b19b2bab8ffe797e0dc",
    "ca8488a165ecbd687c4c2c6b42b989e57becca0c2684c01b2dd6b6bcc9c02733",
    "690b83c1af13f7a68a31e5a30a1d14d9967c565c647661743ac8d46732874093",
)

WALL = (224,218,194)
ROOF = (97,108,118)
CONCRETE = (199,192,169)
FILL = (68,76,77)
WOOD = (149,101,64)
GRADE = (158,150,127)


def _paths(paths):
    if isinstance(paths, dict):
        paths = [paths[i] for i in range(1,6)]
    paths = [Path(p) for p in paths]
    if len(paths) != 5:
        raise ValueError("Five source photographs are required in order.")
    data=[]
    for p,o,expected in zip(paths,OBSERVATIONS,PHOTO_IDS,strict=True):
        with Image.open(p) as im:
            w,h=im.size
        rw,rh=o["size"]
        if abs(w/h-rw/rh)>.012:
            raise ValueError("Input image aspect does not match the reviewed view.")
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        if sha != expected:
            raise ValueError("Reviewed original photo identity mismatch; check order and image bytes.")
        data.append({"sha256":sha,"size":[w,h]})
    return data


def _homography(points):
    dst=((0,1),(1,1),(1,0),(0,0))
    system=[]; rhs=[]
    for (x,y),(u,v) in zip(points,dst,strict=True):
        system.extend(((x,y,1,0,0,0,-u*x,-u*y),(0,0,0,x,y,1,-v*x,-v*y)))
        rhs.extend((u,v))
    return np.r_[np.linalg.solve(system,rhs),1].reshape((3,3))


def _map(points, h):
    p=np.asarray(points)
    q=np.column_stack((p,np.ones(len(p))))@h.T
    return q[:,:2]/q[:,2,None]


def _ratio(quad):
    """Average of opposite projected spans; only a coarse shape proxy."""
    a,b,c,d=np.asarray(quad)
    w=(np.linalg.norm(b-a)+np.linalg.norm(c-d))/2
    h=(np.linalg.norm(d-a)+np.linalg.norm(c-b))/2
    return float(w/h)


def _window_regions(obs, span, z, *, flip=False, hidden_sills=None):
    rows=[]
    for i,coords in enumerate(obs["openings"]):
        uv=_map(coords,_homography(obs["wall"]))
        a,c=uv.min(axis=0); b,d=uv.max(axis=0)
        if hidden_sills and i in hidden_sills:
            c=hidden_sills[i]/z
        if flip:
            a,b=1-b,1-a
        rows.append((max(.008,a)*span,min(.992,b)*span,max(.005,c)*z,min(.987,d)*z))
    return rows


def _wall(objects, name, span, height, windows, surface, *, bottom=0):
    # Tessellate stone around apertures; dark markers recessed rather than
    # painting on solid walls. No material/function inferred from the RGB tint.
    xs=sorted({0.,span,*[x for a,b,_,_ in windows for x in (a,b)]})
    zs=sorted({bottom,height,*[z for _,_,a,b in windows for z in (a,b)]})
    triangles=[]
    for a,b in zip(xs,xs[1:]):
        for c,d in zip(zs,zs[1:]):
            if any(u<(a+b)/2<v and l<(c+d)/2<r for u,v,l,r in windows):
                continue
            triangles.extend(_quad(surface(a,c,0),surface(b,c,0),surface(b,d,0),surface(a,d,0)))
    objects.append(MeshObject(name,tuple(triangles),WALL))
    for i,(a,b,c,d) in enumerate(windows):
        objects.append(MeshObject(f"{name}-opening-{i+1}",
            _quad(surface(a,c,.009),surface(b,c,.009),surface(b,d,.009),surface(a,d,.009)),FILL))


def _block(objects,name,xyz,color):
    objects.append(MeshObject(name,_box(*map(float,xyz)),color))


def _axis(points):
    a,b=np.array(points,dtype=float)
    return float(np.degrees(np.arctan2(-(b-a)[1],(b-a)[0])))


def _stair_edges(direction,end,width,terminal_face):
    d=np.asarray(direction,dtype=float)
    b=np.asarray(end,dtype=float)
    unit=np.r_[-d[1],d[0],0.]; unit*=width/2/np.linalg.norm(unit)
    final=unit.copy()
    if terminal_face is not None:
        axis, lo, hi = terminal_face
        if axis not in (0,1) or abs(d[axis])<1e-8:
            raise ValueError("Flight is parallel to landing boundary")
        # Translate each nominal edge longitudinally until it touches the
        # plane. Respect the same centreline and transverse flight width.
        shift=-unit[axis]/d[axis]
        if abs(shift)>=.75:
            raise ValueError("Miter would distort the flight beyond the allowed envelope")
        final += np.r_[d[:2]*shift,0.]
        transverse=1-axis
        # Include the symbolic parapet thickness in the envelope check.
        if not lo<=b[transverse]-abs(final[transverse])*1.24<=b[transverse]+abs(final[transverse])*1.24<=hi:
            raise ValueError("Miter does not fit inside the receiving slab")
    return unit,final


def _flight(objects, name, start, end, width, n, *, terminal_face=None):
    """Build symbolic treads, optionally mitering them to a landing face.

    The landing is kept fixed. A straight seam is allowed only if both ends
    fit within the receiving slab, and every tread stays forward in plan.
    """
    a,b=map(np.asarray,(start,end)); d=b-a
    unit,final=_stair_edges(d,b,width,terminal_face)
    tris=[]
    def side(t):
        return unit if terminal_face is None else unit+(final-unit)*t
    for i in range(n):
        low=a+d*i/n; high=a+d*(i+1)/n
        start_side,end_side=side(i/n),side((i+1)/n)
        middle=low.copy(); middle[2]=high[2]
        tris.extend(_quad(low-start_side, low+start_side, middle+start_side,middle-start_side))
        tris.extend(_quad(middle-start_side,middle+start_side,high+end_side,high-end_side))
    objects.append(MeshObject(name,tuple(tris),CONCRETE))
    for sign in (-1,1):
        inset=sign*unit
        far_inset=sign*final
        top=np.array([0.,0.,.079])
        p,q=a+inset,b+far_inset
        out=p+inset*.24; far=q+far_inset*.24
        skin=(_quad(p,q,q+top,p+top)+_quad(out,far,far+top,out+top)
              +_quad(p+top,q+top,far+top,out+top))
        objects.append(MeshObject(f"{name}-parapet-{sign}",skin,(213,208,187)))


def _beam_between(objects, name, p, q, thickness, color):
    p,q=np.asarray(p,dtype=float),np.asarray(q,dtype=float)
    d=q-p
    ref=(0,0,1) if abs(d[2])/np.linalg.norm(d)<.95 else (1,0,0)
    a=np.cross(d,ref); a*=thickness/(2*np.linalg.norm(a))
    b=np.cross(d,a); b*=thickness/(2*np.linalg.norm(b))
    pts=[p-a-b,p+a-b,p+a+b,p-a+b,q-a-b,q+a-b,q+a+b,q-a+b]
    faces=((0,1,2,3),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))
    tri=tuple(t for f in faces for t in _quad(*(pts[i] for i in f)))
    objects.append(MeshObject(name,tri,color))


def build(paths, style="visual", *, miter_landing=False, open_landing_access=False):
    """Build fresh photo hypotheses in units of a reviewed front wall width."""
    if style not in {"visual","constructive"}:
        raise ValueError("Choose visual or constructive.")
    if open_landing_access and not miter_landing:
        raise ValueError("Access aperture requires an aligned endpoint")
    photos=_paths(paths)
    front, street, garden, _near, rear=OBSERVATIONS
    fp=_ratio(front["wall"])
    gp=_ratio(garden["wall"])
    # The first reading follows projected proportions; the second puts greater
    # weight on nearly vertical front lines and allows a deeper garden wall.
    eaves=(1/fp)*(.94 if style=="visual" else 1.03)
    depth=gp*eaves*(.94 if style=="visual" else 1.12)
    gx,gz=_map([front["ridge"]],_homography(front["wall"]))[0]
    peak=eaves*(1+max(.04,float(gz-1)))
    ridge=float(gx)
    deck_profile=median(_map(garden["deck_front"],_homography(garden["wall"]))[:,1])
    deck=float(deck_profile)*eaves
    grown=style=="constructive"
    objs=[]
    front_regions=_window_regions(front,1.,eaves)
    right_regions=_window_regions(street,depth,eaves)
    garden_regions=_window_regions(garden,depth,eaves,flip=True,hidden_sills={1:deck-.003,2:deck-.003})
    _wall(objs,"front-wall",1.,eaves,front_regions,lambda u,z,t:(u,t,z),bottom=-.05)
    _wall(objs,"street-wall",depth,eaves,right_regions,lambda u,z,t:(1-t,u,z),bottom=-.05)
    _wall(objs,"garden-wall",depth,eaves,garden_regions,lambda u,z,t:(t,u,z),bottom=-.05)
    _wall(objs,"rear-wall-envelope",1.,eaves,[],lambda u,z,t:(u,depth-t,z),bottom=-.05)
    # Preserve the gable even where rear visibility/ownership is contradictory.
    for y,name in ((0.,"front"),(depth,"rear")):
        objs.append(MeshObject(f"{name}-gable",(((0.,y,eaves),(1.,y,eaves),(ridge,y,peak)),),WALL))
    for i,bord in enumerate((-.018,1.018)):
        z=eaves+.008
        _beam_between(objs,f"eave-fascia-{i}",(bord,-.024,z),(bord,depth+.024,z),.015,ROOF)
        obj=MeshObject(f"roof-slope-{i}",_quad((bord,-.024,z),(bord,depth+.024,z),
                          (ridge,depth+.024,peak+.008),(ridge,-.024,peak+.008)),ROOF)
        objs.append(obj)

    # P3: frontage parallel to building and short return wrapping the far end
    # in the image. P4–P5: accessible concrete head independently identified.
    fascia=_map(garden["deck_front"],_homography(garden["wall"]))
    a,b=sorted(float((1-f[0])*depth) for f in fascia)
    front_y=max(.013,a-.092*depth)
    turn_y=min(depth-.046,b+.035*depth)
    by=.27 if grown else .22
    outer=-by
    masonry_x=outer-.027 if grown else outer-.015
    masonry_end=depth+.076
    floor_z=deck+(.004 if grown else 0.)
    _block(objs,"timber-deck",(outer,0.,front_y,turn_y,deck-.026,deck),WOOD)
    _block(objs,"timber-deck-fascia",(outer-.006,outer+.005,front_y,turn_y,deck-.036,deck+.001),WOOD)
    y_post=front_y+.40*(turn_y-front_y)
    x_post=outer+.021
    def garden_ground(y):
        return -.039-.009*(y-front_y+.074)/(depth+.24-front_y+.074)
    _beam_between(objs,"timber-post-witness",(x_post,y_post,garden_ground(y_post)),
                  (x_post,y_post,deck-.026),.019,WOOD)
    for i,delta in enumerate((-.10,.10)):
        _beam_between(objs,f"timber-brace-{i}",(x_post,y_post,deck-.116),
                      (x_post,y_post+delta,deck-.026),.012,WOOD)
    rail_h=.150*eaves
    for i,((x0,y0),(x1,y1)) in enumerate((((outer,front_y),(outer,turn_y)),((outer,front_y),(.0,front_y)))):
        _beam_between(objs,f"guardrail-rail-{i}",(x0,y0,deck+rail_h),(x1,y1,deck+rail_h),.012,WOOD)
        n=max(4,round(np.hypot(x1-x0,y1-y0)/.033))
        for j,t in enumerate(np.linspace(0,1,n)):
            x=x0+(x1-x0)*t; y=y0+(y1-y0)*t
            _beam_between(objs,f"guardrail-post-{i}-{j}",(x,y,deck),(x,y,deck+rail_h),.008,WOOD)

    _block(objs,"landing-deck",(masonry_x,0.,turn_y,masonry_end,floor_z-.043,floor_z),CONCRETE)
    _block(objs,"portal-side-return",(masonry_x,masonry_x+.023,turn_y,masonry_end,-.041,floor_z+.086),CONCRETE)
    _block(objs,"portal-wall-jamb",(-.037,.0,masonry_end-.034,masonry_end,-.041,floor_z),CONCRETE)
    # Both traces are plausible rail/flight readings of the same P3/P5 overlap:
    # diagonal traverse vs orthogonal first run with a return to the landing.
    start_y=depth+(.145 if grown else .18)
    start=((-.56 if grown else -.53), start_y, garden_ground(start_y))
    turn=(-.252,depth+.155,floor_z*.47) if not grown else (-.235,depth+.145,floor_z*.48)
    end=(-.158,masonry_end,floor_z)
    lintel_left, lintel_right = masonry_x+.023, -.037
    lintel_span=(masonry_end-.034,masonry_end)
    terminal=(1,masonry_x,0.) if miter_landing else None
    if open_landing_access:
        _,edge=_stair_edges(np.asarray(end)-turn,end,.097,terminal)
        left,right=end[0]-abs(edge[0]),end[0]+abs(edge[0])
        if not lintel_left<left<right<lintel_right:
            raise ValueError("Access aperture does not fit between modeled jambs")
        # A lintel below walking level and two remaining side upstands.
        # This hypothesizes an entry, not removal of the load-bearing lintel.
        _block(objs,"portal-lintel",(lintel_left,lintel_right,*lintel_span,floor_z-.066,floor_z),CONCRETE)
        for tag,lx,rx in (("left",lintel_left,left),("right",right,lintel_right)):
            _block(objs,f"portal-upstand-{tag}",(lx,rx,*lintel_span,floor_z,floor_z+.086),CONCRETE)
    else:
        _block(objs,"portal-lintel",(lintel_left,lintel_right,*lintel_span,floor_z-.066,floor_z+.086),CONCRETE)
    _flight(objs,"stair-lower",start,turn,.103,6 if grown else 5)
    _flight(objs,"stair-upper",turn,end,.097,6 if grown else 5,
            terminal_face=terminal)
    _block(objs,"stair-turn-landing",(turn[0]-.054,turn[0]+.054,turn[1]-.051,
            turn[1]+.051,turn[2]-.016,turn[2]),CONCRETE)
    # One obscured return is represented as a landing strip, with a precise
    # claim limited to contact with the nominal floor in this hypothesis.
    _block(objs,"terrace-to-landing-threshold",(-.128,0.,turn_y-.018,turn_y+.018,
              min(deck,floor_z)-.021,max(deck,floor_z)),CONCRETE)
    if grown:
        _block(objs,"stair-turn-support",(-.282,-.189,depth+.10,depth+.18,-.047,
                   floor_z*.48-.016),CONCRETE)

    # The apparent street incline can arise from perspective; include a flat
    # comparison and a local uphill hypothesis, never an elevation claim.
    bottom_front=-.027
    # The low recess is visible above the street in P2. A terrain guess that
    # covers it is not coherent, even if its image line looks more steeply
    # sloped. Bound only this proxy slope; never infer an actual gradient.
    _, far_opening_edge, low_opening_sill, _ = right_regions[1]
    terrain_rise_limit=(low_opening_sill-.011-bottom_front)*depth/far_opening_edge
    z1=bottom_front+(min(.132,terrain_rise_limit) if grown else 0.)
    grade_at_farthest=bottom_front+(z1-bottom_front)*(far_opening_edge/depth)
    for name,q in (
        ("terrain-street",((1.,0.,-.027),(1.22,0.,-.029),(1.22,depth,z1-.002),(1.,depth,z1))),
        ("terrain-front",((-.07,-.19,-.029),(1.22,-.19,-.029),(1.22,0.,-.027),(-.07,0.,-.027))),
        ("terrain-garden",((-.64,front_y-.074,-.039),(0.,front_y-.074,-.039),
                             (0.,depth+.24,-.048),(-.64,depth+.24,-.048))),
    ):
        objs.append(MeshObject(name,_quad(*q),GRADE))
    # Uncertainty retained: the first stack is a compelling visual feature
    # (antenna in P1 and P4/P5), but triangulation/ownership is not resolved.
    cx=.099
    roofz=eaves+(peak-eaves)*cx/ridge
    _block(objs,"candidate-stack-front-left",(cx-.029,cx+.029,.076,.143,roofz-.019,
                                              roofz+.091),(175,165,146))
    if grown:
        # A distinct alternate rear outline (P5) rather than asserting two
        # house chimneys. Rendered only as an unassigned contact mass.
        cx=.12; roofz=eaves+(peak-eaves)*cx/ridge
        _block(objs,"candidate-stack-rear-unassigned",(cx-.041,cx+.041,depth-.078,depth+.024,
                   roofz-.16,roofz+.153),(183,169,146))
    report={"style":style,"scale":"unitless_front_width_1", "metric_validated":False,
            "owner_measurements_used":0,"previous_scene_used":False,"photo_sources":photos,
            "observations":OBSERVATIONS,
            "geometry":{
                "main":{"width_units":1.,"depth_units":depth,"eaves_units":eaves,
                        "ridge_x_units":ridge,"roof_peak_units":peak,"foundation_skirt_is_provisional":True},
                "garden_openings":{"observed_contours":3,"occluded_lower_sills":2},
                "deck":{"span_y_units":turn_y-front_y,"projection_x_units":by,
                        "level_units":deck,"post":"one visible, other supports unknown"},
                "portal":{"depth_y_units":masonry_end-turn_y,"clear_mouth_units":-masonry_x-.060,
                          "local_level_units":floor_z,
                          **({"entry_above_lintel":"provisional opening"} if open_landing_access else {})},
                "stair":{"hypothesis":"return with supported turn" if grown else "diagonal route",
                         "flight_points":(start,turn,end),"treads_are_symbolic":True,
                         **({"landing_seam":"mitered provisional hypothesis"} if miter_landing else {})},
                "terrain":{"street_back_relative_z":z1,"flat_test":not grown,"validated":False,
                           "upper_bound_from_clear_opening":bool(grown),
                           "modeled_clearance_below_low_recess_units":low_opening_sill-grade_at_farthest},
                "chimney":{"front_left_candidate":True,"rear_unassigned_candidate":grown,"confirmed_ownership":False}},
            "provenance":{
                "main":"P1 gable and facade aspect, P3 side aspect; top/foot corners weak",
                "right":"P2 street apertures; near eave clipped",
                "terrace":"P3 fascia, short return, railing and post, P4 occludes hidden joint",
                "portal":"P4/P5 side return, lintel and visible negative space",
                "stairs":"P3/P5 ordered parapet traces; plan-style alternatives, unknown treads",
                "terrain":"P2 apparent sidewalk slope only; flat and local uphill hypotheses",
                "chimney":"P1, P4/P5 silhouettes; host and cross-view identity not resolved"},
            "projected_diagnostics":{"front_span_to_height":fp,"garden_span_to_height":gp,
                                     "rear_trace_p5_deg":_axis(rear["parapet"][:2])},
            "hard_unknowns":["common vertical datum between street and garden","proven depth of timber platform",
                             "roof configuration on unobserved slope","occluded garden thresholds and neighbor party wall",
                             "chimney ownership and matching between views","stair count and orientation"]}
    return tuple(objs),report
