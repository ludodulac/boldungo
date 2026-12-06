from scripts.benchmark_spatial_construction import fixtures, inspect, ref, scene_sha256


def test_rebuilt_contenders_keep_openings_and_challenge_walk_to_landing():
    variants, _ = fixtures(ref.validate_photos(ref.PHOTOS))
    def body(item):
        return tuple(o for o in item.mesh if "wall" in o.object_id or o.object_id.startswith(("roof","portal")))
    reference = variants["reference"]
    assert {scene_sha256(body(v)) for v in variants.values()} == {scene_sha256(body(reference))}
    baseline = inspect(reference,"reference")
    revised = inspect(variants["right-angle-revised"],"right-angle-revised")
    switchback = inspect(variants["return"],"return")
    assert baseline["stair"]["0.031"]["status"] == "blocked"
    assert not any(i.get("obstacle") == "portal-lintel" for i in revised["stair"]["0.031"]["issues"])
    assert revised["lower_contact_diagnostic"]["in_sampled_surface"] is False
    assert switchback["stair"]["0.031"]["configuration"] == "U"
    assert switchback["stair"]["0.031"]["status"] != "modeled_route_clear"
    assert switchback["local_undercroft_crossing"]["clear"] == baseline["local_undercroft_crossing"]["clear"]
    supported = inspect(variants["return-supported"],"return-supported")["stair_turn_support"]
    assert supported[0]["top_separation"] == 0
    assert supported[0]["foot_separation"] == 0
    assert supported[0]["observed_contact"] is False
