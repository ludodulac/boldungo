import numpy as np
from brickhouse.render_inspection import MeshObject, scene_sha256
from scripts import benchmark_hybrid_massing as hybrid
from scripts import benchmark_independent_house as ref


def test_upper_envelope_splits_crossings_and_keeps_unrelated_objects():
    wall=MeshObject("street-wall", (((0.,0.,0.),(1.,0.,0.),(1.,0.,3.)),),(1,2,3))
    stair=MeshObject("stair-upper",wall.triangles,(1,2,3))
    compressed,untouched=hybrid.upper_envelope((wall,stair),hinge=1.,old_eave=2.,old_ridge=3.,eave=1.5,ridge=2.5)
    assert untouched is stair
    for tri in compressed.triangles:
        lo,hi=np.asarray(tri)[:,2][[np.argmin(np.asarray(tri)[:,2]),np.argmax(np.asarray(tri)[:,2])]]
        assert not lo < 1. < hi
        assert not lo < 1.5 < hi
    assert (1.,0.,2.5) in {p for tri in compressed.triangles for p in tri}
    assert (0.,0.,0.) in {p for tri in compressed.triangles for p in tri}


def test_only_photo_proposal_preserves_depth_and_annex():
    base,height,with_context,g=hybrid.proposals(ref.validate_photos(ref.PHOTOS))
    unchanged=lambda mesh: tuple(o for o in mesh if not o.object_id.startswith((*hybrid.BODY,"terrain")))
    assert scene_sha256(unchanged(base))==scene_sha256(unchanged(with_context))
    assert {o.object_id for o in with_context} - {o.object_id for o in height}=={
        "terrain-street-curb","terrain-street-asphalt-witness"}
    assert g["front_height_interval_width_units"][0]<g["prior_eave_width_units"]<g["front_height_interval_width_units"][1]
    assert g["prior_eave_width_units"]>g["proposed_eave_width_units"]>g["protected_z_at_annex_width_units"]
    assert hybrid.learned.probe_access(base,g["arrival"])==hybrid.learned.probe_access(height,g["arrival"])
