from dataclasses import replace

import numpy as np
import pytest

from brickhouse.render_inspection import scene_sha256
from scripts.benchmark_independent_timber_module import (
    TimberSpec, build_timber, interval, line_votes, outline, project_parameter,
)


def test_same_deck_off_center_support_moves_both_y_arms_to_one_stem():
    spec=TimberSpec()
    meshes=build_timber(spec)
    def x_center(obj):
        q=np.array(obj.triangles).reshape((-1,3))
        return (q[:,0].min()+q[:,0].max())/2
    assert x_center(next(m for m in meshes if m.object_id=="timber-module-post"))==pytest.approx(.72)
    assert scene_sha256(meshes)!=scene_sha256(build_timber(replace(spec,post_x=.5)))
    assert len([m for m in meshes if "Y-arm" in m.object_id])==2


def test_rectangle_and_bevel_have_distinct_continuous_exposed_edge_networks():
    a=TimberSpec()
    b=replace(a,post_x=.67,bevel_x=.095,bevel_y=.11)
    assert len(outline(a))==4
    assert len(outline(b))==5
    assert b.depth>outline(b)[2][1]
    for s in (a,b):
        mesh=build_timber(s)
        ids=[m.object_id for m in mesh]
        assert len(set(ids))==len(ids)
        assert sum("module-rail-" in x for x in ids)==len(outline(s))


def test_unphysical_cut_and_outside_brace_fail_closed():
    with pytest.raises(ValueError):
        build_timber(TimberSpec(bevel_x=.2))
    with pytest.raises(ValueError,match="outside"):
        build_timber(TimberSpec(bevel_x=.32,bevel_y=.24,post_x=.83))


def test_picture_projection_does_not_make_centered_control_fit():
    q=interval((534,544),(346,365),(605,618))
    assert q==pytest.approx((.667984,.764479),abs=1e-6)
    assert max(project_parameter(.5,k) for k in (-.25,.25))<q[0]
    trial=sorted(project_parameter(.72,k) for k in (-.25,.25))
    assert max(trial[0],q[0])<min(trial[1],q[1])
    assert line_votes(np.zeros((40,60,3),dtype=np.uint8),((10,20),(50,20)))==0
