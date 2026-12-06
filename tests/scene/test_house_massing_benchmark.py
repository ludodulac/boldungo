from copy import deepcopy

from scripts.benchmark_exterior_spatial import read_scene
from scripts.benchmark_house_massing import _annex, _roof_and_envelope


def test_width_tradeoffs_leave_depth_and_exterior_untouched():
    source, _ = read_scene()
    a, b = deepcopy(source), deepcopy(source)
    one = _roof_and_envelope(a, "width", 9.3)
    two = _roof_and_envelope(b, "front-ratio", 9.3)
    assert one["wall_width_to_height"] > two["wall_width_to_height"]
    assert one["roof_rise_fraction_of_wall_height"] == two["roof_rise_fraction_of_wall_height"]
    assert a["stairs"] == b["stairs"] == source["stairs"]
    assert a["platforms"] == b["platforms"] == source["platforms"]
    assert one["depth_m"] == two["depth_m"]


def test_real_house_adjacency_counterexample_and_split_lanes_remain_provisional():
    source, _ = read_scene()
    modes = ("source", "front-adjacent", "rear-adjacent", "split-routes")
    base, front, rear, split = [_annex(deepcopy(source), m)[1] for m in modes]
    assert base["transfer"]["max_part_plan_overlap_m2"] > 0
    assert split["transfer"]["max_part_plan_overlap_m2"] == 0
    assert front["photo_5_layout_check"]["joint_conditions_met"]
    assert rear["transfer"]["longest_shared_edge_m"] > 0
    assert not rear["photo_5_layout_check"]["joint_conditions_met"]
    assert front["stair_portal_plan_overlap_at_end_m"] > 0
    assert split["stair_portal_plan_overlap_at_end_m"] == 0
    assert split["end_of_stair_landing_coverage"] >= front["end_of_stair_landing_coverage"]
    assert not split["full_3d_through_clearance_verified"]
