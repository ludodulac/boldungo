"""Portable checks of the local PyCOLMAP audit, without heavy optional deps."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "audit_independent_sfm.py"
spec = spec_from_file_location("audit_independent_sfm", SCRIPT)
audit = module_from_spec(spec)
spec.loader.exec_module(audit)


def test_connected_components_keep_isolated_photos_and_are_not_metric_pose():
    assert audit.connected_components(range(1,6), [(4,5),(2,3)]) == [[2,3],[4,5],[1]]
    assert audit.connected_components(range(1,6), [(2,3),(3,4),(4,5)]) == [[2,3,4,5],[1]]
    assert audit.connected_components(range(1,6), []) == [[1],[2],[3],[4],[5]]


def test_repeated_originals_cannot_provide_independent_data(tmp_path):
    photos = [tmp_path/f"{i}.jpg" for i in range(3)]
    for p in photos:
        p.write_bytes(b"same contents twice")
    with pytest.raises(ValueError,match="Duplicate photo bytes"):
        audit.run(photos)
    with pytest.raises(ValueError,match="distinct photographs"):
        audit.run([photos[0],photos[0],photos[1]])
