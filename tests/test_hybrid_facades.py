import numpy as np
import pytest

from brickhouse.vision.hybrid_facades import (
    Span, ViewLink, mount_rectangular, plane_aspect, rectify, span_variants, view_islands,
)


def test_perspective_rectification_and_malformed_quad():
    q = [(1, 2), (5, 3), (6, 8), (0, 9)]
    assert np.allclose(rectify(q, q), [[0, 1], [1, 1], [1, 0], [0, 0]])
    with pytest.raises(ValueError):
        rectify([q[0], q[2], q[1], q[3]], q)


def test_metric_not_promoted_even_from_exact_plane():
    q = [(0., 0.), (2., 0.), (2., 1.), (0., 1.)]
    for normal in ((0, 0, 1), (0, 0, -1)):
        a = plane_aspect(q, normal, np.eye(3))
        assert a["aspect"] == pytest.approx(2)
        assert a["rectangular"] and not a["metric"]
    assert not plane_aspect(q, (.3, 0, 1), np.eye(3))["rectangular"]
    with pytest.raises(ValueError):
        plane_aspect(q, (1, 0, 0), np.eye(3))


def test_islands_reject_dense_but_unaudited_bridges():
    a = ViewLink("p4", "p5", 28, (.1, .2), True, "separate features")
    b = ViewLink("p3", "p4", 159, (.3, .2), False, "estimated pair")
    c = ViewLink("p1", "p2", 32, (.0287, .2853), True, "narrow")
    groups, yes, maybe = view_islands(["p1", "p2", "p3", "p4", "p5"], [c,b,a])
    assert groups == (("p1",), ("p2",), ("p3",), ("p4", "p5"))
    assert yes == [a] and maybe == [c,b]


def test_conflicting_priors_remain_visible_corr_sources_do_not_outvote():
    one = Span("monocular", 2, 1.9, 2.1, "same image")
    two = Span("typology", 1, .9, 1.1, "function")
    s = span_variants([one]*10 + [two])
    assert s["conflict"] and s["shared_interval"] is None
    assert s["central"] == 1.5 and s["alternatives"] == [1, 1.5, 2]


def test_architectural_closure_not_a_view_link_or_assumed_measure():
    m = mount_rectangular({
        "front": [Span("image", 1, .9, 1.1, "1")],
        "side": [Span("image", 1.2, 1.1, 1.3, "2")],
        "garden": [Span("image", 1.4, 1.3, 1.5, "3")],
    }, 3)
    assert m["closure_status"] == "assumed"
    p = m["panels"]
    assert p["front"][1] == p["side"][0] and p["side"][1] == p["closure"][0]
    assert p["closure"][1] == p["garden"][0] and p["garden"][1] == p["front"][0]
    assert m["relative_adjustments"]["side"][0] > 0
    assert not m["metric"]
