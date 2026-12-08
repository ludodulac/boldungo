"""Public observer-answer replay through the actual generic questionnaire."""
import json
from pathlib import Path
import sys
from brickhouse.vision.architectural_questions import apply_answers, rank_questions

DATA={
    "entry": {
        "part":"portico-approach",
        "label":"Approche entre les colonnes",
        "prompt":"Entre les colonnes et la porte, y a-t-il un mur ou un espace libre ?",
        "view":"entry-0007","bbox":[.44,.50,.66,.88],
        "open":"Espace libre jusqu’à la porte au fond.",
        "closed":"Un mur ferme l’espace au niveau des colonnes.",
        "review":[0,7],
    },
    "herz": {
        "part":"central-porch",
        "label":"Porche central derrière l’arc",
        "prompt":"La porte est-elle au bord de la façade ou au fond du porche ?",
        "view":"herz-0006","bbox":[.29,.21,.65,.79],
        "open":"La porte est au fond ; le porche est libre jusque-là.",
        "closed":"Un remplissage ou une porte ferme la bouche au premier plan.",
        "review":[2,6],
    },
}

def fixture(key):
    d=DATA[key]
    p=d["part"]
    state={"objects":{p:{"occupancy":"unknown"},"outer-columns":{},"main-wall":{},"door-leaf":{}}}
    # Similar scores/geometry do not make a color edit a reason to interrupt.
    q={"id":"front-or-rear","object_id":p,"label":d["label"],"prompt":d["prompt"],
       "photo_region":{"view":d["view"],"bbox":d["bbox"]},
       "hypotheses":[
           {"id":"rear-door","label":d["open"],"probability":.66,"effect":"access",
            "changes":{p:{"occupancy":"free_to_door"}}},
           {"id":"front-fill","label":d["closed"],"probability":.34,"effect":"topology",
            "changes":{p:{"occupancy":"front_boundary"}}},
       ]}
    return state,[q]

def replay(key):
    state,ambiguous=fixture(key)
    q=rank_questions(ambiguous,state)
    unsure=apply_answers(ambiguous,state,{"front-or-rear":None})
    assert unsure["affected"]==[] and unsure["state"]["objects"]==state["objects"]
    changed=apply_answers(ambiguous,state,{"front-or-rear":"rear-door"})
    assert changed["affected"]==[DATA[key]["part"]]
    return {"selected_questions":q,"frozen_autonomous":state, "observer_substitute":changed,
            "answer_source_views":DATA[key]["review"],"role":"public observer replay, not real owner answer"}

if __name__=="__main__":
    dst=Path(sys.argv[1])
    dst.mkdir(parents=True,exist_ok=True)
    for k in DATA:
        (dst/f"{k}-public-answer.json").write_text(json.dumps(replay(k),ensure_ascii=False,indent=2)+"\n")
