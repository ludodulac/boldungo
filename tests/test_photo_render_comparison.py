import numpy as np
import pytest

from brickhouse.render_inspection import Camera, MeshObject
from brickhouse.vision.photo_render_comparison import (
    compare_candidates, compare_view, mask_from_labels, render_label_evidence,
)


def rect(x0, y0, x1, y1):
    a = np.zeros((60, 80), dtype=bool)
    a[y0:y1, x0:x1] = True
    return a


def compare(photo, render, partition="holdout", projection="aligned", name="P1", **kwargs):
    return compare_view(photo, render, partition=partition, projection=projection,
                        view_id=name, alignment_id="frozen-camera", **kwargs)


def test_underoccupied_visible_terrace_flags_without_dimensions():
    shell = rect(40, 4, 76, 49)
    wide, short = rect(3, 25, 40, 42), rect(20, 33, 40, 38)
    p = {"silhouette": shell | wide, "terrace": wide}
    r = {"silhouette": shell | short, "terrace": short}
    score = compare(p, r)
    assert score["metrics"]["terrace_coverage"]["flag"] == "too_small"
    assert score["metrics"]["terrace_coverage"]["photo_fraction"] > .25
    assert score["metrics"]["terrace_coverage"]["render_fraction"] < .06
    assert score["metrics"]["proportions"]["loss"] > 0
    assert compare_candidates([score], [compare(p, p)])["decision"] == "accept"


def test_reversed_stair_shifted_and_missing_opening_and_roof_discontinuity():
    p = {"walls": rect(30, 20, 60, 50), "roof": rect(27, 8, 63, 20),
         "openings": {"door": (44, 37), "window": (35, 29)},
         "stairs": ((9, 48), (22, 38))}
    r = {**p, "roof": rect(27, 8, 63, 14), "openings": {"door": (50, 37)},
         "stairs": p["stairs"][::-1]}
    score = compare(p, r)["metrics"]
    assert score["stair_direction"]["angle_deg"] == pytest.approx(180)
    assert score["roof_wall_continuity"]["loss"] == 1
    assert score["opening_positions"]["missing_ids"] == ["window"]
    assert 0 < score["opening_positions"]["by_opening"]["door"] < 1
    assert compare(p, p)["metrics"]["roof_wall_continuity"]["loss"] == 0


def test_visibility_mask_and_missing_cues_do_not_infer_absence():
    p = {"silhouette": rect(10, 10, 40, 40), "terrace": rect(10, 30, 40, 40),
         "visible": rect(0, 0, 50, 25)}
    assert compare(p, {"silhouette": p["silhouette"]})["metrics"]["terrace"]["status"] == "unknown"
    assert compare(p, p, projection="unknown")["metrics"]["silhouette"]["reason"] == "projection_not_established"
    r = {"silhouette": np.zeros((16, 16), dtype=bool)}
    assert compare(p, r)["metrics"]["silhouette"]["reason"] == "rasters_not_in_same_frame"


def test_candidate_requires_aligned_holdout_and_rejects_regressions():
    p = {"silhouette": rect(5, 5, 40, 40), "walls": rect(5, 5, 40, 40)}
    clipped = {**p, "silhouette": rect(5, 5, 30, 40)}
    bad_wall = {**p, "walls": rect(5, 5, 10, 40)}
    for part, proj in (("fit", "aligned"), ("holdout", "proxy")):
        a, b = [compare(p, r, partition=part, projection=proj) for r in (clipped, p)]
        assert compare_candidates([a], [b])["decision"] == "insufficient"
    a, b = [compare(p, r) for r in (clipped, bad_wall)]
    assert compare_candidates([a], [b])["decision"] == "reject"
    assert compare_candidates([a], [compare(bad_wall, p)])["reason"] == "photo_or_alignment_changed"
    assert compare_candidates([a], [compare(p, {"silhouette": p["silhouette"]})])["lost_metrics"]


def test_depth_mask_not_bounding_box_or_occluded_object():
    tri = ((-1, 0, 0), (1, 0, 0), (-1, 0, 2))
    t2 = tuple((x, 1, z) for x, _, z in tri)
    evidence = render_label_evidence((MeshObject("near", (tri,)), MeshObject("far", (t2,))),
                                     Camera("front", (0, -5, 1), (0, 0, 1), 3),
                                     width=60, height=60)
    near = mask_from_labels(evidence, "near")
    far = mask_from_labels(evidence, "far")
    y, x = np.where(near)
    assert not far.any()
    assert near.sum() < (y.max()-y.min()+1)*(x.max()-x.min()+1)


def test_holdout_cannot_reuse_source_under_other_crop_identifier():
    p = {"silhouette": rect(5, 5, 40, 40)}
    cropped = {"silhouette": rect(6, 6, 40, 40)}
    reports = [
        compare(p, p, partition="fit", photo_source_id="photo-a"),
        compare(cropped, cropped, name="P1-crop", photo_source_id="photo-a"),
    ]
    assert compare_candidates(reports, reports)["reason"] == "photo_reused_across_partitions"


def test_roi_does_not_count_an_opening_hidden_outside_evaluated_pixels():
    p = {
        "visible": rect(0, 0, 40, 40),
        "openings": {"visible": (20, 20), "outside": (65, 50)},
        "stairs": ((25, 30), (55, 25)),
    }
    r = {"openings": {"visible": (20, 20)}, "stairs": p["stairs"]}
    m = compare(p, r)["metrics"]
    assert m["opening_positions"]["by_opening"] == {"visible": 0.}
    assert m["stair_direction"]["status"] == "unknown"
