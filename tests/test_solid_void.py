from brickhouse.vision.architectural_join import CellBox
from brickhouse.vision.solid_void import Mouth, DepthWitness, inspect_void

m = Mouth(0, 0, 1, (0.25, 1.25), (0., 1.75))


def test_rotated_entry_changes_the_protected_volume_not_the_width():
    other = Mouth(1, 1.5, -1, (.25, 1.25), (0., 1.75))
    assert m.prism(.5) == CellBox((0, .25, 0), (.5, 1.25, 1.75))
    assert other.prism(.5) == CellBox((.25, 1, 0), (1.25, 1.5, 1.75))
    assert m.facing((-3,.75)) == 1
    assert m.facing((3,.75)) == -1


def test_surface_contact_is_not_a_volume_intrusion():
    contact = CellBox((0,0,1.75),(2,2,2))
    plug = CellBox((0,.3,.2),(.2,1.1,1.2))
    assert inspect_void(m, .8, [contact,plug], [])["masonry_intrusions"] == [1]


def test_apparent_stop_from_one_view_or_foreground_does_not_close_the_void():
    report = inspect_void(m, .8, [], [DepthWitness("A", .1, (.4,.9), tied_to_structure=True),
            DepthWitness("B", .1, (.4,.9))])
    assert report["photo_depth"] == "unknown"
    assert report["depth_interval"] is None


def test_two_views_can_bound_a_consistent_stop_and_keep_the_minimum():
    r = inspect_void(m,.8,[],[DepthWitness("A",.7,(.6,.9),tied_to_structure=True),
                              DepthWitness("B",.72,(.68,.78),tied_to_structure=True)])
    assert r["photo_depth"] == "bounded"
    assert r["depth_interval"] == (.72,.78)
    assert r["model_too_deep"]


def test_contradiction_requires_return_to_photos():
    report = inspect_void(m,.2,[],[DepthWitness("A",.3,(.6,.9),tied_to_structure=True),
                DepthWitness("B",.2,(.06,.1),tied_to_structure=True)])
    assert report["photo_depth"] == "conflicting_evidence"
    assert report["depth_interval"] is None
    assert report["model_too_shallow"]


def test_two_exit_views_do_not_certify_walkability():
    report = inspect_void(m,.7,[],[DepthWitness(v,independent_exit=True,tied_to_structure=True) for v in ("A","B")])
    assert report["photo_depth"] == "exit_observed_route_unverified"


def test_corner_order_checks_two_features_not_shadow():
    from brickhouse.vision.solid_void import corner_order_residual
    assert corner_order_residual(-.05,-.10,uncertainty=.02) == "consistent"
    assert corner_order_residual(-.05,+.10,uncertainty=.02) == "contradicted"
    assert corner_order_residual(-.01,+.10,uncertainty=.02) == "unresolved"
    assert corner_order_residual(-.05,-.01,uncertainty=.02) == "unresolved"
