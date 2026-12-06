import numpy as np
import pytest

cv=pytest.importorskip("cv2")
from brickhouse.vision.architectural_image_cues import part_cues, repeated_aperture_candidates, view_cues


def test_aperture_grid_stays_candidate_in_a_known_host_frame():
    canvas=np.full((640,640,3),220,np.uint8)
    for x in (132,405):
        for y in (144,369):
            canvas[y:y+104,x:x+94]=40
    output=repeated_aperture_candidates(canvas,[[8,8],[632,8],[632,632],[8,632]])
    assert output["status"]=="repeat_proposal_consistent"
    assert len(output["boxes_in_review_frame"])==4
    empty=np.full_like(canvas,220)
    assert repeated_aperture_candidates(empty,[[8,8],[632,8],[632,632],[8,632]])["boxes_in_review_frame"]==[]


def test_color_and_shadow_evidence_is_not_a_material_or_distance():
    image=np.full((128,128,3),225,np.uint8)
    image[28:99,38:93]=100
    out=part_cues(image,(12,10,110,110),depth=np.tile(np.linspace(0,1,128),(128,1)))
    assert out["chromatic_edge_fraction"]==0
    assert out["luminance_only_edge_fraction"]==1
    assert 0<out["relative_inverse_depth_rank"]<1
    assert "material" not in out
    assert len(view_cues(image)["directions"])==2


def test_2d_support_link_does_not_confirm_attachment_or_assign_building():
    from scripts.benchmark_architectural_decomposition import build_view,supported_region_cut
    from brickhouse.vision.architectural_decomposition import decompose
    rgb=np.full((640,640,3),170,np.uint8)
    raw=[{"role":"wall","box_xyxy":[20,20,600,550],"score":.7},
        {"role":"window","box_xyxy":[80,90,200,220],"score":.6},
        {"role":"door","box_xyxy":[85,98,198,219],"score":.3},
        {"role":"deck","box_xyxy":[260,300,510,340],"score":.5},
        {"role":"post","box_xyxy":[330,339,364,480],"score":.5}]
    good={"posthoc_reviewed_seams":[{"baseline_reviewed_share":.53,
          "alternative_upper_cuts":{"right":{"reviewed_share":.65,"reviewed_baseline_support_retained":.96}}}]}
    assert supported_region_cut(good)[1]=="right"
    _,updated,edges,_,_,cut=build_view(rgb,"P1",raw,None,None,good)
    assert cut
    graph=decompose(updated,edges)
    assert any(v["kind"]=="opens_in" for v in graph["audit"])
    assert any(v["kind"]=="supported_by" for v in graph["audit"])
    assert {"separate_building","possible_identity"}<=set(v["kind"] for v in graph["audit"])
    assert not any(v["physical_attachment_validated"] for v in graph["audit"])
    assert all(v["owner_hypothesis"] is None for v in graph["parts"].values())


def test_real_shape_loop_does_not_promote_shorter_shell_or_uncertain_peak():
    import json
    from pathlib import Path
    from scripts.benchmark_architectural_decomposition import compare_iterations
    path=Path(__file__).resolve().parents[1]/"docs/experiments/decomposed-massing/decomposed-massing.json"
    r=compare_iterations(json.loads(path.read_text()))["results"]
    assert r["relief"]["status"]=="visible_candidate_only"
    assert r["rake"]["status"]=="retain_as_unconfirmed_alternative"
    assert r["length"]["status"]=="rejected_keep_for_audit"
    assert not any(v["canonical_replacement_authorized"] for v in r.values())


def test_material_winner_requires_prompt_crop_stability_and_is_not_certification():
    from scripts.audit_architectural_materials import LABELS,summarize
    out=np.zeros((4,len(LABELS)))
    out[:,0]=2
    assert summarize(out)["stable_top_across_four_trials"]=="bois"
    out[2,1]=3
    r=summarize(out)
    assert r["stable_top_across_four_trials"] is None
    assert not r["material_certified"]


def test_nested_leaves_are_not_two_independent_door_positions():
    from scripts.benchmark_architectural_decomposition import collapse
    rows=[{"role":"door","score":.9,"box_xyxy":[20,0,45,100]},
          {"role":"door","score":.8,"box_xyxy":[20,0,90,100]},
          {"role":"door","score":.7,"box_xyxy":[58,0,89,100]},
          {"role":"door","score":.6,"box_xyxy":[120,0,160,100]}]
    kept=collapse(rows)
    assert [r["box"] for r in kept]==[(20.,0.,90.,100.),(120.,0.,160.,100.)]
