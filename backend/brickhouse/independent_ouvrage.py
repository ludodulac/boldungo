"""Generate stand-alone stair/landing/covered passage hypotheses.

Local coordinates, a free mouth centred on x=0 at y=0, passage toward +y.
No existing building geometry, photographs, or survey are read here.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite, dist as distance3

from .constructive_assembly import Member, ReservedVoid, inspect_assembly
from .render_inspection import MeshObject
from .spatial_stairs import Boundary, Flight, Landing, Obstacle, inspect_stairs

MASONRY = (205, 196, 176)
CHEEK = (181, 178, 162)
GROUND = (173, 165, 146)


@dataclass(frozen=True)
class OuvrageSpec:
    configuration: str = "left"  # left: lower from y<, right: lower from y>
    opening_width: float = 1.
    opening_height: float = 1.5
    cover_depth: float = .9
    cover_thickness: float = .16
    stair_width: float = .72
    lower_run: float = 1.3
    upper_run: float = .84
    lower_steps: int = 7
    upper_steps: int = 5
    lower_rise_fraction: float = .57
    turn_depth: float = .8
    cheek: str = "solid"  # ground-reaching side walls; open reserves underside
    guard_profile: str = "stepped"  # or "raked", a continuous inclined crown
    wall_thickness: float = .12
    parapet_height: float = .52
    top_parapet_height: float | None = None  # optional independent raised deck parapet
    parapet_thickness: float = .075
    mouth_approach: float = .30
    mount_side: int = -1  # +/- world X
    show_ground: bool = True
    return_setback: float = 0.  # extra apron separation; only U-shaped trials


@dataclass(frozen=True)
class Ouvrage:
    mesh: tuple[MeshObject, ...]
    flights: tuple[Flight, ...]
    landings: tuple[Landing, ...]
    reserved_void: ReservedVoid
    report: dict


def _quad(a,b,c,d):
    return ((a,b,c),(a,c,d))


def _box(x0,x1,y0,y1,z0,z1):
    a,b,c,d,e,f,g,h=((x,y,z) for x in (x0,x1) for y in (y0,y1) for z in (z0,z1))
    return sum((_quad(*face) for face in ((a,c,g,e),(b,f,h,d),(a,e,f,b),
                            (c,d,h,g),(a,b,d,c),(e,g,h,f))), ())


def _poly(x0,x1,y0,y1):
    return ((x0,y0),(x1,y0),(x1,y1),(x0,y1))


def _intervals(a,b,exclude):
    start=a
    for p,q in sorted(exclude):
        p,q=max(a,p),min(b,q)
        if q<=p:
            continue
        if p>start+1e-8:
            yield start,p
        start=max(q,start)
    if start<b-1e-8:
        yield start,b


def _check(s):
    if s.configuration not in {"left","right","straight","return"}:
        raise ValueError("Unknown stair configuration")
    if s.cheek not in {"open","solid"} or s.mount_side not in (-1,1):
        raise ValueError("Unknown stair side or cheek hypothesis")
    if s.guard_profile not in {"stepped","raked"}:
        raise ValueError("Unknown parapet crown profile")
    lengths=(s.opening_width,s.opening_height,s.cover_depth,s.cover_thickness,
             s.stair_width,s.lower_run,s.upper_run,s.turn_depth,s.wall_thickness,
             s.parapet_height,s.parapet_thickness,s.mouth_approach)
    if not all(isfinite(x) and x>1e-5 for x in lengths):
        raise ValueError("Lengths must be positive finite")
    if s.top_parapet_height is not None and not (isfinite(s.top_parapet_height) and s.top_parapet_height>1e-5):
        raise ValueError("Top parapet height must be positive finite")
    if not 0<s.lower_rise_fraction<1:
        raise ValueError("Turn level must lie strictly between endpoint levels")
    if any(type(n) is not int or not 1<=n<=40 for n in (s.lower_steps,s.upper_steps)):
        raise ValueError("Use an integer count from 1 through 40")
    if s.cover_depth<=s.stair_width+2*s.parapet_thickness:
        raise ValueError("Stair exit and guards must fit along the cover flank")
    if not isfinite(s.return_setback) or s.return_setback<0:
        raise ValueError("Invalid return setback")
    if s.turn_depth<s.stair_width and s.configuration!="straight":
        raise ValueError("Insufficient turn landing depth for the stair width")


def build_ouvrage(spec: OuvrageSpec) -> Ouvrage:
    """Return one normalized model, explicit free volume, and geometric checks.

    A straight hypothesis uses one flight with combined runs/counts and no
    middle landing. All other hypotheses have two flights and a paved turn.
    'Solid' instantiates masonry cheeks reaching grade; it never replaces
    the clear tunnel with a filled stair block. 'Open' leaves the space
    under flights open and does not infer a concealed structural system.
    """
    s=spec
    _check(s)
    r=s.opening_width/2
    exterior=r+s.wall_thickness
    dock=-exterior
    ctr=s.cover_depth/2
    level=s.opening_height+s.cover_thickness
    k=s.stair_width/2
    h=s.parapet_height
    top_h=h if s.top_parapet_height is None else s.top_parapet_height
    t=s.parapet_thickness
    objects=[]
    members=[]
    parapet_ids=[]

    def block(name,x0,x1,y0,y1,z0,z1,*,role="masonry",tone=MASONRY):
        if not (x1>x0 and y1>y0 and z1>z0):
            raise ValueError(f"Collapsed block: {name}")
        objects.append(MeshObject(name,_box(x0,x1,y0,y1,z0,z1),tone))
        members.append(Member(name,role,(x0,y0,z0),(x1,y1,z1),"masonry" if tone in (MASONRY,CHEEK) else None))
        if role=="parapet":
            parapet_ids.append(name)

    block("portal-left-wall",dock,-r,0,s.cover_depth,0,s.opening_height,role="wall")
    block("portal-right-wall",r,exterior,0,s.cover_depth,0,s.opening_height,role="wall")
    block("portal-cover",dock,exterior,0,s.cover_depth,s.opening_height,level,role="landing")
    # Top landing has three bounded outside edges and two short flanking
    # returns on the stair side. The actual stair opening is not filled.
    block("top-parapet-mouth",dock,exterior,0,t,level,level+top_h,role="parapet")
    block("top-parapet-back",dock,exterior,s.cover_depth-t,s.cover_depth,level,level+top_h,role="parapet")
    block("top-parapet-opposite",exterior-t,exterior,t,s.cover_depth-t,level,level+top_h,role="parapet")
    for j,(a,b) in enumerate(_intervals(t,s.cover_depth-t,[(ctr-k,ctr+k)])):
        block(f"top-parapet-return-{j}",dock,dock+t,a,b,level,level+top_h,role="parapet")

    junction=dock-s.upper_run
    lowlevel=level*s.lower_rise_fraction
    turn_ports={}
    if s.configuration=="straight":
        flights=(Flight((dock-s.upper_run-s.lower_run,ctr,0.),(dock,ctr,level),
                       s.stair_width,s.lower_steps+s.upper_steps),)
        landings=()
    elif s.configuration=="return":
        # The lower return is deliberately outside the mouth apron. A longer
        # lower run cannot cross the tunnel simply because the flights overlap X.
        y_low=min(ctr-s.stair_width-2*t,-s.mouth_approach-k-t)-s.return_setback
        flights=(Flight((junction+s.lower_run,y_low,0.),(junction,y_low,lowlevel),s.stair_width,s.lower_steps),
                 Flight((junction,ctr,lowlevel),(dock,ctr,level),s.stair_width,s.upper_steps))
        pad=(junction-s.turn_depth,junction,y_low-k,ctr+k)
        turn_ports={"east":((y_low-k,y_low+k),(ctr-k,ctr+k))}
        landings=(Landing(_poly(*pad),lowlevel,s.cover_thickness),)
    else:
        half=max(s.turn_depth/2,k)
        lo=ctr-max(half,k)
        hi=ctr+max(half,k)
        # Put the upper flight along the middle of the pad's east edge.
        # The whole west-facing width of the lower flight meets its pad edge.
        x_start=junction-half
        if s.configuration=="left":
            start,end=lo-s.lower_run,lo
            lower_edge="south"
        else:
            start,end=hi+s.lower_run,hi
            lower_edge="north"
        flights=(Flight((x_start,start,0.),(x_start,end,lowlevel),s.stair_width,s.lower_steps),
                 Flight((junction,ctr,lowlevel),(dock,ctr,level),s.stair_width,s.upper_steps))
        pad=(junction-2*half,junction,lo,hi)
        turn_ports={lower_edge:((x_start-k,x_start+k),),"east":((ctr-k,ctr+k),)}
        landings=(Landing(_poly(*pad),lowlevel,s.cover_thickness),)

    turns=[]
    if landings:
        x0,x1,y0,y1=pad
        slab_low=max(0.,lowlevel-s.cover_thickness)
        block("turn-slab",x0,x1,y0,y1,slab_low,lowlevel,role="landing")
        if s.cheek=="solid" and slab_low>1e-8:
            # Edge walls leave the interior open. Ground-bearing cheeks do
            # not imply a verified footer or a load path of the real building.
            block("turn-bearing-west",x0,x0+t,y0,y1,0.,slab_low,role="masonry_web",tone=CHEEK)
        for edge in ("west","east","south","north"):
            is_x=edge in ("south","north")
            lo,hi=(x0,x1) if is_x else (y0,y1)
            for j,(a,b) in enumerate(_intervals(lo,hi,turn_ports.get(edge,()))):
                if is_x:
                    q=y0-t if edge=="south" else y1
                    bounds=(a,b,q,q+t)
                else:
                    q=x0-t if edge=="west" else x1
                    bounds=(q,q+t,a,b)
                block(f"turn-parapet-{edge}-{j}",*bounds,lowlevel,lowlevel+h,role="parapet")
                turns.append(edge)

        # Connect corners in the finite-thickness parapet footprint, while
        # leaving all intentional stair entries clear. Port intervals are
        # interior for these layouts; a corner remains protected unless a
        # flight consumes its full side.
        for xedge,x,xe in (("west",x0,x0-t),("east",x1,x1+t)):
            for yedge,y,ye in (("south",y0,y0-t),("north",y1,y1+t)):
                at_x_gap=any(a-1e-8<=y<=b+1e-8 for a,b in turn_ports.get(xedge,()))
                at_y_gap=any(a-1e-8<=x<=b+1e-8 for a,b in turn_ports.get(yedge,()))
                if not (at_x_gap or at_y_gap):
                    block(f"turn-parapet-corner-{xedge}-{yedge}",min(x,xe),max(x,xe),
                          min(y,ye),max(y,ye),lowlevel,lowlevel+h,role="parapet")

    notes=[]
    boundaries=[]
    for i,f in enumerate(flights):
        ax,ay,az=f.start
        bx,by,bz=f.end
        dx,dy=bx-ax,by-ay
        dist=hypot(dx,dy)
        along=(dx/dist,dy/dist)
        normal=(-along[1],along[0])
        rise=(bz-az)/f.steps
        going=dist/f.steps
        notes.append({"steps":f.steps,"rise":rise,"going":going,"run":dist,
                      "height":bz-az,"going_over_rise":going/rise,
                      "start_zone":("modeled_grade" if i==0 else "turn_landing"),
                      "end_zone":("top_deck" if i==len(flights)-1 else "turn_landing")})
        def rect(p,q,l,m):
            xs=[];ys=[]
            for a in (p,q):
                for b in (l,m):
                    xs.append(ax+a*along[0]+b*normal[0])
                    ys.append(ay+a*along[1]+b*normal[1])
            return min(xs),max(xs),min(ys),max(ys)
        sides=((-k-t,-k),(k,k+t))

        def raked_piece(name,p,q,l,m,low0,high0,low1,high1,role,tone):
            def point(a,b,z):
                return ax+a*along[0]+b*normal[0],ay+a*along[1]+b*normal[1],z
            a,b,c,d,e,g,i,j=(point(a,b,z) for a,low,high in ((p,low0,high0),(q,low1,high1))
                              for b in (l,m) for z in (low,high))
            faces=((a,c,i,e),(b,g,j,d),(a,e,g,b),(c,d,j,i),(a,b,d,c),(e,i,j,g))
            triangles=tuple(tri for face in faces for tri in _quad(*face)
                            if min(distance3(tri[0],tri[1]),distance3(tri[1],tri[2]),distance3(tri[0],tri[2]))>1e-8)
            objects.append(MeshObject(name,triangles,tone))
            # Pass a conservative inscribed box (not the whole inclined
            # part's AABB) to the occupied-geometry inspection.
            floor,ceiling=max(low0,low1),min(high0,high1)
            if ceiling>floor+1e-8:
                x0,x1,y0,y1=rect(p,q,l,m)
                members.append(Member(name,role,(x0,y0,floor),(x1,y1,ceiling),"masonry"))
            if role=="parapet":
                parapet_ids.append(name)

        for j in range(f.steps):
            p,q=going*j,going*(j+1)
            high=az+rise*(j+1)
            soffit=max(0.,high-min(s.cover_thickness,rise))
            block(f"flight-{i}-tread-{j}",*rect(p,q,-k,k),soffit,high,role="stair_flight")
            for side,(l,m) in enumerate(sides):
                if s.guard_profile=="raked":
                    datum=az+rise*j
                    if s.cheek=="solid":
                        raked_piece(f"flight-{i}-cheek-raked-{side}-{j}",p,q,l,m,0.,datum,0.,high,
                                    "masonry_web",CHEEK)
                    raked_piece(f"flight-{i}-parapet-raked-{side}-{j}",p,q,l,m,
                                datum,datum+h,high,high+h,"parapet",MASONRY)
                    continue
                web=(s.cheek=="solid" and soffit>1e-8)
                if web:
                    block(f"flight-{i}-cheek-{side}-{j}",*rect(p,q,l,m),0.,soffit,
                          role="masonry_web",tone=CHEEK)
                block(f"flight-{i}-parapet-{side}-{j}",*rect(p,q,l,m),soffit,high+h,role="parapet")
        for side in ("left","right"):
            boundaries.append(Boundary(i,side,0.,dist,0.,"parapet"))

    void=ReservedVoid("covered-passage-and-apron",(-r,-s.mouth_approach,0.),
                      (r,s.cover_depth,s.opening_height))
    if s.show_ground:
        margin=.35*s.opening_width
        xmin=min(m.lo[0] for m in members)-margin
        xmax=max(m.hi[0] for m in members)+margin
        ymin=min(-s.mouth_approach,*(m.lo[1] for m in members))-margin
        ymax=max(m.hi[1] for m in members)+margin
        block("local-grade",xmin,xmax,ymin,ymax,-.055*s.opening_width,0.,role="ground",tone=GROUND)

    if s.mount_side==1:
        reflect=lambda p: (-p[0],p[1],p[2])
        objects=[MeshObject(o.object_id,tuple(tuple(reflect(p) for p in tri[::-1])
                                            for tri in o.triangles),o.rgb) for o in objects]
        members=[Member(m.id,m.role,(-m.hi[0],m.lo[1],m.lo[2]),
                        (-m.lo[0],m.hi[1],m.hi[2]),m.material) for m in members]
        flights=tuple(Flight(reflect(f.start),reflect(f.end),f.width,f.steps) for f in flights)
        landings=tuple(Landing(tuple((-x,y) for x,y in l.polygon[::-1]),l.z,l.thickness)
                       for l in landings)

    free=inspect_assembly(members,voids=(void,),tolerance=s.opening_width*.002)["voids"][0]
    obstacles=tuple(Obstacle(m.id,m.lo,m.hi) for m in members
                    if m.role in {"parapet","wall","landing"})
    route=inspect_stairs(flights,landings,obstacles,boundaries,
                        radius=s.stair_width*.18,headroom=s.opening_height*.9,
                        tolerance=s.opening_width*.005,min_tread=s.opening_width*.08,
                        max_riser=s.opening_width*.26,
                        endpoints_connected=(True,True),obstacles_complete=False)
    return Ouvrage(tuple(objects),flights,landings,void,
        {"configuration":s.configuration,"flight_proportions":notes,
         "passage":free,"stair_inspection":route,"turn_guarded_edges":sorted(set(turns)),
         "parapet_piece_count":len(parapet_ids),
         "parapet_crown":s.guard_profile,
         "building_interface":{"state":"unplaced_relative_to_host",
             "nominal_top_edge": ((-exterior,s.cover_depth,level),(exterior,s.cover_depth,level))},
         "scope":"normalized geometry and local collision checks, not photographic identity, support or code compliance"})
