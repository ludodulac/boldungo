from scripts.benchmark_masonry_assembly import make_scene, mesh_audit, portal_poses
from brickhouse.independent_ouvrage import OuvrageSpec


def test_apron_and_recess_preserve_expected_visibility_vs_filled():
    case=OuvrageSpec(opening_height=1.62,guard_profile="raked",show_ground=False)
    camera=portal_poses(5,1.62,mode="all_corners")[0].camera
    open_mesh,_,open_report=make_scene(case)
    recess,_,recess_report=make_scene(case,back="recess")
    filled,_,filled_report=make_scene(case,back="blocked")
    assert open_report["shell"]["edge_closed_manifold"]
    assert open_report["passage"]["under_cover_open_in_model"]
    assert 0<recess_report["passage"]["first_transverse_obstruction_y"]<case.cover_depth
    assert filled_report["passage"]["first_transverse_obstruction_y"]==0
    early=lambda mesh:mesh_audit(mesh,5,camera,case.cover_depth,factor=4)["aperture_foreground_clip"]
    assert early(open_mesh)<early(filled)
    assert abs(early(open_mesh)-early(recess))<.015


def test_context_contact_distinguishes_gap_from_proof():
    spec=OuvrageSpec(show_ground=False)
    _,_,touch=make_scene(spec)
    _,_,far=make_scene(spec,lateral_gap=.13)
    assert touch["modeled_seams"]["notional_landward_interface"]["state"]=="joined_in_hypothesis_only"
    assert far["modeled_seams"]["notional_landward_interface"]["state"]=="separate_in_model"
    assert touch["modeled_seams"]["pot_abuts_wall"]["state"]=="foreground_not_architecture"
