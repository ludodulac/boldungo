"""Reproduce the geometry, validate transitions and compare level orders."""
from __future__ import annotations
import json
from pathlib import Path
import sys
from assisted import make_assisted, make, X, Y, LOW, UP
from control import control
from brickhouse.vision.section_witness import LevelWitness,top_at
from brickhouse.spatial_routes import SurfacePatch, RouteLeg, inspect_route

def patches(meshes,names):
    for o in meshes:
        if not o['id'].startswith(names):
            continue
        i=1 if len(o['faces'])==6 else 0
        face=o['faces'][i]
        yield SurfacePatch(o['id'],o['role'],tuple(tuple(o['vertices'][j]) for j in face),
           'solid','deduced','manually identified model witness')

def walk(meshes, start,end,y,level_before,level_after,stair,ends,inject=None):
    supported=list(patches(meshes,(stair,*ends)))
    treads=[m for m in meshes if m['id'].startswith(stair+'-')]
    legs=[]; prev=(start,y,level_before)
    for m in treads:
        top=m['vertices'][4:8]
        x0=min(v[0] for v in top);x1=max(v[0] for v in top);z=top[0][2]
        stop=(x0,y,prev[2]);step=(x0,y,z);leave=(x1,y,z)
        if prev!=stop: legs.append(RouteLeg('floor',prev,stop))
        if stop!=step: legs.append(RouteLeg('riser',stop,step))
        legs.append(RouteLeg('floor',step,leave));prev=leave
    if prev[2]!=level_after:
        level=(prev[0],y,level_after)
        legs.append(RouteLeg('riser',prev,level));prev=level
    legs.append(RouteLeg('floor',prev,(end,y,level_after)))
    if inject:
        p=(start+end)/2
        verts=((p,y-.4,level_after-.12),(p,y+.4,level_after-.12),(p,y+.4,1.3),(p,y-.4,1.3))
        supported.append(SurfacePatch('injected-opening-ambiguity','wall',verts,inject,
                        'unknown' if inject=='unknown' else 'assumed','negative control'))
    return inspect_route(legs,supported,radius=.13,headroom=1.38,max_riser=.27,
                         model_complete=True,start_region_free=True,floor_transition_allowance=.022)

def audit():
    scene=make_assisted(6);m=scene['meshes'];heights={}
    for n,x,y,pre in [
        ('garden-to-terrace-end',X(1120),Y(916),('lower-terrace-inner',)),
        ('gallery-to-terrace-start',X(1249),Y(816),('raised-gallery',)),
        ('gallery-to-terrace-end',X(1350),Y(816),('lower-terrace-return',)),
        ('living-room',X(1510),Y(738),('living-floor',)),
    ]:
        heights[n]=top_at(m,LevelWitness(n,x,y,pre))
    w=dict(meshes=m,start=X(1250),end=X(1360),y=Y(817),level_before=UP,level_after=LOW,
           stair='gallery-cross-stair',ends=('raised-gallery','lower-terrace-return'))
    routes={'gallery-to-low-terrace':walk(**w),'wall-injected':walk(**w,inject='solid'),
            'unknown-injected':walk(**w,inject='unknown')}
    return dict(levels_frozen=control(make(6,2),'frozen'),
                levels_assisted=control(scene,'assisted'),named_surfaces=heights,
                route_scope='local walkable surfaces only; other surroundings not certified',routes=routes,
                stage_meshes=[len(make_assisted(i)['meshes']) for i in range(1,7)])

if __name__=='__main__':Path(sys.argv[1]).write_text(json.dumps(audit(),ensure_ascii=False,indent=2)+'\n')
