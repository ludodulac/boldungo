import pytest

from brickhouse.relative_architecture import ProportionCue, compare_inspections, inspect_proportions


def test_silhouette_defect_ranks_above_material_proxy_and_hidden_never_scores():
    cues=[
        ProportionCue("shell","wall","silhouette",.9,1.04),
        ProportionCue("colour","wall","material",.7,.74,status="proxy"),
        ProportionCue("back","stairs","proportion",.8,1.0,status="occluded"),
    ]
    r=inspect_proportions(cues,{"shell":.7,"colour":.3,"back":1.8})
    assert r["ranked_defects"]==["shell","colour"]
    assert r["unresolved"]==["back"]
    assert r["readings"]["back"]["loss"] is None


def test_censored_observation_and_tolerance_do_not_create_exact_width():
    cues=[ProportionCue("width","terrace","depth",.4)]
    assert inspect_proportions(cues,{"width":.385})["ranked_defects"]==[]
    assert inspect_proportions(cues,{"width":1.5})["ranked_defects"]==[]
    assert inspect_proportions(cues,{"width":.37})["ranked_defects"]==["width"]


def test_one_veto_cannot_be_compensated_even_within_the_same_component():
    cues=[ProportionCue("run","stairs","proportion",.95,1.05),
          ProportionCue("joint","stairs","continuity",0.,.01),
          ProportionCue("sil","house","silhouette",.85,.99)]
    a=inspect_proportions(cues,{"run":1.4,"joint":.0,"sil":.6})
    b=inspect_proportions(cues,{"run":1.0,"joint":.10,"sil":.9})
    r=compare_inspections(a,b)
    assert r["improved"]==["run","sil"]
    assert r["observed_vetoes"]==["joint"]
    assert r["state"]=="rejected_observed_regression"
    assert not r["validates_entire_building"]


def test_regression_cannot_be_masked_by_removing_prediction_or_reweighting():
    cue=ProportionCue("joint","parapet","continuity",0.,.01)
    a=inspect_proportions([cue],{"joint":.0})
    b=inspect_proportions([cue],{})
    assert compare_inspections(a,b)["observed_vetoes"]==["joint"]
    c=inspect_proportions([ProportionCue("joint","parapet","continuity",0.,.04)],{"joint":.01})
    with pytest.raises(ValueError,match="frozen"):
        compare_inspections(a,c)


def test_proxy_only_gain_never_promotes_or_validates_a_model():
    cue=ProportionCue("depth","terrain","terrain",.25,.25,status="proxy")
    a=inspect_proportions([cue],{"depth":.4})
    b=inspect_proportions([cue],{"depth":.25})
    assert compare_inspections(a,b)["state"]=="proxy_improvement_only"
    assert compare_inspections(b,a)["proxy_holds"]==["depth"]
    assert b["readings"]["depth"]["state"]=="compatible_proxy_only"


def test_invalid_interval_or_duplicate_id_is_rejected():
    with pytest.raises(ValueError,match="Inverted"):
        inspect_proportions([ProportionCue("x","wall","silhouette",1.,.5)],{})
    cue=ProportionCue("x","wall","silhouette",.5,.9)
    with pytest.raises(ValueError,match="Duplicate"):
        inspect_proportions([cue,cue],{})
