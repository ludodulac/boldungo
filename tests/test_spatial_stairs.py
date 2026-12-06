import pytest

from brickhouse.spatial_stairs import Boundary, Flight, Landing, Obstacle, inspect_stairs


A = Flight((0, 0, 0), (2, 0, 1.2), 1.0, 8)
L = Flight((2.7, .8, 1.2), (2.7, 2.8, 2.4), 1.0, 8)
U = Flight((2, 1.1, 1.2), (0, 1.1, 2.4), 1.0, 8)
PAD = Landing(((2, -.55), (3.25, -.55), (3.25, 1.67), (2, 1.67)), 1.2)


def assess(flights, landings=(), obstacles=(), **kwargs):
    return inspect_stairs(flights, landings, obstacles, obstacles_complete=True,
                          endpoints_connected=(True, True), **kwargs)


@pytest.mark.parametrize(("flights", "landings", "expected"), [
    ([A], [], "straight"),
    ([A, L], [PAD], "L"),
    ([A, U], [PAD], "U"),
])
def test_configurations_and_route(flights, landings, expected):
    report = assess(flights, landings)
    assert report["status"] == "modeled_route_clear"
    assert report["configuration"] == expected
    assert len([r for r in report["route"] if r["role"] == "tread"]) == 8 * len(flights)
    assert all(a["end"] == b["start"] for a, b in zip(report["route"], report["route"][1:]))


def test_bad_pad_or_absence_is_not_a_supported_turn():
    short = Landing(((2, -.5), (2.3, -.5), (2.3, .15), (2, .15)), 1.2)
    wrong = Landing(PAD.polygon, 1.6)
    for pads in ([], [short], [wrong]):
        codes = {i["code"] for i in assess([A, L], pads)["issues"]}
        assert "unsupported_or_obstructed_connection" in codes


def test_concave_narrow_pinch_does_not_make_an_apparent_path_walkable():
    skinny = Landing(((2, -.55), (2.44, -.55), (2.44, .7), (3.25, .7),
                       (3.25, 1.67), (2, 1.67), (2, .55), (2.24, .55),
                       (2.24, .05), (2, .05)), 1.2)
    assert assess([A, L], [skinny])["status"] == "blocked"


def test_obstruction_between_tread_endpoints_is_not_sampled_away():
    slab = Obstacle("beam", (.118, -.2, 1.2), (.12, .2, 1.3))
    model = assess([A], obstacles=[slab], radius=.01)
    assert model["status"] == "blocked"
    assert model["issues"] == [{"code": "path_intersects_obstacle", "flight_index": 0,
                                "obstacle": "beam", "status": "blocked"}]


def test_level_floor_touch_without_penetration_is_clear():
    floor = Obstacle("floor", (-1, -1, -.2), (1, 1, 0))
    assert assess([A], obstacles=[floor])["status"] == "modeled_route_clear"


def test_mixed_wall_and_parapet_coverage_does_not_hide_far_edge():
    model = inspect_stairs([A], boundaries=[
        Boundary(0, "left", 0, 1.45, .01, "wall"),
        Boundary(0, "left", 1.45, 2, .015, "parapet"),
        Boundary(0, "right", 0, 2, .2, "guardrail"),
    ])
    assert model["status"] == "unknown"
    assert [b["status"] for b in model["boundaries"]] == ["modeled_continuity", "unknown"]
    assert model["boundaries"][1]["unconfirmed_intervals"] == [[0, 2.0]]


def test_invalid_and_size_restricted_flights():
    with pytest.raises(ValueError):
        assess([Flight(A.start, A.end, A.width, 0)])
    report = assess([Flight(A.start, A.end, .3, A.steps)])
    assert report["issues"][0]["code"] == "flight_too_narrow"

