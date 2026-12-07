import pytest

from brickhouse.constructive_stairs import local_l_repairs
from brickhouse.spatial_stairs import Flight, Obstacle


def test_repair_can_preserve_l_and_frozen_exit_and_expose_supported_terrain():
    a=Flight((-.6,.10,0),(0,.10,.15),.12,6)
    b=Flight(a.end,(0,0,.32),.12,6)
    o=Obstacle("lip",(-.06,-.04,.27),(.06,0,.32))
    r=local_l_repairs(a,b,approach_positions=(.10,.14,.18,.4),
        turning_levels=(.15,.20,.26),tread_counts=((6,6),(8,3),(9,2)),
        ground_at=lambda xy: 0. if xy[1]<=.19 else None,
        obstacles=(o,),body_radii=(.022,.031,.042),headroom=.16,tread_min=.02,
        riser_max=.04,pad_half_size=.048,tolerance=.012)
    assert r and r[0].profile_collision_free == (True,True,True)
    assert r[0].upper.end == b.end
    assert r[0].pad_corners_over_modeled_ground == 4
    assert all(row.lower.start[1] != .4 for row in r)


def test_wrong_axes_cannot_be_silently_reinterpreted():
    a=Flight((-.6,.08,0),(0,.19,.15),.12,6)
    b=Flight(a.end,(0,0,.32),.12,6)
    with pytest.raises(ValueError,match="orthogonal"):
        local_l_repairs(a,b,approach_positions=(.15,),turning_levels=(.26,),tread_counts=((9,2),),
            ground_at=lambda xy:0.,obstacles=(),body_radii=(.02,),headroom=.16,tread_min=.02,
            riser_max=.04,pad_half_size=.048,tolerance=.012)
