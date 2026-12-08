"""Audit the recorded local experiment; generic engine tests live in tests/."""
from pathlib import Path
import json

REC=json.loads(Path(__file__).with_name("results.json").read_text())


def test_same_lateral_contract_blocks_void_regression():
    rows=REC["variants"]
    assert rows["l-side"]["rays_clear"]==12
    assert rows["u-side"]["rays_clear"]==8
    assert REC["reject_u"]["critical_vetoes"]==["voids"]
    assert REC["reject_u"]["total_score"] is None


def test_final_relative_geometry_does_not_certify_real_void_or_scale():
    final=REC["variants"]["l-final"]
    assert final["approach_clear"]==final["approach_total"]==9
    assert final["geometry_only"]["stair"]=="compatible_model_checks_only"
    assert final["geometry_only"]["deck"]=="compatible_model_checks_only"
    assert final["geometry_only"]["bay_void"]=="clear_sample_in_model"
    assert final["geometry_only"]["exit_verified"] is False
    assert final["proportion_screen"]["assign_metric_scale"] is False


def test_automatic_reports_neither_confirmed_building_identity_nor_pose():
    assert len(REC["automatic_cues"])==5
    assert all(v["segments"]>0 for v in REC["automatic_cues"])
    assert all("camera" not in v and "architecture" not in v for v in REC["automatic_cues"])
