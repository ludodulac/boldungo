"""No downloads required to verify overlap selection and check associations."""
import pytest

pytest.importorskip("pycolmap")
pytest.importorskip("cv2")
pytest.importorskip("scipy")

from scripts.benchmark_independent_transfer import graph_subset, select_correspondences


def test_overlap_graph_keeps_weaker_real_bridge_but_not_fake_bridge():
    edges = {(1,2):184,(2,3):142,(1,3):48,(3,4):51,
             (4,5):90,(4,6):194,(5,6):133,(6,7):12}
    kept=graph_subset(range(1,8),edges,neighbors=1)
    assert (3,4) in kept
    assert (1,3) not in kept
    assert all(7 not in e for e in kept)
    assert len(kept)==5


def test_localization_correspondences_are_unique_in_both_images_and_scene():
    x=[(1,10,.63),(1,10,.59),(1,20,.43),(3,20,.30),(4,10,.34),(2,30,.4)]
    result=select_correspondences(x)
    assert result[0]==(1,10)
    assert set(result)=={(1,10),(2,30),(3,20)}
