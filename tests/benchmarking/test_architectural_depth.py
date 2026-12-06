import numpy as np
from scripts.audit_architectural_depth import depth_repeatability, seam_hypotheses


def test_relative_repeatability_accepts_positive_affine_depth():
    z=np.arange(128,dtype=np.float32).reshape(8,16)
    row=depth_repeatability(z,z*3+91,np.ones_like(z,dtype=bool))
    assert row["correlation"]==1.0 and row["median_abs_delta"]==0


def test_long_depth_edge_is_not_a_confirmed_boundary_between_buildings():
    rgb=np.zeros((180,180,3),dtype=np.uint8)
    rgb[:,90:]=230
    labels=np.ones((180,180),dtype=np.uint8)
    depth=rgb[:,:,0].astype(np.float32)
    rows,regions=seam_hypotheses(rgb,labels,depth,depth)
    assert rows and rows[0]["ownership"]=="unknown"
    assert regions.max()==1
    assert "return of the same building" in rows[0]["alternatives"]


def test_disagreement_between_depth_passes_rejects_color_edge():
    rgb=np.zeros((180,180,3),dtype=np.uint8)
    rgb[:,90:]=230
    labels=np.ones((180,180),dtype=np.uint8)
    depth=rgb[:,:,0].astype(np.float32)
    rows,_=seam_hypotheses(rgb,labels,depth,-depth)
    assert not rows
