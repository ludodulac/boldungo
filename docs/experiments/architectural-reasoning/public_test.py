"""Public facades: confirm doors, lanes and chimney solids keep their meaning."""
from copy import deepcopy
from brickhouse.vision.architectural_program import execute_program
from public_guided import jacobs, venturi, inspect_and_revise, part
from public_controls import audit


def model(program):
    return execute_program(program)["stages"][-1]["model"]


def test_revised_and_base_maintain_guided_model_rays():
    for name,p in (("jacobs",jacobs()),("venturi",venturi())):
        base=model(p)
        revised=model(inspect_and_revise(p,name))
        assert not base["rejected_openings"] and not revised["rejected_openings"]
        assert len(base["openings"])==len(revised["openings"])
        assert len(base["meshes"])<len(revised["meshes"])
        target=audit(revised,name)
        assert target["passes"]==target["total"]==4


def test_negative_control_filled_jacobs_carport():
    j=jacobs()
    j["house"]["works"][1]["components"].append(
        part("blocked-lane","wall",[-8.26,-1.7,0],[-5.29,-1.58,2.1],"carport-clear")
    )
    result=audit(model(j),"jacobs")
    assert result["checks"][0]["passed"] is False
    assert result["passes"]==3


def test_negative_control_solid_front_split_detected():
    v=venturi()
    v["house"]["works"][1]["components"].append(
        part("sealed-split","wall",[-.28,-3.50,2.16],[.28,-3.31,4.2],"front-split")
    )
    result=audit(model(v),"venturi")
    assert result["checks"][2]["passed"] is False
    assert result["passes"]==3


def test_frontal_proportions_keep_niche_and_apex_working():
    from public_guided import profile_venturi
    p=inspect_and_revise(venturi(),"venturi")
    q=profile_venturi(p)
    assert q["house"]["height"]<p["house"]["height"]
    a=model(q)
    assert not a["rejected_openings"]
    assert audit(a,"venturi")["passes"]==4
