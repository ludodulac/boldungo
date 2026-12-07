import numpy as np
from house import make, topology

def test_shape_components_are_editable_and_closed():
    for s,target in [('thatch',{'chimney','door','roof','walls'}),('gable',{'turret','step','door','porch_roof','post'}),('glass',{'glass','post','step','platform','roof'})]:
        model=make(s)
        ids=[p.id for p in model]
        assert len(set(ids))==len(ids)
        assert target<={p.role for p in model}
        assert all(p['watertight_component'] for p in topology(model))

def inside_aabb(parts,p):
    return [q.id for q in parts if (p>q.v.min(0)).all() and (p<q.v.max(0)).all()]

def test_glazed_pavilion_preserves_the_visible_underfloor_void():
    test=np.array([7.5,2,.56])
    assert inside_aabb(make('glass',False),test)
    assert not inside_aabb(make('glass'),test)

def test_porch_and_glazed_decks_have_no_large_air_gap_above_top_stair():
    for scene,step_name,platform in [('gable','entry_tread_5','porch_plinth'),('glass','bottom_stair_tread_4','lower_terrace_slab'),('glass','middle_stair_tread_4','living_floor_elevated')]:
        parts={p.id:p for p in make(scene)}
        z_step=parts[step_name].v[:,2].max()
        z_deck=parts[platform].v[:,2].max()
        assert abs(z_step-z_deck)<.011
