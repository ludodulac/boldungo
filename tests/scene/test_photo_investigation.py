import json
from pathlib import Path
import shutil

import numpy as np
import pytest

from brickhouse.scene.photo_investigation import CUE_GATES,Interval,rectangle_aspect,next_reference_search
from scripts.benchmark_blind_house import BENCH,JSON_INPUTS,build,score,read_blind


def test_aspect_recovers_rectangular_ratio_and_rejects_nonorthogonal_quad():
    rect=[(20,40),(220,40),(220,140),(20,140)]
    val,info=rectangle_aspect(rect,(320,300),(200,300,800),corner_px=1.)
    assert val.center==pytest.approx(2)
    assert val.low < 2 < val.high
    assert info["max_nonorthogonality_cosine"]<.1
    shear=[(20,40),(220,40),(280,140),(80,140)]
    assert rectangle_aspect(shear,(320,300),(200,300,800))[0] is None
    with pytest.raises(ValueError):
        Interval(2,1,3)


def test_pole_needs_metric_depth_and_grade_matches_not_just_nominal_type():
    gate=next(q for q in CUE_GATES if q.family=="utility_pole")
    partial=gate.check({"support_type":True,"height_above_grade_or_certified_mark":True})
    assert not partial["eligible_for_scale"]
    assert partial["missing"]==("metric_depth_relation",)
    tasks=next_reference_search([partial],country_context="FR")
    assert len(tasks)==1 and tasks[0]["family"]=="utility_pole"
    assert "France" not in tasks[0]["query_terms"]
    assert gate.check(dict.fromkeys(gate.requirements,True))["eligible_for_scale"]


def test_blind_directory_without_model_or_owner_file_and_assisted_isolated(tmp_path):
    for name in (*JSON_INPUTS,*(f"{i:02d}-original.jpg" for i in range(1,6))):
        shutil.copyfile(BENCH/name,tmp_path/name)
    report=build(tmp_path)
    assert report["owner_measurements_used"]==0 and not report["survey_promoted"]
    assert report["revised_width"]["center"]>report["cycles"]["initial"]["wall"]["width"]
    assert len(report["photo_sha256"])==5
    assert len(report["cycles"]["whole"]["views"])==4
    assert report["visible_detail_loop"]["initial_missing"]==["wood_brace_visible","wood_rail_visible"]
    assert report["visible_detail_loop"]["remaining_missing"]==[]
    immutable=json.dumps(report,sort_keys=True).encode()
    a=score(immutable,9.3)
    b=score(immutable,11.4)
    assert a["blind_report_sha256"]==b["blind_report_sha256"]
    assert a["blind_error_m"]["after"]<a["blind_error_m"]["before"]
    assert not a["revised_interval_covers_width"]
    assert a["assisted"]["wall"]["depth"]==b["assisted"]["wall"]["depth"]
    assert a["assisted"]["wall"]["width"]==9.3
    assert b["assisted"]["wall"]["width"]==11.4
    manifest=json.loads((tmp_path/"manifest.json").read_text())
    manifest["known_front_width_m"]=9.3
    (tmp_path/"manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="known measurements"):
        read_blind(tmp_path)
