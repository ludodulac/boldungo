from build import make
from inspect_house import routes
import pytest


@pytest.mark.parametrize('cycle',[0,1,2])
def test_six_editable_stages(cycle):
    for stage in range(1,7):
        model=make(stage,cycle)
        assert model['spec']['stage']==stage
        assert model['meshes']
        assert len({m['id'] for m in model['meshes']})==len(model['meshes'])
        for m in model['meshes']:
            assert m['evidence']
            assert all(len(f)>=3 and min(f)>=0 and max(f)<len(m['vertices']) for f in m['faces'])


def test_different_voids_and_two_terrace_levels():
    m={x['id']:x for x in make(6,2)['meshes']}
    assert 'filled-garden-understory' not in m
    assert 'closed-west' not in m and 'carbay-transverse-return' in m
    assert 'east-end-round-pane' in m
    assert 'street-side-opening-3-door-swung-in' in m
    assert m['raised-gallery']['vertices'][4][2] > m['lower-terrace']['vertices'][4][2]
    north_roof=('main-pan-1','lower-pan-1')
    south_roof=('main-pan-0','lower-pan-0')
    assert all(m[n]['vertices'][7][2]==pytest.approx(2.85) for n in north_roof)
    assert m[south_roof[0]]['vertices'][4][2]-m[south_roof[1]]['vertices'][4][2]==pytest.approx(.36)


def test_actual_routes_and_negative_controls():
    rs=routes()
    for k in ('street-to-threshold','garden-stairs-to-gallery','gallery-to-lower-terrace'):
        assert rs[k]['status']=='modeled_route_clear'
        assert all(not any(leg['uncovered']) for leg in rs[k]['legs'])
    assert rs['injected-solid']['status']=='blocked'
    assert rs['injected-unknown']['status']=='unknown'
