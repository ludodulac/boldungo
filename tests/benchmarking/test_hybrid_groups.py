"""Small regressions distinct from the learned model experiments on real RGB."""
import numpy as np
import pytest

from brickhouse.vision.hybrid_registration import challenge_similarity, fit_similarity

pytest.importorskip("cv2")
from brickhouse.vision.hybrid_planar_link import single_plane_link


def test_crop_letterbox_uses_exact_native_pixel_centers_without_clipping():
    pytest.importorskip("torch")
    from scripts.benchmark_hybrid_groups import preprocess
    p=np.array([[101.5,202],[260,999],[511,100]])
    im=np.zeros((1200,700,3),np.uint8)
    rgb,layout=preprocess(im,252,(60,140,600,1100))
    assert rgb.shape==(252,252,3)
    coords=layout.native_to_pixel(p)
    assert np.allclose(layout.pixel_to_native(coords),p)
    assert layout.contains(coords).tolist()==[True,True,False]


def test_sim3_fit_and_reject_view_deformation():
    rng=np.random.default_rng(42)
    a=rng.uniform(-1,1,(260,3))
    b=a@np.array([[0,1,0],[-1,0,0],[0,0,1]])*1.7+[2,-3,1]
    result,t=challenge_similarity({"P4":(a[:130],b[:130]),"P5":(a[130:],b[130:])})
    assert result["status"]=="join_provisional" and t is not None
    assert np.max(np.abs(t.apply(a)-b))<1e-10
    inconsistent=b[130:].copy(); inconsistent[:,2]*=1.6
    result,t=challenge_similarity({"P4":(a[:130],b[:130]),"P5":(a[130:],inconsistent)})
    assert result["status"]=="keep_models_separate" and t is None
    assert fit_similarity(a[:9],b[:9])[0] is None


def test_planar_link_demands_other_view_and_disjoint_cells():
    rng=np.random.default_rng(33)
    a,b=rng.uniform(.05,.95,(2,180,2))
    shape=np.array([[0.,0.],[1,0],[1,1],[0,1]])
    row,H=single_plane_link({"P4":(a,a),"P5":(b,b)},shape,fit_view="P4",hold_view="P5")
    assert row["status"]=="one_plane_relative_candidate"
    assert not row["global_camera_validated"] and H is not None
    row,H=single_plane_link({"P4":(a,a),"P5":(b,b+.3)},shape,fit_view="P4",hold_view="P5")
    assert row["status"]=="plane_transfer_rejected" and H is None
    row,H=single_plane_link({"P4":(a,a),"P5":(b[:2],b[:2])},shape,fit_view="P4",hold_view="P5")
    assert row["status"]=="insufficient_cross_view_support" and H is None


def test_fusion_preserves_parallel_depth_conflicts_and_no_hole_filling():
    from brickhouse.vision.hybrid_plane_assembly import assemble_patches
    from brickhouse.vision.hybrid_registration import Similarity

    def patch(name,x0,x1,z):
        return {"id":name,"role":"wall_candidate","region":"subject",
                "status":"supported_relative_plane","reserve_views":2,"normal":[0,0,1],
                "vertices":[[x0,0,z],[x1,0,z],[x1,1,z],[x0,1,z]]}
    h={ "local_span_units":2.,"surfaces":[patch("ref",0,1,0.)]}
    w={ "surfaces":[patch("near",.2,.9,.01),patch("elsewhere",.1,.8,.2),patch("extra",1.01,1.3,0.)]}
    r=assemble_patches(h,w,Similarity(np.eye(3),1.,np.zeros(3)),primary_id="h",secondary_id="w")
    assert [s["id"] for s in r["surfaces"]]==["h:ref","w:extra"]
    assert [s["decision"] for s in r["assembly_decisions"]]==[
        "same_support_keep_primary","parallel_overlap_keep_as_alternative","keep_as_bounded_complement"]
    assert all(0<=v.get("projected_overlap",0)<=1 for v in r["assembly_decisions"])
    assert not r["metric_validated"]


def test_each_factorial_arm_writes_one_scratch_result(tmp_path):
    pytest.importorskip("torch")
    from scripts.benchmark_hybrid_groups import infer_matrix
    imgs=[np.zeros((140,180,3),np.uint8)]*5
    def fake(frames):
        return {"depth":np.zeros((len(frames),252,252),np.float32)}
    infer_matrix(imgs,fake,crops=None,edges=(252,),groups=((2,3),(2,4)),out=tmp_path)
    assert sorted(p.name for p in tmp_path.glob("*.npz"))==["p34-252-full.npz","p35-252-full.npz"]
