"""Non-canonical 3D hypotheses for an existing exterior junction.

Separate host, masonry landing, access, timber deck, braces and clearance.
The existing Survey and scene dictionaries are never written to.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot

import numpy as np

from brickhouse.photo_scene_v2_render import _box, _quad
from brickhouse.render_inspection import MeshObject


@dataclass(frozen=True)
class ExteriorIds:
    masonry: str
    decks: tuple[str, ...]
    flights: tuple[str, ...]
    observed_wall: str


@dataclass(frozen=True)
class ExteriorVariant:
    name: str
    fixed_slab_top: bool
    tread_count: int | None = None
    timber_support_fraction: float | None = None
    seal_passage: bool = False  # deliberate counter-hypothesis
    portal_face: str = "end"  # alternative plane when locating the passage
    landing_extension_outward_m: float = 0.

    def __post_init__(self):
        if self.tread_count is not None and (type(self.tread_count) is not int or not 2<=self.tread_count<=32):
            raise ValueError("Invalid provisional tread count.")
        if self.timber_support_fraction is not None and not .15<=self.timber_support_fraction<=.85:
            raise ValueError("The support must be inside the declared edge.")
        if not np.isfinite(self.landing_extension_outward_m) or not 0<=self.landing_extension_outward_m<=1:
            raise ValueError("Invalid provisional landing extension.")
        if self.portal_face not in ("end","outer"):
            raise ValueError("Unsupported portal plane.")


def coord(position):
    a=tuple(float(position[k]) for k in ("x","y","z"))
    if not np.isfinite(a).all():
        raise ValueError("Finite metric coordinates required.")
    return a


def _beam(a,b,width):
    """Prismatic prototype piece along the 3D direction of a post or brace."""
    a,b=map(lambda p:np.asarray(p,dtype=float),(a,b))
    d=b-a
    if np.linalg.norm(d)<1e-6 or width<=0:
        raise ValueError("Degenerate prototype element.")
    q=d/np.linalg.norm(d)
    guide=min(np.eye(3),key=lambda p:abs(p@q))
    u=np.cross(q,guide);u*=width/(2*np.linalg.norm(u))
    v=np.cross(q,u)
    A=[tuple(a+sx*u+sy*v) for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1))]
    B=[tuple(b+sx*u+sy*v) for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1))]
    return _quad(*A)+_quad(*B)+sum((_quad(A[i],A[(i+1)%4],B[(i+1)%4],B[i])
                                    for i in range(4)),())


def _flight(stair, n):
    ax,ay,az=coord(stair["start"])
    bx,by,bz=coord(stair["end"])
    width=float(stair["width"])
    dx,dy=bx-ax,by-ay
    run=hypot(dx,dy)
    if run<.01 or width<=0 or bz<=az:
        raise ValueError("Expected one ascending flight.")
    ox,oy=-dy/run*width/2,dx/run*width/2
    def p(i,side,z):
        return ax+i*dx+side*ox,ay+i*dy+side*oy,z
    thickness=.14
    if n is None:
        return _quad(p(0,-1,az),p(1,-1,bz),p(1,1,bz),p(0,1,az)), run
    # Treads have visible horizontal goings and vertical risers. They are
    # a sectional envelope only; don't invent a landing at the bend.
    tris=[]
    for i in range(n):
        t0,t1=i/n,(i+1)/n
        bot,top=az+(bz-az)*t0,az+(bz-az)*t1
        tris.extend(_quad(p(t0,-1,top),p(t1,-1,top),p(t1,1,top),p(t0,1,top)))
        tris.extend(_quad(p(t0,-1,bot),p(t0,-1,top),p(t0,1,top),p(t0,1,bot)))
        for side in (-1,1):
            tris.extend(_quad(p(t0,side,bot-thickness),p(t1,side,top-thickness),
                              p(t1,side,top),p(t0,side,top)))
    return tuple(tris),run


def _slab(item, fixed):
    x,y,z=coord(item["position"])
    w,d,t=(float(item[key]) for key in ("width","depth","thickness"))
    if not (np.isfinite((w,d,t)).all() and min(w,d,t)>0):
        raise ValueError("Invalid slab.")
    low,high=(z-t,z) if fixed else (z,z+t)
    return x,x+w,y,y+d,low,high


def _parapets(stair):
    a,b=coord(stair["start"]),coord(stair["end"])
    dx,dy=b[0]-a[0],b[1]-a[1]
    run=hypot(dx,dy)
    for side,sign in (("left",1),("right",-1)):
        if stair.get(side+"_edge")!="solid_parapet":
            continue
        ox=-dy/run*float(stair["width"])/2*sign
        oy= dx/run*float(stair["width"])/2*sign
        a0=(a[0]+ox,a[1]+oy,a[2]);b0=(b[0]+ox,b[1]+oy,b[2])
        yield MeshObject(stair["id"]+":"+side+"-provisional-parapet",
                         _quad(a0,b0,(*b0[:2],b0[2]+.75),(*a0[:2],a0[2]+.75)),(203,191,169))



def _crosses_passage(objects, ends):
    """Short normal rays on a 3×3 grid check aperture, not structural capacity."""
    a,b=map(lambda p:np.asarray(p,dtype=float),ends)
    orientation=b-a
    normal=np.asarray((-orientation[1],orientation[0],0.))
    normal/=np.linalg.norm(normal)
    blocked=0
    triangles=np.asarray([tri for obj in objects for tri in obj.triangles],dtype=float)
    for u in (.2,.5,.8):
        for v in (.25,.5,.75):
            p=a+u*(b-a)
            p[2]*=v
            ray=p-.11*normal
            for tri in triangles:
                # A tiny segment through the opening, solved as actual
                # three-dimensional plane intersection, not a 2D projection.
                u1,u2=tri[1]-tri[0],tri[2]-tri[0]
                mat=np.column_stack([u1,u2,-normal])
                if abs(np.linalg.det(mat))<1e-10:
                    continue
                q,r,t=np.linalg.solve(mat,ray-tri[0])
                if min(q,r)>=-1e-8 and q+r<=1+1e-8 and 0<=t<=.22:
                    blocked+=1
                    break
    return blocked


def _terminal_coverage(flight, slab):
    x0,x1,y0,y1,_,_=slab
    a,b=coord(flight["start"]),coord(flight["end"])
    dx,dy=b[0]-a[0],b[1]-a[1]
    run=hypot(dx,dy)
    width=float(flight["width"])
    lo,hi=-width/2,width/2
    for p,slope,mn,mx in ((b[0],-dy/run,x0,x1),(b[1],dx/run,y0,y1)):
        if abs(slope)<1e-10:
            if not mn-1e-8<=p<=mx+1e-8:
                return 0.
        else:
            c,d=sorted(((mn-p)/slope,(mx-p)/slope))
            lo=max(lo,c)
            hi=min(hi,d)
    return max(0.,hi-lo)/width


def _timber_rail(deck, bounds):
    x0,x1,y0,y1,_,top=bounds
    named={"x_min":((x0,y0),(x0,y1)),"x_max":((x1,y0),(x1,y1)),
           "y_min":((x0,y0),(x1,y0)),"y_max":((x0,y1),(x1,y1))}
    for key,edge in (deck.get("edges") or {}).items():
        if key not in named or edge["treatment"]!="open_railing":
            continue
        a,b=map(np.asarray,named[key])
        length=np.linalg.norm(b-a)
        hole=sorted((max(0.,s["from_offset"]),min(length,s["to_offset"]))
                    for s in edge.get("access_spans",[]))
        starts=0.
        segments=[]
        for start,end in hole:
            if start>starts+.12:
                segments.append((starts,start))
            starts=max(starts,end)
        if length>starts+.12:
            segments.append((starts,length))
        for idx,(left,right) in enumerate(segments):
            part=[]
            def p(u,v):
                return (*tuple(a+(b-a)*u/length),top+v)
            part.extend(_beam(p(left,.78),p(right,.78),.065))
            for u in np.linspace(left,right,max(2,int((right-left)/.34)+1)):
                part.extend(_beam(p(u,0),p(u,.78),.04))
            yield MeshObject(f"{deck['id']}:{key}:symbolic-rail:{idx}",tuple(part),(159,111,68))


def build_exterior(scene, ids:ExteriorIds, variant:ExteriorVariant):
    """Build shell-linked parts and inspect their topology, not their strength."""
    slabs={o["id"]:o for o in scene["platforms"]}
    flights_by_id={o["id"]:o for o in scene["stairs"]}
    masonry=slabs[ids.masonry]
    flights=[flights_by_id[id_] for id_ in ids.flights]
    if not flights:
        raise ValueError("No flight to inspect.")
    platforms=[masonry,*[slabs[id_] for id_ in ids.decks]]
    objects=[]
    planes={}
    for i,o in enumerate(platforms):
        boundaries=_slab(o,variant.fixed_slab_top)
        if i==0 and variant.landing_extension_outward_m:
            boundaries=(boundaries[0]-variant.landing_extension_outward_m,*boundaries[1:])
        planes[o["id"]]=boundaries
        objects.append(MeshObject(o["id"],_box(*boundaries),(194,191,176) if i==0 else (157,106,65)))
        if i and variant.timber_support_fraction is not None:
            objects.extend(_timber_rail(o,boundaries))
    for f in flights:
        triangles,_=_flight(f,variant.tread_count)
        objects.append(MeshObject(f["id"]+":route",triangles,(161,158,142)))
        if variant.tread_count:
            objects.extend(_parapets(f))
    x0,x1,y0,y1,bottom,top=planes[masonry["id"]]
    wall=next(o for o in scene["partial_wall_segments"] if o["id"]==ids.observed_wall)
    a,b=coord(wall["start"]),coord(wall["end"])
    h=float(wall["height"]["value"])
    objects.append(MeshObject(wall["id"],_quad(a,b,(*b[:2],b[2]+h),(*a[:2],a[2]+h)),(225,219,207)))
    # Orthogonal portal hypotheses. These points are never camera-fit landmarks.
    if variant.portal_face=="end":
        ends=((x0,y1,bottom),(x1,y1,bottom))
        if variant.seal_passage:
            objects.append(MeshObject("blocked-passage",_box(x0,x1,y1-.055,y1+.055,0,bottom),(210,206,191)))
    else:
        ends=((x0,y0,bottom),(x0,y1,bottom))
        if variant.seal_passage:
            objects.append(MeshObject("blocked-passage",_box(x0-.055,x0+.055,y0,y1,0,bottom),(210,206,191)))

    supported=None
    if variant.timber_support_fraction is not None:
        # Attach to the outermost retained timber fragment, not the concrete.
        # Its link to the building and physical capacity remain unresolved.
        deck=min(ids.decks,key=lambda id_:planes[id_][0])
        a0,a1,u0,u1,base,_=planes[deck]
        x=a0+.13
        y=u0+(u1-u0)*variant.timber_support_fraction
        if not (a0<x<a1 and u0+.15<y<u1-.15 and base>.5):
            raise ValueError("Invalid prototype support location.")
        foot=(x,y,0.)
        cap=(x,y,base)
        objects.append(MeshObject("provisional-timber-post",_beam(foot,cap,.16),(122,76,45)))
        for idx,u in enumerate((max(u0+.1,y-.45),min(u1-.1,y+.45))):
            joint=(x,y,max(0.,base-.60))
            beam_end=(x,u,base)
            objects.append(MeshObject(f"provisional-timber-brace-{idx}",_beam(joint,beam_end,.10),(145,92,55)))
        supported={"platform":deck,"top_contact_delta_m":cap[2]-base,"foot":"display grade only"}
    blocked=_crosses_passage(objects,ends)
    rules={"landing_stair_step_m":top-coord(flights[-1]["end"])[2],
           "terminal_width_coverage_fraction":round(_terminal_coverage(flights[-1],planes[masonry["id"]]),6),
           "passage_probe_blocked":blocked,"passage_probe_total":9,
           "covered_passage_clearance": "blocked_by_hypothesis" if blocked==9 else "opening_not_filled",
           "stairs_turn_landing":"unresolved",
           "tread_count":"not_inferred" if variant.tread_count is None else "provisional_not_measured",
           "timber_support":supported,"timber_fragment_bearing":"unresolved",
           "structural_certification":False}
    return tuple(objects),ends,rules
