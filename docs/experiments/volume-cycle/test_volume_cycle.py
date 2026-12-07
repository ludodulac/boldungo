import pytest
from alternatives import PROFILES,move,review
from classify_cases import audit


def test_seams_move_together_and_floors_stay_ordered():
    for variant in PROFILES.values():
        for point in [(0,0,2.78),(3.017,-2.253,2.78),(8,7.15,6.95)]:
            p=move(point,variant)
            assert p==move(tuple(point),variant)
        z=[move((0,0,z),variant)[2] for z in [0,1.155,2.78,6.95,7.58]]
        assert all(lo<hi for lo,hi in zip(z,z[1:]))
        assert (move((0,0,0),variant)[2])==pytest.approx(0)

def test_visual_tradeoff_prevents_full_promotion():
    r=review()
    assert r['base']['outside_visual_bands']==[]
    assert 'garden_eave_width' in r['wide']['outside_visual_bands']
    assert 'pignon_eave_width' in r['tall']['outside_visual_bands']

def test_annotated_darkness_does_not_make_a_passage():
    r=audit()
    assert r['p4p5_entry']['classification']=='unknown'
    assert r['p4p5_entry']['depth_check']['depth_interval'] is None
    assert r['p3_post_foot']['classification']=='occluded'
