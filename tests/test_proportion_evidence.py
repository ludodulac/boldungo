from math import nan

import pytest

from brickhouse.vision.proportion_evidence import Reference, scale_consensus


def ref(key, family, lo, hi, uncertainty=0):
    return Reference(key, family, 1, lo, hi, uncertainty)


def test_seven_windows_do_not_make_seven_families():
    refs = [ref(f"window{i}", "openings", 1, 2) for i in range(7)]
    r = scale_consensus(refs)
    assert r["status"] == "insufficient_families" and r["bounds"] is None
    r = scale_consensus([*refs, ref("step", "stair", 1.5, 2.5)])
    assert r["status"] == "overlap"
    assert r["bounds"] == (1.5, 2)


def test_never_suppress_contradictory_family():
    refs = [ref("door", "openings", 1, 2), ref("stair", "riser", 3, 5)]
    r = scale_consensus(refs)
    assert r["status"] == "disagreement" and r["centre"] is None
    assert len(r["family_bounds"]) == 2


def test_uncertainty_widens_bounds():
    a, b = ref("door", "openings", 1, 2, .10).interval()
    assert a < 1 < 2 < b


@pytest.mark.parametrize("bad", [ref("door", "openings", nan, 2),
                                  ref("door", "openings", 2, 1),
                                  ref("door", "openings", 1, 2, 1)])
def test_bad_input_rejected(bad):
    with pytest.raises(ValueError):
        scale_consensus([bad])
