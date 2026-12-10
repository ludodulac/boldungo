import numpy as np
from portrait_graph import hypotheses


def test_abstain_without_accent_pair_mouth_support():
    roles=np.full((24,32),"matiere-claire-chaude",dtype="U25")
    assert hypotheses({"roles":roles,"accent_candidates":[]})["status"].startswith("abstain")
    two=[dict(cell=[10,10]),dict(cell=[17,10])]
    assert hypotheses({"roles":roles,"accent_candidates":two})["status"].startswith("abstain")
    roles[15:17,11:18]="incrustations-claires"
    roles[10,10]=roles[10,17]="accent-sombre"
    p=hypotheses({"roles":roles,"accent_candidates":two})
    names={x["name"]:x for x in p["regions"]}
    assert names["sourire_pale"]["n"]==14
    assert names["nez_emplacement_possible"]["status"]=="unknown"
    assert p["motor_scope"].startswith("diagnostic only")
