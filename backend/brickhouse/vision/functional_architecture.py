"""Small parametric rules for architectural relationships, not structural design."""
from math import isfinite


def opening_base(role, observed_sill, walk_level, clearance=.11):
    """Access elements meet the adjoining walk surface; windows may have a sill."""
    if role in {"door", "french_door"}:
        return walk_level
    if role in {"window", "unresolved_aperture"}:
        return max(observed_sill, walk_level + clearance)
    raise ValueError(f"unrecognized aperture: {role}")


def deck_footprint(start, end_wall, depth, edge, offset, chamfer_run=.54):
    """Closed simple outline, ordered wall-left, yard-left, ..., wall-right.

    A slanted single side is not the same topology as a chamfer of a corner.
    Preserve the wall attachment; return plan and the outer right corner.
    """
    if not all(map(isfinite,(start,end_wall,depth,offset,chamfer_run))) or depth <= 0 or end_wall <= start:
        raise ValueError("invalid deck dimensions")
    if not 0 <= offset < min(depth,end_wall-start) or chamfer_run <= 0:
        raise ValueError("invalid deck cut")
    a,b,c=(start,0),(start,-depth),(end_wall,0)
    if edge=="oblique":
        corner=(end_wall-offset,-depth)
        return [a,b,corner,c],corner
    if edge=="square":
        corner=(end_wall,-depth)
        return [a,b,corner,c],corner
    if edge=="chamfer":
        if offset==0 or end_wall-start<=chamfer_run:
            raise ValueError("invalid chamfer")
        corner=(end_wall-chamfer_run,-depth)
        return [a,b,corner,(end_wall,-depth+offset),c],corner
    raise ValueError(f"unrecognized deck edge: {edge}")


def beam_and_post(span, corner, mode, old_fraction=.78, inset=.32):
    """Locate a post along a known outer beam, never beyond its ends.

    A near-corner placement references the outer point, not the midpoint or
    the wall attachment. Actual loads and setbacks remain unknown.
    """
    left,right=span
    if not 0 <= old_fraction <= 1 or not 0 < inset < right-left or abs(right-corner[0])>1e-8:
        raise ValueError("beam must terminate at its reference")
    y=corner[1]+.12
    if mode=="near_corner":
        x=right-inset
    elif mode=="estimated":
        x=left+(right-left)*old_fraction
    else:
        raise ValueError("unrecognized support assumption")
    legs=(max(left+.035,x-.52),min(right-.035,x+.52))
    if not legs[0]<x<legs[1]:
        raise ValueError("post has no space for two ties")
    return (x,y),legs


def rake_profile(start, finish, z0, z1, rail, ground, reaches_ground):
    """Cross-section in a flight axis, with distinct lower and upper edges."""
    if not all(map(isfinite,(start,finish,z0,z1,rail,ground))) or start>=finish or ground>z0 or rail<=0 or z0>=z1:
        raise ValueError("invalid stair profile")
    return [(start,ground if reaches_ground else z0),(finish,ground if reaches_ground else z1),
            (finish,z1+rail),(start,z0+rail)]


def developable_mass(state, *, confirmed=False):
    """Only positive evidence builds a closure, except an explicit scoped answer."""
    if state not in {"solid","void","occluded","unknown"}:
        raise ValueError("unrecognized evidence")
    if state=="void" and confirmed:
        raise ValueError("owner observation conflicts with known void; ask before building")
    return state=="solid" or confirmed


def exposed_edge_return(shared_guard_end, deck_guard_start, *, tolerance=.015):
    """The exposed edge interval between two adjacent guards in plan.

    The caller must establish that both guards meet the same edge and that it
    is not an access path. Never extrapolate this interval across a doorway.
    """
    if not all(map(isfinite, (shared_guard_end, deck_guard_start, tolerance))) or tolerance < 0:
        raise ValueError("invalid edge or tolerance")
    gap = shared_guard_end - deck_guard_start
    return (deck_guard_start, shared_guard_end) if gap > tolerance else None
