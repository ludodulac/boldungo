import numpy as np
import pytest
from sam_probes import audit_masks


def test_audit_does_not_confuse_large_contaminated_mask_and_small_target():
    masks = np.ones((3, 32, 24), dtype=bool)
    masks[1:] = False
    masks[1, 7:10, 4:8] = True
    masks[2, 8, 6] = True
    report = audit_masks(masks, [(4, 7), (6, 8)], [(4, 20)])
    assert report['matching_mask_indices'] == [1]
    assert not report['largest_passes_all']


def test_audit_rejects_coordinate_convention_errors():
    with pytest.raises(ValueError, match='outside'):
        audit_masks(np.zeros((1, 30, 20), bool), [(25, 4)], [(2, 3)])


def test_empty_proposals_are_not_a_success():
    report = audit_masks(np.zeros((0, 30, 20), bool), [(2, 4)], [(2, 3)])
    assert report['passes_all'] == 0
