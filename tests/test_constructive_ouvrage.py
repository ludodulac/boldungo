from scripts.benchmark_constructive_ouvrage import (
    _constructive_inventory, _guard_evidence, build_variants, old,
)
from brickhouse.render_inspection import scene_sha256


def test_photo_driven_benchmark_retains_l_and_separates_masonry_and_void():
    variants,pick,counts=build_variants(old.ref.validate_photos(old.ref.PHOTOS))
    assert all(pick.profile_collision_free)
    assert pick.pad_corners_over_modeled_ground==4
    assert not any(all(q.profile_collision_free) for q in counts["position_only"])
    assert pick.upper.end==variants["prior-L"].runs[-1].end
    base=variants["masonry"]
    profiles=_guard_evidence(base)
    assert max([profiles["lower_end_gap"],profiles["upper_end_gap"],*profiles["internal_seam_gaps"]])<1e-8
    for name in ("piers","masonry","filled-control"):
        expected="blocked_by_modeled_solid" if name=="filled-control" else "clear_of_listed_members"
        audit=_constructive_inventory(variants[name],repair=pick)
        assert audit["voids"][0]["state"]==expected
    for keep in ("terrain-garden","front-wall","portal-lintel","timber-deck"):
        scene=lambda v: scene_sha256(o for o in v.mesh if o.object_id==keep)
        assert scene(base)==scene(variants["prior-L"])
