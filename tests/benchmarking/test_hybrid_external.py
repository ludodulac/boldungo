"""Finite-distance and open support regressions for the public benchmark."""
import importlib.util
import numpy as np
import pytest

if importlib.util.find_spec("pycolmap") is None or importlib.util.find_spec("cv2") is None:
    pytest.skip("Optional public stereo benchmark dependencies",allow_module_level=True)

from scripts.benchmark_hybrid_external import fit_patches, point_triangle_distance


def test_point_distance_does_not_reward_infinite_planes():
    t=[[[0,0,0],[1,0,0],[0,1,0]]]
    d=point_triangle_distance([[.2,.3,2],[1,1,0],[-1,0,0]],t)
    np.testing.assert_allclose(d,[2, np.sqrt(.5),1],atol=1e-8)


def test_separated_support_tiles_never_span_void():
    pos=np.concatenate([np.linspace(-.31,-.07,29),np.linspace(.08,.31,29)])
    x,z=np.meshgrid(pos,np.linspace(-.24,.24,41),indexing="ij")
    cloud=np.column_stack((x.ravel(),np.zeros(x.size),z.ravel()))
    labels=np.column_stack((cloud[:,0]<0,cloud[:,0]>0))
    patches=fit_patches(cloud,labels,np.array([0,0,1]))
    assert len(patches)==1 and patches[0].role=="vertical"
    assert min(patches[0].support)>400
    d=point_triangle_distance([[0,0,0],[-.2,0,.1]],patches[0].triangles)
    assert d[0]>.025
    assert d[1]<.002
