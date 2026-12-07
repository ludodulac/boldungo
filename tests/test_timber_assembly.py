import numpy as np
import pytest

from brickhouse.spatial_sections import section_edges
from scripts.benchmark_independent_timber_module import TimberSpec
from scripts.benchmark_surface_timber import Trace
from scripts.benchmark_timber_assembly import Layout, _seg_residual, assemble, variants


def test_timber_bearing_is_finite_ground_connection_and_cut_contains_both_braces():
    layout = variants()[1]
    result = assemble(layout)
    assert result["bearing"]["assemblies"][0]["decks"][0]["carriers"][0]["path"] == [
        "deck-bearing-patch", "bearing-beam", "post", "ground-datum"
    ]
    assert all(r["post_contact_area"] > 0 and r["bearing_beam_contact_area"] > 0
               and r["within_deck_polygon"] for r in result["brace_interfaces"])
    cut = section_edges(result["mesh"], axis=1, level=result["support_plan"][1])
    assert {"brace_left", "brace_right", "post", "bearing-beam"} <= {e.object_id for e in cut}


def test_gap_can_appear_connected_in_projection_but_breaks_ground_path():
    open_joint = assemble(variants()[-1])
    assert open_joint["bearing"]["assemblies"][0]["state"] == "construction_unresolved"
    assert open_joint["bearing"]["interfaces"][1]["state"] == "gap"
    assert all(h["post_contact_area"] > 0 and h["bearing_beam_contact_area"] == 0
               for h in open_joint["brace_interfaces"])


def test_offset_is_relative_to_visible_bend_not_whole_deck_length():
    candidate = assemble(variants()[1])
    assert candidate["bearing_axis_to_visible_bend_ratio"] == pytest.approx(.69/.96)
    assert assemble(variants()[3])["bearing_axis_to_visible_bend_ratio"] < .55


def test_polygon_rejects_beam_corners_clipped_by_bevel():
    with pytest.raises(ValueError, match="footprint"):
        assemble(Layout("bad-bevel", TimberSpec(post_depth=.98, bevel_x=.21, bevel_y=.22)))


def test_edge_angle_is_not_a_contact_test():
    witness = Trace((8.,2.),(10.,2.),1.,1)
    r = _seg_residual(np.array(((0.,0.),(5.,0.))), witness)
    assert r == pytest.approx({"angle_deg":0., "line_offset_px":2., "beyond_finite_axis_px":4.})


def test_guard_returns_share_consecutive_ends_without_inferring_hidden_fasteners():
    layout = variants()[1]
    result = assemble(layout)
    assert len(result["modelled_rail_joints"]) == 3
    assert (result["outline"][-2] in {j["vertex"] for j in result["modelled_rail_joints"]})
    assert all(j["end_gap"] == 0 for j in result["modelled_rail_joints"])
