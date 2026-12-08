import sys
from pathlib import Path
import cv2
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).parent))
from cues import extract,cross_view
from models import make
from house import topology


@pytest.mark.parametrize('name',['red','gropius','rietveld'])
def test_fully_editable_parts(name):
    parts=make(name)
    assert len({p.id for p in parts})==len(parts)
    assert all(r['watertight_component'] for r in topology(parts))
    assert {'ground','wall','roof','window'}<={p.role for p in parts}


def test_flat_dark_is_not_an_opening():
    blank=np.full((480,640),27,np.uint8)
    assert extract(blank)=={'axes':[],'segments':[],'corners':[]}
    assert cross_view(blank,blank)['state']=='insufficient'


def test_axis_detection_is_undirected():
    synthetic=np.full((460,640),245,np.uint8)
    for x in (100,200,300,400,500):
        cv2.rectangle(synthetic,(x,100),(x+40,360),20,2)
    assert any(abs(a['degrees']-90)<3 for a in extract(synthetic)['axes'])


def test_photo_to_photo_method_abstains_without_tracks():
    blank=np.zeros((460,640),np.uint8)
    cv2.line(blank,(20,30),(300,230),255,2)
    assert cross_view(blank,np.roll(blank,5,axis=1))['state']=='insufficient'


def contains(parts, x,y,z):
    # This point control is used on wall cells, whose bounds are their volume.
    return any(np.all(p.v.min(0)<(x,y,z)) and np.all(p.v.max(0)>(x,y,z))
               for p in parts if p.role=='wall' and 'arch_spandrel' not in p.id)


def test_portal_and_masonry_are_separate_queries():
    p=make('red')
    assert not contains(p,9.615,.08,1.40)
    assert contains(p,9.615,.08,2.40) and contains(p,8.7,.08,1.40)


def test_landing_mouth_not_filled_by_wall():
    p=make('gropius')
    assert not contains(p,7.77,.08,3.8)
    assert contains(p,7.10,.08,3.8)
    assert any(e.role=='platform' and e.id=='landing_link' for e in p)


def test_shroeder_preserves_a_void_below_projected_floor():
    p=make('rietveld')
    assert not contains(p,1.45,-.66,1.4)
    d=next(x for x in p if x.id=='elevated_outer_floor')
    assert d.v.min(0)[1] < -.66 and d.v.min(0)[2] > 1.4


@pytest.mark.parametrize('name',['red','gropius','rietveld'])
def test_local_assembly_witnesses(name):
    from verify import audit
    r=audit(name,make(name))
    assert r['state']=='compatible_model_checks_only'
    assert 'photo_match' in r['not_certified']
