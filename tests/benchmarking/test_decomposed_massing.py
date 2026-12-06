"""Case-level guards for finite relief and roof cuts."""
from scripts import benchmark_decomposed_massing as decomp
from scripts import benchmark_independent_house as ref
from scripts import benchmark_learned_architecture as learned
from brickhouse.render_inspection import scene_sha256


def test_aperture_recesses_and_annex_untouched_by_reliefs():
    meshes,geo,ridges=decomp.build(ref.validate_photos(ref.PHOTOS))
    before={o.object_id:o for o in meshes["baseline"]}
    after={o.object_id:o for o in meshes["relief"]}
    unchanged=tuple(o for name,o in after.items() if not name.startswith("decomp-"))
    assert scene_sha256(unchanged)==scene_sha256(before.values())
    assert any("frame" in n for n in after)
    assert any("plinth" in n for n in after)
    assert any("lattice" in n for n in after)
    assert .40 < ridges[0] < ridges[1] < .60
    assert learned.probe_access(meshes["relief"],geo["arrival"])["blocked"]==0


def test_longitudinal_hypothesis_preserves_nominal_open_access_check():
    meshes,geo,_=decomp.build(ref.validate_photos(ref.PHOTOS))
    f=geo["hypothesis_longitudinal_factor"]
    assert .8<f<.99
    x,y,z=geo["arrival"]
    assert learned.probe_access(meshes["length"],(x,y*f,z))["blocked"]==0
    assert scene_sha256(meshes["relief"])!=scene_sha256(meshes["length"])
