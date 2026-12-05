from dataclasses import replace
import json
from types import SimpleNamespace
import pytest

from brickhouse.render_inspection import Camera, MeshObject, inspect_views, render_views, scene_sha256
from brickhouse.vision.render_review import review_render_images


def wall(name, *, y=0, x=0, w=2, h=2, z=0):
    lo, right = (x, y, z), (x+w, y, z)
    top, upper_right = (x, y, z+h), (x+w, y, z+h)
    # Identical colours intentionally: visual metrics come from labels, not RGB.
    return MeshObject(name, ((lo, right, upper_right), (lo, upper_right, top)))


front = Camera("front", (1, -8, 1), (1, 0, 1), 4)
back = Camera("back", (1, 8, 1), (1, 0, 1), 4)
size = {"width": 64, "height": 64}


def test_occlusion_is_measured_for_each_camera_in_a_single_scene():
    objects = (wall("front"), wall("rear", y=2))
    views = render_views(objects, (front, back), **size)
    assert views[0].scene_sha256 == views[1].scene_sha256 == scene_sha256(reversed(objects))
    assert views[0].image_png.startswith(b"\x89PNG\r\n\x1a\n")
    assert views[0].image_sha256 == views[1].image_sha256
    assert views[0].labels_sha256 != views[1].labels_sha256
    assert [(p.projected_pixels, p.visible_pixels) for p in views[0].object_pixels] == [(1024, 1024), (1024, 0)]
    assert [(p.projected_pixels, p.visible_pixels) for p in views[1].object_pixels] == [(1024, 0), (1024, 1024)]
    assert views[0].object_pixels[0].bounds_px == (16, 16, 47, 47)
    assert views[0].object_pixels[0].depth_m == (8, 8)
    report = inspect_views(objects, (front, back), views, **size)
    assert report["render_consistent"] and not report["structural_certification"]
    assert report["photo_comparison"] == "not_performed"


def test_rejects_mixed_same_looking_scenes_and_detects_tampered_pixels():
    objects = (wall("original"),)
    (view,) = render_views(objects, (front,), **size)
    # Pixel-identical image with the same shape but different source geometry identity.
    (wrong,) = render_views((wall("another"),), (front,), **size)
    assert wrong.image_sha256 == view.image_sha256
    report = inspect_views(objects, (front,), [wrong], **size)
    assert [i["code"] for i in report["issues"]] == ["SCENE_REVISION_MISMATCH", "GEOMETRY_BUFFER_MISMATCH"]
    edited = replace(view, image_png=view.image_png[:-1] + b"\0")
    assert inspect_views(objects, (front,), [edited], **size)["issues"][0]["code"] == "RGB_RENDER_MISMATCH"


def test_angular_camera_and_gap_are_observed_with_separate_object_ids():
    objects = (wall("short", w=1.5, h=1), wall("floating", x=.25, z=1.4, w=1, h=.4))
    angled = Camera("oblique", (8, -8, 3), (1, 0, 1), 4)
    a, b = render_views(objects, (front, angled), **size)
    by_id = {i.object_id: i for i in a.object_pixels}
    assert by_id["floating"].bounds_px[3] < by_id["short"].bounds_px[1]
    assert a.image_sha256 != b.image_sha256
    assert a.scene_sha256 == b.scene_sha256


def test_a_framed_out_or_behind_camera_object_is_not_declared_absent():
    objects = (wall("base"), wall("behind", y=-9), wall("outside", x=8))
    (view,) = render_views(objects, [front], **size)
    assert inspect_views(objects, [front], [view], **size)["not_visible_in_any_view"] == ["behind", "outside"]
    assert not inspect_views(objects, [front], [], **size)["render_consistent"]
    with pytest.raises(ValueError, match="IDs"):
        render_views([wall("same"), wall("same")], [front], **size)


def test_openai_protocol_sends_pixels_and_geometric_measurements_without_claiming_pass():
    (view,) = render_views([wall("wall")], [front], **size)
    calls = []
    result = {"findings":[{"view_id":"front","object_id":"wall","observable_symptom":"Gap",
                           "geometry_question":"Does the wall reach the ground?",
                           "category":"support","confidence":"low"}],
              "unknowns":["The rear support condition is not visible."]}
    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(output_text=json.dumps(result))
    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    review = review_render_images((view,), client=client, model="test-model")
    assert review["kind"] == "hypotheses_only" and not review["structural_certification"]
    payload = calls[0]["input"][0]["content"]
    assert json.loads(payload[0]["text"])["object_pixels"][0]["visible_pixels"] == 1024
    assert payload[1]["image_url"].startswith("data:image/png;base64,")
    result["findings"][0]["view_id"] = "unknown"
    with pytest.raises(ValueError, match="unknown view"):
        review_render_images((view,), client=client, model="test-model")


def test_cli_saves_bundle_and_refuses_tampered_images(tmp_path, capsys):
    from dataclasses import asdict
    from brickhouse.render_inspection import main
    path = tmp_path / "input.json"
    path.write_text(json.dumps({
        "schema_version": "boldungo.mesh-review.v1",
        "objects": [asdict(wall("base"))],
        "cameras": [asdict(front), asdict(back)],
        **size,
    }))
    bundle = tmp_path / "render"
    args = [str(path), str(bundle)]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["view_count"] == 2
    assert main([*args, "--verify"]) == 0
    capsys.readouterr()
    (bundle / "view-01.png").write_bytes(b"tampered")
    assert main([*args, "--verify"]) == 2
    assert not json.loads(capsys.readouterr().out)["render_consistent"]
