import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("cv2")
BASE = Path(__file__).resolve().parents[1] / "docs/experiments/whole-house"
S = importlib.util.spec_from_file_location("whole_house_compare", BASE / "compare.py")
compare = importlib.util.module_from_spec(S)
S.loader.exec_module(compare)


def test_perspective_rectification_and_invalid_outline():
    pts = [(12, 72), (99, 86), (90, 8), (9, 14)]
    assert compare.warp(pts, compare.quad_transform(pts)) == pytest.approx(compare.UNIT_QUAD, abs=1e-6)
    with pytest.raises(ValueError):
        compare.quad_transform([pts[i] for i in [0,2,1,3]])


def test_regression_guard_prevents_average_compensation():
    assert compare.experiment_decision({"door":2,"sill":10},{"door":4,"sill":1}) == "retain_descending_due_to_regression"
    assert compare.experiment_decision({"door":2,"sill":None},{"door":1,"sill":1}) == "insufficient_controls"


def test_repeated_fragment_cannot_claim_two_openings():
    c=dict(view="P1",boxes=[[25,25,55,50],[26,25,55,50]])
    patch=dict(view=1,role="window",box=[.25,.25,.55,.50],planarity=.97,plane_relative_error=.03,id="a")
    assert compare.matching_fragments(c,[patch],[0,0,100,100]) == (c["boxes"],[None,None])


def test_frozen_real_photo_inputs_produce_different_selected_modes(tmp_path):
    inputs=json.loads((BASE/"visual_readings.json").read_text())
    for k,data in inputs.items():
        stats=compare.solve(k,data,tmp_path/k)
        assert not stats["hybride"]["rejected"]
        assert (tmp_path/k/"descendante.obj").stat().st_size>100
        assert len(stats["tracks"])>=2
    assert (tmp_path/"betsy/profondeur-alternative.obj").is_file()
