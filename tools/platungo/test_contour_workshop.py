from xml.etree import ElementTree as ET

import numpy as np
import pytest

from contour_workshop import build, coverage, fields, trace
from platungo import ROOT,load_catalogue
from side_contour import overlap, xyz, compose, SIDE


def test_continuous_clipping_not_center_sampling():
    diagonal=[(0,0),(2,0),(0,2)]
    assert coverage(diagonal,0,0,2,2)==2
    assert coverage(diagonal,1,0)==.5
    assert 0<coverage(diagonal,1.71,0,.5,.5)<.05


def test_curve_and_orientation_independent_of_brick_mask():
    pts=trace([[0,0],[1,0],[1,1,0,1,0,0]],.01)
    assert 0.58<coverage(pts,0,0)<1
    a,q=fields([{'path':[(0,0),(.4,0),(1,.6),(1,1),(0,1)]}],(0,0),1,(1,1))
    assert a[0,0,0]==pytest.approx(.82)
    assert q[0,0,0]==0


def test_fixture_joins_contact_and_keeps_detail_on_synthetics(tmp_path):
    guide={'origin':[0,0],'extent':[17,15], 'regions':[
        {'module':'arc','name':'arc','color':19,'depth':6,
         'path':[(0,2),(4,0),(14,0,16,6,16,10),(12,14),(0,14)]},
        {'module':'spot','name':'spot','color':0,'core_color':19,'depth':8,'finish':'round',
         'path':[(4,4),(7,4),(7,7),(4,7)]}]}
    result=build(guide,tmp_path,1.0)
    assert all(x['passed'] and x['pieces']==x['connected'] for x in result.values())
    assert '98138.dat' in (tmp_path/'faces-contours.ldr').read_text()
    svg=ET.parse(tmp_path/'contours.svg').getroot()
    assert svg.get('viewBox')=='0 0 17 15'
    assert 'C ' in svg[0].get('d')


def test_malformed_guide_refused_before_any_file(tmp_path):
    guide={'origin':[0,0],'extent':[10,10],
           'regions':[{'module':'../../escape','color':19,'depth':4,'path':[(0,0),(2,0),(1,1)]}]}
    with pytest.raises(ValueError):build(guide,tmp_path,1)
    assert not list(tmp_path.iterdir())


def test_side_rotation_and_envelope_contact():
    assert xyz(SIDE,(0,1,0))==(0,0,1)
    assert compose(SIDE,(1,0,0,0,1,0,0,0,1))==SIDE
    from types import SimpleNamespace
    a=SimpleNamespace(minimum=(0,0,0),maximum=(1,1,1))
    b=SimpleNamespace(minimum=(1,0,0),maximum=(2,1,1))
    c=SimpleNamespace(minimum=(.98,0,0),maximum=(2,1,1))
    assert not overlap(a,b) and overlap(a,c)
