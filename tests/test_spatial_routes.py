from math import sqrt

import pytest

from brickhouse.spatial_routes import (
    RouteLeg, SurfacePatch, inspect_route, route_legs_from_stairs, surface_relation,
)
from brickhouse.spatial_stairs import Flight, inspect_stairs


def patch(id_, vertices, role="wall", occupancy="solid", evidence="observed"):
    return SurfacePatch(id_,role,tuple(vertices),occupancy,evidence,"test-witness")


def slab(id_, x0,x1,y0,y1,z,role="floor",**kwargs):
    return patch(id_,[(x0,y0,z),(x1,y0,z),(x1,y1,z),(x0,y1,z)],role,**kwargs)


def run(legs,patches,**kwargs):
    return inspect_route(legs,patches,radius=.18,headroom=1.85,max_riser=.25,
                         **({"model_complete":True,"start_region_free":True}|kwargs))


def test_intersect_plane_relations_use_finite_boundaries_not_infinite_planes():
    base=slab("floor",0,3,-2,2,0)
    wall=patch("wall",[(1,-1,0),(1,1,0),(1,1,2),(1,-1,2)])
    assert surface_relation(base,wall)["kind"]=="tee_contact"
    assert surface_relation(wall,base)["kind"]=="tee_contact"
    suspended=patch("cross",[(1,-1,-1),(1,1,-1),(1,1,2),(1,-1,2)])
    assert surface_relation(base,suspended)["kind"]=="crossing"
    distant=patch("distant",[(1,4,0),(1,9,0),(1,9,2),(1,4,2)])
    assert surface_relation(base,distant)["kind"]=="finite_separate"
    at_end=patch("vertical-at-end",[(3,-2,0),(3,2,0),(3,2,2),(3,-2,2)])
    assert surface_relation(base,at_end)["kind"]=="shared_edge"


def test_coplanar_outline_contacts_and_obscured_information():
    a=slab("A",0,1,0,1,0)
    assert surface_relation(a,slab("B",1,2,0,1,0))["kind"]=="shared_edge"
    assert surface_relation(a,slab("B",1,2,1,2,0))["kind"]=="point_contact"
    assert surface_relation(a,slab("B",2,3,2,3,0))["kind"]=="coplanar_separate"
    assert surface_relation(a,slab("B",0,1,0,1,.1))["kind"]=="parallel_separate"
    r=surface_relation(a,slab("B",.5,1.5,.5,1.5,0))
    assert r["kind"]=="coplanar_overlap" and r["area"]==pytest.approx(.25)
    assert surface_relation(a,slab("B",.2,.3,.2,.3,0,occupancy="occluded"))["kind"]=="unknown"
    assert surface_relation(a,slab("B",.2,.3,.2,.3,0,occupancy="void"))["kind"]=="not_a_solid_contact"


def test_oriented_wall_misses_diagonal_route_where_bbox_would_false_block():
    # The wall's AABB spans the route center, but the slanted wall does not.
    path=[RouteLeg("walk",(0,0,0),(2,2,0))]
    floor=slab("floor",-1,3,-1,3,0)
    far=patch("diagonal",[(-.55,0,0),(1.45,2,0),(1.45,2,2),(-.55,0,2)])
    assert run(path,[floor,far])["status"]=="modeled_route_clear"
    near=patch("diagonal",[(-.20,0,0),(1.80,2,0),(1.80,2,2),(-.20,0,2)])
    r=run(path,[floor,near])
    assert r["status"]=="blocked"
    assert r["issues"][0]["code"]=="body_envelope_collision"


def test_thin_lintel_and_unknown_overhead_on_body_edge_are_not_missed():
    path=[RouteLeg("walk",(0,0,0),(3,0,0))]
    floor=slab("floor",-1,4,-1,1,0)
    lintel=slab("lintel",1.022,1.028,.168,.184,1.82,"soffit")
    r=run(path,[floor,lintel])
    assert r["status"]=="blocked" and r["issues"][0]["code"]=="insufficient_headroom"
    assert r["issues"][0]["witness"][2]==pytest.approx(1.82)
    above=slab("lintel",1.022,1.028,.168,.184,1.88,"soffit")
    assert run(path,[floor,above])["status"]=="modeled_route_clear"
    withheld=slab("unknown",1.022,1.028,.168,.184,1.82,"soffit",occupancy="occluded")
    r=run(path,[floor,withheld])
    assert r["status"]=="unknown" and r["issues"][0]["source"]=="test-witness"


def test_known_void_witness_does_not_remove_a_solid_wall():
    path=[RouteLeg("walk",(0,0,0),(3,0,0))]
    floor=slab("floor",-1,4,-1,1,0)
    pv=[(1,-.6,0),(1,.6,0),(1,.6,2.4),(1,-.6,2.4)]
    void=patch("opening",pv,"opening","void")
    blocked=patch("raw-wall",pv,"wall")
    assert run(path,[floor,void])["status"]=="modeled_route_clear"
    assert run(path,[floor,void,blocked])["status"]=="blocked"


def test_route_gaps_and_unknown_semantics():
    path=[RouteLeg("walk",(0,0,0),(3,0,0))]
    left=slab("left",-1,1,-1,1,0)
    edge=slab("edge",1,2,-.1,.1,0)
    right=slab("right",2,4,-1,1,0)
    r=run(path,[left,edge,right])
    assert r["status"]=="blocked"
    assert r["legs"][0]["uncovered"][1]==[]
    for f in (0,2):
        assert r["legs"][0]["uncovered"][f][0]==pytest.approx([1/3,2/3],abs=1e-4)
    occlusion=slab("uncertain",1,2,-1,1,0,evidence="unknown",occupancy="occluded")
    r=run(path,[left,occlusion,right])
    assert r["status"]=="unknown"
    assert any(q["code"]=="support_evidence_unknown" for q in r["issues"])
    assert run(path,[left,edge,right],model_complete=False)["status"]=="unknown"
    assert run(path,[slab("floor",-1,4,-1,1,0)],start_region_free=False)["status"]=="unknown"


def test_stair_reuse_and_discontinuous_route():
    flight=Flight(start=(0,0,0),end=(.60,0,.4),width=.9,steps=2)
    proposal=inspect_stairs([flight],endpoints_connected=(True,True))
    route=route_legs_from_stairs(proposal)
    assert [l.role for l in route]==["riser","tread","riser","tread"]
    supports=[slab("ground",-.7,0,-1,1,0,"ground"),slab("tread1",0,.3,-1,1,.2,"tread"),
              slab("tread2",.3,.6,-1,1,.4,"tread")]
    assert run(route,supports)["status"]=="modeled_route_clear"
    shifted=[RouteLeg("walk",(.25,-.1,.2),(.35,-.1,.2))]
    r=run(route[:2]+shifted,supports)
    assert any(i["code"]=="discontinuous_route" for i in r["issues"])


def test_one_supported_end_of_sloped_patch_is_not_enough_to_exempt_collision():
    flat=slab("floor",-1,3,-1,1,0)
    narrowing=patch("sloping-ledge",[(0,-1,0),(2,-1,1.0),(2,1,1.),(0,1,0)],"floor",evidence="deduced")
    r=run([RouteLeg("walk",(0,0,0),(2,0,0))],[flat,narrowing])
    assert r["status"]=="blocked" and r["issues"][0]["surface"]=="sloping-ledge"


def test_invalid_patches_fail_closed():
    a=slab("floor",0,3,-1,1,0)
    concave=patch("c",[(0,0,0),(2,0,0),(1,.25,0),(2,1,0),(0,1,0)])
    with pytest.raises(ValueError,match="convex"):
        surface_relation(a,concave)
    nonplanar=patch("c",[(0,0,0),(2,0,0),(1,1,.4),(0,1,0)])
    with pytest.raises(ValueError,match="nonplanar"):
        surface_relation(a,nonplanar)


def test_sloped_floor_lateral_traces_support_oblique_walk():
    path=[RouteLeg("walk",(0,0,.4),(2,0,.8))]
    ramp=patch("grade",[(-1,-1,.2),(3,-1,1.),(3,1,1.),(-1,1,.2)],"ramp",evidence="deduced")
    r=run(path,[ramp])
    assert r["status"]=="modeled_route_clear"
    assert r["surface_provenance"]["grade"]["evidence"]=="deduced"
    assert all(not x for x in r["legs"][0]["uncovered"])


def test_closed_polygon_relation_is_stable_when_origin_translated_and_face_reversed():
    off=1e5
    a=slab("A",off,off+2,off,off+2,off)
    b=patch("B",[(off+1,off+1,off+1),(off+1,off+1,off),(off+1,off+2,off),(off+1,off+2,off+1)])
    assert surface_relation(a,b)["kind"]=="tee_contact"
    c=SurfacePatch("C",b.role,b.vertices,b.occupancy,"unknown",b.source)
    assert surface_relation(a,c)["kind"]=="unknown"


def test_near_foot_allowance_keeps_unknown_and_wall_contacts_visible():
    from brickhouse.spatial_routes import RouteLeg, SurfacePatch, inspect_route
    lane=[RouteLeg("floor",(0,0,0),(2,0,0))]
    base=SurfacePatch("ground","ground",((-1,-1,0),(3,-1,0),(3,1,0),(-1,1,0)),
                      "solid","observed","test")
    tiny=((.8,-.25,.011),(1.2,-.25,.011),(1.2,.25,.011),(.8,.25,.011))
    def run(role,occupancy,evidence):
        return inspect_route(lane,[base,SurfacePatch("shape",role,tiny,occupancy,evidence,"test")],
                             radius=.16,headroom=1.8,max_riser=.2,model_complete=True,
                             start_region_free=True,floor_transition_allowance=.022)
    assert run("ramp","solid","deduced")["status"]=="modeled_route_clear"
    assert run("wall","solid","deduced")["status"]=="blocked"
    assert run("ramp","unknown","unknown")["status"]=="unknown"
