"""Small geometry controls; real-catalog tests run with PLATUNGO_LDRAW."""
from pathlib import Path
import math
import os

import numpy as np
import pytest

from sculpt_search import LDrawLibrary, Mask, Piece, attest_carrier, candidate, export, overlap, role_polygon, spin, triangles
from articulation_benches import snap


def test_pivot_is_exact_with_non_axis_rotation():
    for a in range(0,360,15):
        seat=np.array((31.,-77.,112.))
        peg,carrier,*caps=candidate(seat,a,15,'11477',19)
        assert np.allclose(carrier.position+spin(a) @ (10,8,0),peg.position)
        assert np.allclose(np.array(peg.position)+(0,8,0),seat)
        assert np.isclose(np.linalg.det(np.reshape(carrier.rotation,(3,3))),1)
        assert len(caps)==1


def test_oval_and_bar_remain_actual_piece_ids():
    o=candidate((40,-80,50),225,15,'oval',19,eye=True)
    b=candidate((40,-80,50),225,84,'bar',19)
    assert [q.part for q in o].count('25269')==4
    assert [q.part for q in o].count('98138')==1
    assert b[-2].part=='4081b' and b[-1].part=='87994'
    rr=np.reshape(b[-1].rotation,(3,3))
    assert np.allclose(np.array(b[-1].position)+rr@(0,30,0),
                       np.array(b[-2].position)+spin(225)@(0,2,-20))


def test_rotation_changes_the_curve_fit_not_the_size():
    xy=np.array([(0,3),(20,3),(20,-3),(0,-3)],float)
    rot=spin(45)[np.ix_((0,2),(0,2))]
    target=xy@rot.T
    mask=Mask(target)
    assert np.logical_and(mask.poly(target),mask.target).sum()>2*np.logical_and(mask.poly(xy),mask.target).sum()
    assert abs(np.linalg.det(rot)-1)<1e-10
    assert role_polygon([[10,10],[15,10],[15,15],[10,10]],(10,10),2)[1]==(190,-10)


def test_matrix_output_forbids_shear_and_tall_false_contact(tmp_path):
    p=tmp_path/'bad.ldr'
    bad=Piece('98138',0,(0,0,0),(1,.2,0,0,1,0,0,0,1))
    with pytest.raises(ValueError):export(p,[bad])
    assert not overlap(np.array([[0,0,0],[1,1,1]]),np.array([[1,0,0],[2,1,1]]))


def test_inventories_roundtrip_on_non_axis_pose(tmp_path):
    p=tmp_path/'joint.ldr'
    export(p,list(candidate((40,-80,50),225,84,'bar',19)))
    assert '87994,84,1' in p.with_suffix('.csv').read_text()
    assert '0.70710678' in p.read_text()


@pytest.fixture
def official_library():
    lib=os.getenv('PLATUNGO_LDRAW')
    if not lib:
        pytest.skip('no official LDraw library folder')
    return LDrawLibrary(Path(lib))


def test_real_peg_and_socket_families(official_library):
    res=attest_carrier(official_library)
    assert res['offset_two_ldu_fails'] and res['bar_offset_two_fails']
    assert len(res['cap_sockets']['11477']) == 2
    assert len(res['cap_sockets']['66857']) == 2
    assert res['oval']


def test_real_clip_degrees_and_contact_negative_control(official_library):
    for angle in (0,30,60):
        b,proof=snap(official_library,angle)
        assert len(b)==4 and proof['negative_offset_rejected']
        assert proof['outer_wings_axis_gap_ldu'] > 0
        assert all(len(triangles(official_library,p)) for p in b)
    with pytest.raises(ValueError):snap(official_library,180)


def test_recover_studs_without_moving_sculpture(official_library,tmp_path):
    import json
    from dataclasses import asdict,replace
    from platungo import Placement
    from surface_finish import finish,read_ldr
    p=Placement('3069b',15,0,0,1,0,'surface')
    previous=tmp_path/'base.json'
    previous.write_text(json.dumps({'parts':[asdict(p)]}))
    old=tmp_path/'old.ldr'
    new=tmp_path/'new.ldr'
    export(old,[Piece('3023b',15,p.center())])
    before=read_ldr(old)
    finish(official_library,previous,old,new)
    after=read_ldr(new)
    assert before==after[:1]
    assert after[1].part=='3069b'
    assert json.loads((tmp_path/'finition.json').read_text())['closed_studs']==2
