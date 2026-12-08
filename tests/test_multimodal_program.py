import json
import pytest
from brickhouse.vision.architectural_program import execute_program
from brickhouse.vision.multimodal_program import decode, normalize


def test_typed_suggestion_compiles_without_confirming_hidden_faces_or_ground_fill():
    row={"obs":[{"v":1,"k":"facade","n":"Two windows under a low eave."},
                {"v":2,"k":"support","n":"Posts leave a visible gap."}],
         "plan":{"d":.7,"h":.4,"roof":"flat","axis":"unknown","rise":0,"front":1,
                 "openings":[["south","window",.45,.3,.2,.3],["north","door",.5,.1,.2,.5]],
                 "works":[["east","canopy",.5,.6,.35,2]]}}
    program,warnings=normalize(decode(json.dumps(row)))
    answer=execute_program(program)
    model=answer["stages"][-1]["model"]
    assert len(model["openings"])==1
    assert len(answer["stages"])==6
    assert any("registered side" in x for x in warnings)
    assert len(program["house"]["works"][0]["components"])==4
    assert not any(m["id"].endswith("-space") for m in model["meshes"])


@pytest.mark.parametrize("value", ['{"x":0,"x":1}', '{"x":NaN}', '[{"x":3}]', 'sure {"x":1}'])
def test_untrusted_format_fails_without_inventing_a_model(value):
    with pytest.raises(ValueError):
        decode(value)


def test_missing_roof_is_not_relabelled_as_an_automatic_solution():
    with pytest.raises(ValueError,match="unresolved roof"):
        normalize({"plan":{"roof":"unknown"}})
