"""Conservative local tests; none certifies a particular photographed stair."""
from dataclasses import replace
from math import hypot

import pytest

from brickhouse.independent_ouvrage import OuvrageSpec, build_ouvrage
from brickhouse.render_inspection import scene_sha256


def bounds(mesh,label):
    obj=next(o for o in mesh if o.object_id==label)
    values=tuple(zip(*(p for tri in obj.triangles for p in tri)))
    return tuple(map(min,values)),tuple(map(max,values))


@pytest.mark.parametrize("kind,flight_count,turn", [("straight",1,None),("left",2,90.),
                                                    ("right",2,90.),("return",2,180.)])
def test_passage_ground_and_destination_are_invariant(kind,flight_count,turn):
    spec=OuvrageSpec(configuration=kind)
    mod=build_ouvrage(spec)
    assert scene_sha256(mod.mesh)
    assert mod.report["passage"]["state"]=="clear_of_listed_members"
    assert mod.reserved_void.lo==(-.5,-.3,0.)
    assert mod.reserved_void.hi==(.5,.9,1.5)
    assert len(mod.flights)==flight_count
    assert mod.flights[0].start[2]==0
    assert mod.flights[-1].end==pytest.approx((-.62,.45,1.66))
    assert len(mod.landings)==(0 if kind=="straight" else 1)
    assert mod.report["stair_inspection"]["turns_deg"] == ([] if turn is None else [turn])
    assert not any(i["status"]=="blocked" for i in mod.report["stair_inspection"]["issues"])


def test_open_and_closed_cheeks_do_not_change_flight_proportions():
    s=OuvrageSpec(lower_steps=6, upper_steps=5)
    closed=build_ouvrage(s)
    opened=build_ouvrage(replace(s,cheek="open"))
    assert closed.flights==opened.flights
    assert closed.report["flight_proportions"]==opened.report["flight_proportions"]
    assert any("cheek" in o.object_id for o in closed.mesh)
    assert not any("cheek" in o.object_id for o in opened.mesh)
    a,b=closed.flights
    assert closed.report["flight_proportions"][0]["going"]==pytest.approx(hypot(a.end[0]-a.start[0],a.end[1]-a.start[1])/a.steps)
    assert closed.report["flight_proportions"][1]["rise"]==pytest.approx((b.end[2]-b.start[2])/b.steps)


def test_mirrored_hypothesis_preserves_void_and_changes_approach_side():
    a=build_ouvrage(OuvrageSpec())
    b=build_ouvrage(OuvrageSpec(mount_side=1))
    assert a.reserved_void==b.reserved_void
    for p,q in zip(a.flights,b.flights):
        assert q.start==pytest.approx((-p.start[0],p.start[1],p.start[2]))
        assert q.end==pytest.approx((-p.end[0],p.end[1],p.end[2]))
    assert scene_sha256(a.mesh)!=scene_sha256(b.mesh)
    assert b.report["passage"]["state"]=="clear_of_listed_members"


def test_deck_parapet_can_conceal_stair_without_changing_guard_profile():
    a=build_ouvrage(OuvrageSpec())
    b=build_ouvrage(OuvrageSpec(top_parapet_height=.70))
    assert bounds(b.mesh,"top-parapet-mouth")[1][2]-bounds(a.mesh,"top-parapet-mouth")[1][2]==pytest.approx(.18)
    assert bounds(a.mesh,"flight-0-parapet-0-0")==bounds(b.mesh,"flight-0-parapet-0-0")
    assert b.report["building_interface"]["state"]=="unplaced_relative_to_host"


@pytest.mark.parametrize("kwargs",[{"lower_steps":0},{"cover_depth":.6},{"stair_width":.92},
                    {"mount_side":0},{"turn_depth":.5},{"lower_rise_fraction":1.0},
                    {"opening_height":float("inf")},{"cheek":"unknown"}])
def test_incoherent_assembly_is_not_generated(kwargs):
    with pytest.raises(ValueError):
        build_ouvrage(OuvrageSpec(**kwargs))


def test_raked_parapet_pieces_share_crown_at_every_nosing_in_all_families():
    for kind in ("left","right","return","straight"):
        o=build_ouvrage(OuvrageSpec(configuration=kind,guard_profile="raked"))
        assert scene_sha256(o.mesh)
        assert o.report["parapet_crown"]=="raked"
        assert o.report["passage"]["state"]=="clear_of_listed_members"
        assert not any(i["status"]=="blocked" for i in o.report["stair_inspection"]["issues"])
        for i,f in enumerate(o.flights):
            for side in (0,1):
                for j in range(f.steps-1):
                    a=bounds(o.mesh,f"flight-{i}-parapet-raked-{side}-{j}")
                    b=bounds(o.mesh,f"flight-{i}-parapet-raked-{side}-{j+1}")
                    assert a[1][2]-b[0][2]==pytest.approx(.52)
