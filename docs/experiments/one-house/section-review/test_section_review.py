import pytest
from assisted import make_assisted
from check_revision import audit
from brickhouse.vision.section_witness import LevelWitness, top_at, compare_level_differences

def test_missing_surface_is_not_a_zero_level():
    assert top_at([],LevelWitness('obscured',0,0,('deck',))) is None
    r=compare_level_differences({'street': .3, 'deck':None},{'street':.3,'deck':0},
                                 [('street','deck')],measured_span=7,reference_span=7)
    assert r[0]['status']=='unknown'

def test_sampling_does_not_extend_beyond_face():
    mesh=dict(id='roof',vertices=((0.,0.,1.),(1.,0.,2.),(1.,1.,2.),(0.,1.,1.)),faces=((0,1,2,3),))
    assert top_at([mesh],LevelWitness('inside',.4,.8,('roof',)))==pytest.approx(1.4)
    assert top_at([mesh],LevelWitness('outside',1.001,.8,('roof',))) is None

def test_section_frozen_contradiction_and_assisted_repair():
    a=audit()
    assert a['levels_frozen']['C1']['normalized'][0]['status']=='different-order'
    assert a['levels_frozen']['C3']['normalized'][2]['status']=='different-order'
    assert a['levels_assisted']['C1']['normalized'][0]['status']=='compatible'
    assert a['levels_assisted']['C3']['normalized'][2]['status']=='compatible'
    assert a['levels_assisted']['C3']['normalized'][0]['status']=='unknown'

def test_distinct_stage_objects_and_labels():
    for stage in range(1,7):
        m=make_assisted(stage)
        ids=[q['id'] for q in m['meshes']]
        assert len(set(ids))==len(ids)
        assert m['spec']['provenance'].startswith('design-assisted')

def test_independent_obstruction_control():
    r=audit()['routes']
    assert r['gallery-to-low-terrace']['status']=='modeled_route_clear'
    assert r['wall-injected']['status']=='blocked'
    assert r['unknown-injected']['status']=='unknown'
