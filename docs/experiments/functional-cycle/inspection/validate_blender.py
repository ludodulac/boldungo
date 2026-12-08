"""Actual Blender smoke test: finite rays through real meshes, not mock hits."""
import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0,str(Path(__file__).parent))
from inspect_blender import check_meshes


def cube(name, role, lo, hi):
    center=tuple((a+b)/2 for a,b in zip(lo,hi,strict=True))
    bpy.ops.mesh.primitive_cube_add(size=1,location=center)
    ob=bpy.context.object
    ob.name=name
    ob.scale=tuple(b-a for a,b in zip(lo,hi,strict=True))
    ob["functional_role"]=role
    return ob


def ray(a,b,s="solid"):
    return {"start":a,"end":b,"state":s,"source":"physical-control", "source_kind":"geometry"}


def test():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    wall=cube("filled","wall",(1.,-.3,.5),(1.2,.3,1.8))
    leaf=cube("leaf","window",(1.,1,.3),(1.15,1.6,1.5))
    parapet=cube("parapet","parapet",(1.,2,.7),(1.15,2.4,1.5))
    first=cube("landing","landing",(0.,4,.3),(1.,4.7,1.5))
    last=cube("stair","stair",(1.2,4,.3),(1.8,4.7,1.5))
    archive=cube("archived","unknown",(.1,-.28,.6),(.2,.25,1.7))
    archive.hide_render=True
    spec={"checks":[
        {"id":"blocked","kind":"void","rays":[ray((0,0,1),(2,0,1),"void")]},
        {"id":"invented","kind":"mass","objects":["filled"],"rays":[
            ray((0,0,1),(2,0,1),"void"), ray((0,.1,1),(2,.1,1),"unknown"),
            ray((0,-.1,1),(2,-.1,1),"occluded")]},
        {"id":"door","kind":"opening","roles":["french_door"],"objects":["leaf"],
         "rays":[ray((0,1.3,1),(2,1.3,1))]},
        {"id":"parapet","kind":"parapet","rays":[ray((0,2.2,1),(2,2.2,1)),ray((0,2.75,1),(2,2.75,1))]},
        {"id":"joint","kind":"joint","objects":["landing","stair"],
         "rays":[ray((.8,4.3,1),(1.5,4.3,1))]},
        {"id":"invalid-anchor","kind":"joint","objects":["landing","stair"],
         "rays":[ray((-.2,4.3,1),(1.5,4.3,1))]},
    ]}
    # An additional camera pixel starts before the wall and lands in the
    # same tagged region as the physical void probe.
    spec["cameras"]={"eye":{"image_size":[512,512],"focal_px":512,"principal":[256,256],
                 "rotation_rows":[[0,1,0],[0,0,-1],[1,0,0]],"center":[0,0,1]}}
    spec["checks"][0]["rays"].append({"source":"virtual-cam","source_kind":"geometry","state":"void",
         "camera":"eye","uv":[.5,.5],"range":[.3,2.]})
    old=check_meshes(spec)
    assert old["issue_counts"]=={
        "blocked_void":2, "invented_wall_candidate":1, "joint_anchor_unverified":1,"joint_gap":1,
        "opening_role_mismatch":1, "parapet_gap":1, "parapet_present_at_sample":1,
        "sample_occluded":1, "unsupported_mass":1}
    wall.hide_render=True
    leaf["functional_role"]="french_door"
    parapet.scale.y*=3
    last.location.x-=.2
    new=check_meshes(spec)
    assert new["issue_counts"]=={
        "joint_anchor_unverified":1, "joint_contact_at_sample":1,"opening_role_matches_sample":1,
        "parapet_present_at_sample":2, "sample_occluded":1, "sample_unknown":1,
        "void_clear_at_sample":3}
    return {"baseline":old["issue_counts"],"edited":new["issue_counts"]}


if __name__=="__main__":
    print(json.dumps(test(),ensure_ascii=False))
