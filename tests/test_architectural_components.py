"""Component evidence must not confuse rails, platforms or sampled contacts."""
from dataclasses import replace

import numpy as np
import pytest

from brickhouse.photo_scene_v2_render import _box
from brickhouse.render_inspection import Camera, MeshObject
from brickhouse.vision.architectural_components import ContactProbe, component_view_evidence, inspect_components
from brickhouse.vision.photo_render_comparison import mask_from_labels, render_label_evidence


def box(name, *coords):
    return MeshObject(name, _box(*coords))


CAM = Camera("yard", (4., -6., 4.), (1., 1., 1.), 7.)
DECK = box("deck", 0., 2., 0., 3., 1.8, 2.)
RAIL = box("rail", 1.93, 2., 0., 3., 2., 3.)
POST = box("post", 1.7, 1.9, .4, .6, 0., 1.8)


def test_platform_spans_follow_declared_axes_and_rail_cannot_change_them():
    defs = {"platelage": ("deck",), "garde-corps": ("rail",), "sol": ()}
    a = inspect_components((DECK,RAIL), defs, axes={"platelage":(0,4)}, vertical_datums={"platelage":.25})
    raised = box("rail", 1.93, 2., 0., 3., 2., 3.5)
    b = inspect_components((DECK,raised), defs, axes={"platelage":(0,4)}, vertical_datums={"platelage":.25})
    da, db = (r["components"]["platelage"]["model_dimensions"] for r in (a,b))
    assert da == db
    assert (da["width_m"],da["depth_m"],da["highest_horizontal_patch_area_m2"]) == (3.,2.,6.)
    assert da["top_above_datum_m"] == 1.75
    rail = b["components"]["garde-corps"]["model_dimensions"]
    assert rail["vertical_extent_m"] == 1.5
    assert rail["width_m"] is rail["top_above_datum_m"] is None
    assert b["components"]["sol"]["model_dimensions"]["unknown"]["depth_m"] == "component_not_modeled"


def test_layered_or_sloped_tops_do_not_generate_fake_platelage_area():
    same = replace(DECK, object_id="double")
    sloped = MeshObject("roof", (((0,0,1),(1,0,1),(0,1,2)),))
    a = inspect_components((DECK,same,sloped), {"deck":("deck","double"),"roof":("roof",)})
    assert a["components"]["deck"]["model_dimensions"]["unknown"]["highest_horizontal_patch_area_m2"] == (
        "overlapping_horizontal_top_triangles"
    )
    assert a["components"]["roof"]["model_dimensions"]["unknown"]["highest_horizontal_patch_area_m2"] == (
        "no_horizontal_patch_at_top"
    )


def test_label_masks_count_visible_deck_and_rail_independently():
    parts = (DECK, RAIL)
    frame, labels = render_label_evidence(parts, CAM, width=100, height=100)
    defs = {"deck":("deck",),"rail":("rail",),"support":()}
    all_views = inspect_components(parts, defs, renders=((frame, labels),))
    for name in ("deck","rail"):
        actual = mask_from_labels((frame,labels), name)
        row = all_views["components"][name]["views"]["yard"]
        assert row["visible_pixels"] == actual.sum() > 0
        assert row["fraction_of_rendered_silhouette"] == pytest.approx(actual.sum() / (labels>0).sum())
    assert all_views["components"]["support"]["views"]["yard"]["status"] == "not_visible_or_absent"


def test_joint_samples_distinguish_attached_post_floating_post_and_unknown_terrain():
    roots = {"slab": ("deck",),"post":("post",),"grade":()}
    contacts = (
        ContactProbe("post_top","post","slab",((1.8,.5,1.8),)),
        ContactProbe("post_foot","post","grade",((1.8,.5,0.),)),
        ContactProbe("unlocated","post","slab",()),
    )
    a = inspect_components((DECK,POST), roots, contacts=contacts)
    floating = box("post", 1.7,1.9,.4,.6,.1,1.6)
    b = inspect_components((DECK,floating), roots, contacts=contacts)
    assert a["relations"]["post_top"]["status"] == "coincident_at_samples"
    assert b["relations"]["post_top"]["status"] == "mismatch_at_samples"
    assert b["relations"]["post_top"]["samples"][0]["closest_points_separation_m"] == pytest.approx(.2)
    assert b["relations"]["post_foot"]["status"] == b["relations"]["unlocated"]["status"] == "unknown"


def test_contact_false_positive_within_triangle_bounding_box_is_rejected():
    triangle = MeshObject("roof",(((0.,0.,1.),(1.,0.,1.),(0.,1.,1.)),))
    column = box("post",.85,.95,.85,.95,0.,1.)
    joint = ContactProbe("roof_support","column","roof",((.9,.9,1.),))
    res = inspect_components((triangle,column),{"column":("post",),"roof":("roof",)},contacts=(joint,))
    evidence = res["relations"]["roof_support"]
    assert evidence["status"] == "mismatch_at_samples"
    assert evidence["samples"][0]["distance_to_target_m"] == pytest.approx(.4*np.sqrt(2))


def test_component_photo_masks_never_replace_missing_independent_evidence():
    frame = render_label_evidence((DECK, RAIL), CAM, width=100, height=100)
    deck = mask_from_labels(frame,"deck")
    definitions = {"deck": ("deck",), "rail": ("rail",)}
    r = component_view_evidence({"deck":deck}, frame, definitions,
                                projection="proxy", partition="fit", photo_source_id="photo1")
    assert r["components"]["deck"]["metric"]["iou"] == 1.
    assert r["components"]["rail"]["metric"]["status"] == "unknown"
    assert r["projection"] == "proxy"
    q = component_view_evidence({"deck":deck}, frame, definitions, projection="unknown", partition="holdout")
    assert q["components"]["deck"]["metric"]["reason"] == "projection_not_established"
    with pytest.raises(ValueError,match="disjoint"):
        component_view_evidence({"deck":deck,"rail":deck}, frame, definitions, projection="proxy",partition="fit")


def test_render_checksum_and_same_scene_are_required():
    frm, labels = render_label_evidence((DECK, RAIL), CAM,width=100,height=100)
    copied = labels.copy()
    copied[0,0] = 1 if copied[0,0] == 0 else 0
    with pytest.raises(ValueError, match="match"):
        inspect_components((DECK,RAIL),{"deck":("deck",)},renders=((frm,copied),))
    with pytest.raises(ValueError, match="different scene"):
        inspect_components((DECK,),{"deck":("deck",)},renders=((frm, labels),))


def test_declared_groups_cannot_overlap_or_mistype_mesh_ids():
    with pytest.raises(ValueError, match="disjoint"):
        inspect_components((DECK,),{"area":("deck",),"rail":("deck",)})
    with pytest.raises(ValueError, match="unknown mesh"):
        inspect_components((DECK,),{"area":("Deck",)})
