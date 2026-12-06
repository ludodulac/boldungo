"""Fresh candidates build in an isolated photo-only directory."""
import json
from pathlib import Path
import runpy

import pytest

pytest.importorskip("cv2")
pytest.importorskip("PIL")
ROOT=Path(__file__).resolve().parents[2]


def test_fresh_constructor_cannot_read_the_legacy_comparator(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    script=runpy.run_path(str(ROOT/"scripts/benchmark_independent_house.py"))
    def legacy_bomb():
        raise AssertionError("Independent hypothesis construction touched the legacy comparator")
    monkeypatch.setitem(script["freeze"].__globals__,"legacy_comparator",legacy_bomb)
    originals=tmp_path/"originals"
    out=tmp_path/"out"
    originals.mkdir()
    out.mkdir()
    for i in range(1,6):
        name=f"{i:02d}-original.jpg"
        (originals/name).symlink_to(script["PHOTOS"]/name)
    report=script["freeze"](out,originals)
    frozen=json.loads((out/"frozen-fresh.json").read_text())
    meshes=script["frozen_meshsets"](frozen)
    assert frozen["legacy_mesh_used"] is False
    assert frozen["owner_dimensions_used"] == 0
    assert len(meshes) == 7
    assert len({x["sha"] for x in report["candidates"].values()}) == len(meshes)
    assert "ancien" not in meshes
    assert frozen["methods"]["hybrid"]["metric_geometry"] is False
    assert any(f["status"]=="contradiction" for f in frozen["arbitration"]["findings"])
    arrival=frozen["methods"]["constructive"]["geometry"]["stair"]["flight_points"][-1]
    audit=script["component_audit"](meshes["constructive"],arrival)
    assert audit["relations"]["arrival_center_to_landing"]["status"] == "coincident_at_samples"
    assert audit["relations"]["arrival_outer_edges_to_landing"]["status"] == "mismatch_at_samples"
    assert audit["unit"]==frozen["coordinate_system"]
    assert audit["components"]["slab"]["model_dimensions"]["top_above_datum_front_width_units"] is None
