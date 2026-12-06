from pathlib import Path
import runpy

import pytest

pytest.importorskip("cv2")
pytest.importorskip("PIL")
ROOT = Path(__file__).resolve().parents[2]


def test_real_house_priority_cycle_uses_isolated_photos_and_no_owner_measurements(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    mod=runpy.run_path(str(ROOT/"scripts/benchmark_architecture_priority.py"))
    blind=mod["blind"]
    source=tmp_path/"blind"
    out=tmp_path/"output"
    source.mkdir()
    out.mkdir()
    for name in (*blind.JSON_INPUTS,*(f"0{i}-original.jpg" for i in range(1,6))):
        (source/name).symlink_to(blind.BENCH/name)
    report=mod["run"](out,directory=source)
    assert report["owner_measurements_used"] == 0
    assert report["canonical_scene_changed"] is False
    assert report["visible_right_openings"]["00-fdb843e"] == 0
    assert report["visible_right_openings"]["01-openings"] == 2
    assert report["nominal_modeled_void"]["open_mouth"]["blocked"] == 0
    assert report["nominal_modeled_void"]["filled"]["blocked"] == 25
    assert report["decisions"]["filled_screen"]["decision"] == "reject"
    assert report["decisions"]["filled_screen"]["regressions"][0]["metric"] == "passage_clearance"
    stair=report["ranked_experiments"]["stair"]
    assert stair["fit_best_median_deg"] < stair["fit_baseline_median_deg"]
    assert len(stair["trials"]["reference"]["P5_checks"]) == 3
    assert stair["independent_proxy_agrees"] is False
    assert report["decisions"]["stair_cycle"]["decision"] == "reject"
    deck=report["ranked_experiments"]["deck"]
    assert deck["wood_deck_depth_selected"] is None
    assert deck["profiles"]["rail_only"]["slab_changed"] is False
    assert deck["profiles"]["deeper"]["slab_changed"] is True
    dimensions=report["scene_components"]["02-open-mouth"]["components"]["wood_deck"]["model_dimensions"]
    assert dimensions["width_m"] != dimensions["depth_m"]
    assert dimensions["top_above_datum_m"] is None
