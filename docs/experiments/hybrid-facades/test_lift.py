import numpy as np
import pytest

from lift import relative_lintel_observation, similarity


def test_similarity_recovers_scale_translation_without_reflection():
    xyz=np.array([(0,0,0),(0,0,5),(2,0,0),(3,0,4)])
    target=2*xyz[:,[2,1,0]]*[-1,1,1]+[2,3,4]
    s,R,t=similarity(xyz,target)
    assert np.linalg.det(R)==pytest.approx(1)
    assert s==pytest.approx(2)
    assert np.allclose(s*xyz@R+t,target)
    with pytest.raises(ValueError):
        similarity(xyz[:2],target[:2])


def test_local_lintel_ratio_disagrees_or_abstains_without_metric_claim():
    p={k:{"xyz":v} for k,v in {
        "head-left":[0,0,1.8],"head-right":[0,1.5,1.8],"a-eave":[0,0,5],
        "b-eave":[3,0,5],"right-jamb":[0,0,.4],"parapet-corner":[0,0,2.4],
    }.items()}
    report=relative_lintel_observation([p,p])
    assert report["ratio_proposal"]==pytest.approx(.75)
    assert not report["metric"] and not report["independent_sensor"]
    broken={**p,"head-right":{"xyz":[0,3.8,1.8]}}
    assert relative_lintel_observation([p,broken])["ratio_proposal"] is None
