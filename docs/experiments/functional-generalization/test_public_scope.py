from pathlib import Path


def test_nearly_equal_buildings_are_not_the_target_or_walls_to_fill(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent))
    from public_scope import demote
    row={"view":1,"width":200,"height":100,"candidates":[
        {"role":"building","score":.66,"box_xyxy":[20,0,100,60]},
        {"role":"building","score":.65,"box_xyxy":[117,0,187,94]}]}
    p={"id":"window","view":1,"box":[.2,.1,.4,.4],"vertices":[[0,0,0]]}
    context={**p,"id":"guard","box":[0.,.70,.47,1.]}
    missing={**p,"view":2}
    result=demote({"views":[row]},[p,context,missing])
    assert [r["membership_evidence"] for r in result] == [
        "ambiguous_building_membership","outside_building_proposals","unassigned"]
    assert result[0]["vertices"] == p["vertices"]
    assert demote({"views":[{**row,"candidates":row["candidates"][:1]}]},[p])[0]["membership_evidence"] == "inside_single_building_proposal"
