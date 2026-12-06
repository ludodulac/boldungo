import pytest

from brickhouse.render_inspection import MeshObject
from brickhouse.spatial_sections import section_edges


def test_transverse_section_uses_triangles_not_box_and_preserves_level():
    tri = MeshObject("skew", (((0, 0, 0), (1, 2, 0), (2, 0, 2)),))
    cut, = section_edges([tri], axis=0, level=1.5)
    assert cut.a == (1.5, 0., 1.5)
    assert cut.b == (1.5, 1., 1.)
    assert not section_edges([tri], axis=0, level=3)


def test_tangent_vertex_and_coplanar_triangle_are_not_cross_section():
    a = MeshObject("touch", (((0, 0, 0), (1, 1, 1), (2, 0, 1)),))
    b = MeshObject("coplanar", (((0, 0, 0), (1, 1, 0), (2, 0, 0)),))
    assert section_edges([a, b], axis=2, level=0) == ()
    with pytest.raises(ValueError):
        section_edges([a], axis=3, level=0)
