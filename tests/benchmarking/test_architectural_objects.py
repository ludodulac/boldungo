"""Small regressions for witness accounting, independent from model quality."""
import pytest

pytest.importorskip("cv2")
from scripts.audit_architectural_objects import intersection_over_union, merge_runs, patch_indicators

from PIL import Image


def box(role,x=0,score=.9):
    return {"role":role,"score":score,"box_xyxy":[x,0,x+40,40]}


def test_agreement_does_not_count_duplicates_or_other_roles():
    r=merge_runs({"A0":[box("window"),box("window",1,.8),box("door")],
                  "A1":[box("window",2)],"B0":[box("window",3)],
                  "B1":[box("window",6)]})
    assert len(r)==2
    assert r[0]["role"]=="window" and r[0]["agreement"]["count"]==4
    assert r[0]["agreement"]["both_vocabularies"] and r[0]["agreement"]["both_rasters"]
    assert intersection_over_union([0,0,20,20],[30,30,50,50])==0


def test_color_heuristic_keeps_material_alternatives():
    indicators,tags=patch_indicators(Image.new("RGB",(80,80),(180,105,63)),box("deck"))
    assert indicators["warm_pixel_fraction"]==1.
    assert "timber_candidate" in tags and "brown_paint_or_stain_alternative" in tags
    assert patch_indicators(Image.new("RGB",(80,80),(180,105,63)),box("window"))[1]==[]
