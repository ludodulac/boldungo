"""Integration: reproduce photographic checks without a reference measurement file."""
from pathlib import Path
import runpy

import pytest

pytest.importorskip("cv2")
pytest.importorskip("PIL")
ROOT = Path(__file__).resolve().parents[2]


def test_five_photo_blind_cycle_in_isolation(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    script = runpy.run_path(str(ROOT/"scripts/benchmark_recursive_house.py"))
    blind = script["blind"]
    isolated = tmp_path/"input"
    isolated.mkdir()
    out = tmp_path/"output"
    out.mkdir()
    for name in (*blind.JSON_INPUTS, *(f"0{i}-original.jpg" for i in range(1,6))):
        (isolated/name).symlink_to(blind.BENCH/name)
    report = script["run"](out, directory=isolated)
    assert report["owner_measurements_used"] == 0
    assert report["scale"]["fusion"]["eligible_group_count"] == 1
    assert report["visual"]["gate"]["decision"] == "insufficient"
    assert report["visual"]["holdout"]["projection"] == "unknown"
    assert report["canonical_scene_changed"] is False
    visual = report["visual"]
    winner = visual["preferred_fit_only"]
    assert winner != "initial"
    assert visual["median_terrace_loss"][winner] < visual["median_terrace_loss"]["initial"]
    assert visual["fit"]["small_test"][1]["metrics"]["terrace_coverage"]["flag"] == "too_small"
    assert report["whole_views"]["02-parapet-variant"]["visible_parapets_by_view"]["terrasse"] == 2
    assert len({v["scene_sha256"] for v in report["whole_views"].values()}) == 3
