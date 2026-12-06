import pytest

from brickhouse.vision.functional_junctions import JunctionHint,corroborate_junctions
from brickhouse.vision.line_junction_proposals import junction_graph
from brickhouse.vision.structural_landmarks import StructuralObservation
from scripts.benchmark_functional_junctions import experiment


def test_crossing_without_visible_endpoint_is_not_a_junction():
    assert not junction_graph([[[3,40],[100,40]],[[40,2],[40,100]]])
    graph=junction_graph([[[3,40],[100,40]],[[40,41],[40,100]]])
    assert graph[0]["point"]==[40,40] and graph[0]["support"][0]["segments"]==[0,1]


def test_visual_constraint_and_semantic_anchors_both_matter():
    segments=[[[20,30],[50,30]],[[50,30],[50,74]]]
    photos={i:{"size":[100,100],"graph":junction_graph(segments),"segments":segments} for i in (1,2)}
    obs=lambda i: StructuralObservation(id=str(i),photo_index=i,family="roof",function="weather_cover",
         part="junction",host="main",plane="west",relations={"ends":"left-corner","over":"west-facade"},
         point={"x":.50,"y":.30})
    hints=[JunctionHint(obs(i),"eave_turn") for i in photos]
    r=corroborate_junctions(photos,hints)
    assert len(r["matches"])==1 and not r["geometry_authorization"]
    retained=corroborate_junctions(photos,[hints[0],JunctionHint(obs(2),"gable_peak")])
    assert len(retained["observations"])==1 and not retained["matches"]


def test_five_real_photos_support_two_hypotheses_but_not_new_roof_pitch():
    pytest.importorskip("cv2")
    result=experiment()
    assert len(result["views"])==5 and len(result["found"])==9
    assert {m["id"] for m in result["cross_view_matches"]}=={
        "4:gutter-end|5:gutter-end","4:window-head-1|5:window-head-1","4:window-head-0|5:window-head-0"}
    assert any(r["status"]=="pixel_supported_by_common_lintel" for r in result["inspection"])
    assert result["pitch"]["status"]=="rejected_disagreement" and result["pitch"]["preserved_deg"]==17
    assert result["pitch"]["disagreement_deg"]>8
    assert result["pose_status"]=="not_calibrated"
