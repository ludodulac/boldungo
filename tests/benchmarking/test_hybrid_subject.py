import numpy as np
import pytest

pytest.importorskip("cv2")
from brickhouse.vision.hybrid_subject import estimate_subject, load_local_ade20k


def test_pretrained_labels_keep_terrain_and_architectural_attachments():
    rgb=np.zeros((200,150,3),np.uint8)
    labels=np.full((200,150),2,np.uint8)
    labels[32:112,37:112]=1
    labels[57:76,67:84]=8
    labels[106:125,47:64]=53
    labels[125:]=6
    p=estimate_subject(rgb,semantic_labels=labels)
    assert p.status=="semantic_candidate"
    assert p.subject_mask[64,72]
    assert p.subject_mask[113,57]
    assert not p.subject_mask[150,75]
    assert p.context_mask[150,75] and p.ground_context_mask[150,75]
    assert p.sky_mask[12,75]
    x0,y0,x1,y1=p.crop_xyxy
    assert y1>125 and (x1-x0)*(y1-y0)<150*200
    assert np.all(p.subject_mask[y0:y1,x0:x1].sum()==p.subject_mask.sum())
    assert not np.any(p.context_mask&p.subject_mask)
    assert np.all(p.subject_mask|p.context_mask|p.sky_mask)
    with pytest.raises(ValueError):
        p.subject_mask[0,0]=True


def test_neighbor_subject_ambiguity_retains_whole_original_frame():
    image=np.zeros((196,240,3),np.uint8)
    labels=np.full(image.shape[:2],2,np.uint8)
    labels[48:142,10:95]=1
    labels[48:142,145:230]=1
    p=estimate_subject(image,semantic_labels=labels)
    assert p.status=="uncertain_full_frame"
    assert p.crop_xyxy==(0,0,240,196)


def test_fallback_has_no_crop_without_visual_support():
    image=np.full((80,120,3),127,np.uint8)
    p=estimate_subject(image)
    assert p.crop_xyxy==(0,0,120,80)
    assert not p.subject_mask.any()
    np.testing.assert_array_equal(image,127)


def test_invalid_inputs_are_explicit(tmp_path):
    with pytest.raises(ValueError):
        estimate_subject(np.zeros((10,20,3), np.uint8))
    with pytest.raises(ValueError):
        estimate_subject(np.zeros((100,100,3), np.uint8),
                        semantic_labels=np.zeros((99,100),np.uint8))
    with pytest.raises(FileNotFoundError):
        load_local_ade20k(tmp_path)


def test_structural_hint_preserves_original_and_invertible_crop():
    image=np.full((240,160,3),(100,163,211),dtype=np.uint8)
    image[190:]=(125,117,112)
    image[73:191,37:128]=(184,172,140)
    image[101:128,50:73]=(59,49,39)
    image[101:128,89:113]=(59,49,39)
    image[145:190,68:93]=(59,49,39)
    orig=image.copy()
    p=estimate_subject(image)
    assert p.subject_mask[110,65]
    assert p.ground_context_mask[222,70]
    assert p.sky_mask[10,100]
    x0,y0,x1,y1=p.crop_xyxy
    assert np.count_nonzero(p.subject_mask)==np.count_nonzero(p.subject_mask[y0:y1,x0:x1])
    np.testing.assert_array_equal(image,orig)


def test_tighter_crop_is_an_optional_proposal_with_ground_floor():
    rgb=np.zeros((400,240,3),np.uint8)
    labels=np.full((400,240),2,np.uint8)
    labels[126:242,41:199]=25
    labels[242:]=6
    p=estimate_subject(rgb,semantic_labels=labels)
    x0,y0,x1,y1=p.focus_crop_xyxy
    assert (x1-x0)*(y1-y0)<rgb.shape[0]*rgb.shape[1]
    roi=np.s_[y0:y1,x0:x1]
    assert p.subject_mask[roi].sum()>=.93*p.subject_mask.sum()
    assert p.ground_context_mask[roi].sum()>=.36*p.ground_context_mask.sum()
