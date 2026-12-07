"""Public geometry tests: connectivity of hypotheses, not external correctness."""
import numpy as np
from envelope import Opening,mesh,topology,ray_pair

def test_roof_families_fit_watertight_single_envelope_even_with_opening_inserts():
    for roof in [('flat',0),('hip_step',1)]:
        W,D,H=8,6,3
        v,f=mesh(W,D,H,[Opening(2,3,1,2,'window'),Opening(3.5,4.2,.2,2.1,'door')],roof)
        t=topology(v,f)
        assert not any(t[n] for n in ('border_edges','other_nonmanifold_edges','wrong_orientation_edges'))
        assert t['components']==1
        assert t['euler']==2 and t['positive_signed_volume']
        y={round(v[p,1],3) for name,face in f if name.startswith('window') for p in face}
        assert len(y)==1 and min(y)>0
        assert any(n.startswith('door') for n,_ in f)

def test_removing_insert_creates_an_opening():
    v,f=mesh(8,6,3,[Opening(2,3,1,2,'window')],('flat',0))
    reduced=[(n,q) for n,q in f if n!='window_01']
    assert topology(v,reduced)['border_edges']==4

def test_ray_pair_matches_known_visible_corner():
    q,d=ray_pair((np.array([0,0,0]),np.array([1.,1.,0])),
                 (np.array([2,0,0]),np.array([-1.,1.,0])))
    assert np.allclose(q,[1.,1.,0]) and d<1.e-10
