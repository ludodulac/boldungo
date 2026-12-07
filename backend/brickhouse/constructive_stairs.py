"""Compete local L-stair repairs without defaulting to a new topology.

This is a nonmetric projective-scene experiment. Opening and terrain are
frozen. A feasible result is not proof of the photographed shape or safety.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite
from typing import Callable, Sequence

from brickhouse.spatial_stairs import Flight, Landing, Obstacle, inspect_stairs


@dataclass(frozen=True)
class LocalRepair:
    lower: Flight
    upper: Flight
    turn: Landing
    profile_collision_free: tuple[bool, ...]
    pad_corners_over_modeled_ground: int
    alteration: float


def local_l_repairs(
    lower: Flight, upper: Flight, *, approach_positions: Sequence[float],
    turning_levels: Sequence[float], tread_counts: Sequence[tuple[int, int]],
    ground_at: Callable[[tuple[float, float]], float | None],
    obstacles: Sequence[Obstacle], body_radii: Sequence[float],
    headroom: float, tread_min: float, riser_max: float, pad_half_size: float,
    tolerance: float,
) -> tuple[LocalRepair, ...]:
    """Challenge position, level and tread allocation for an orthogonal L.

    The first run is X-directed in the input frame, the second is Y-directed.
    The original exit and X of the entrance stay fixed. Only supported ground
    samples can seed an entrance; no surface extension is fabricated. This
    benchmark deliberately does not optimize the photographic score.
    """
    if not body_radii or not all(isfinite(x) and x > 0 for x in
            (*body_radii,headroom,tread_min,riser_max,pad_half_size,tolerance)):
        raise ValueError("Positive finite inspection parameters required")
    if lower.end != upper.start or any(abs(v) > tolerance for v in
            (lower.end[1]-lower.start[1],upper.end[0]-upper.start[0])):
        raise ValueError("Expected two joined runs along orthogonal X/Y axes")
    if any(n <= 0 or m <= 0 or type(n) is not int or type(m) is not int for n,m in tread_counts):
        raise ValueError("Tread counts need positive integers")
    xa=lower.start[0]
    xb,yb,zb=upper.end
    originals=lower.end
    out=[]
    for y in sorted(set(approach_positions)):
        if not isfinite(y) or (y-yb)*(originals[1]-yb)<=0:
            continue
        ground=ground_at((xa,y))
        if ground is None or not isfinite(ground):
            continue
        p=((xb-pad_half_size,y-pad_half_size),(xb+pad_half_size,y-pad_half_size),
           (xb+pad_half_size,y+pad_half_size),(xb-pad_half_size,y+pad_half_size))
        supported=sum(ground_at(q) is not None for q in p)
        for z in sorted(set(turning_levels)):
            if not ground<z<zb:
                continue
            for n,m in sorted(set(tread_counts)):
                if (abs(xb-xa)/n < tread_min or abs(y-yb)/m < tread_min or
                        (z-ground)/n > riser_max or (zb-z)/m > riser_max):
                    continue
                a=Flight((xa,y,ground),(xb,y,z),lower.width,n)
                b=Flight(a.end,upper.end,upper.width,m)
                pad=Landing(p,z,.016)
                good=[]
                for radius in body_radii:
                    rr=inspect_stairs((a,b),(pad,),obstacles,radius=radius,headroom=headroom,
                                      min_tread=tread_min,max_riser=riser_max,tolerance=tolerance,
                                      endpoints_connected=(True,None))
                    failures={"path_intersects_obstacle","flight_too_narrow","unsupported_or_obstructed_connection"}
                    good.append(not any(info["code"] in failures for info in rr["issues"]))
                # Prefer local edits and avoid hiding step-count change in an attractive score.
                delta=hypot(y-originals[1],z-originals[2])+.004*(abs(n-lower.steps)+abs(m-upper.steps))
                out.append(LocalRepair(a,b,pad,tuple(good),supported,delta))
    return tuple(sorted(out,key=lambda a:(-sum(a.profile_collision_free),
                                           -a.pad_corners_over_modeled_ground,a.alteration)))
