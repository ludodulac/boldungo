"""Audit only: compare a frozen result to design witnesses, never build from them."""
import argparse
import hashlib
import json
from pathlib import Path
from brickhouse.vision.section_witness import LevelWitness,top_at,compare_level_differences

def inspect(scene):
    meshes=scene["meshes"]
    objects={m["id"]:m for m in meshes}
    def z(id):
        pos=objects[id]["vertices"][:4]
        x,y=(sum(v[i] for v in pos)/len(pos) for i in [0,1])
        return top_at(meshes,LevelWitness(id,x,y,(id,)))
    actual={k:z(n) for k,n in {"upper":"high-floor","lower":"low-floor",
                                "deck_low":"salon-deck","deck_high":"gallery-deck"}.items()}
    # Street and terrain drawn schematically, therefore not usable for evaluation.
    actual.update(grade=None,street=None)
    edge=lambda key, fun: fun(v[1] for v in objects[key]["vertices"])
    street_edge=edge("street-roof",max)
    c1=compare_level_differences(actual,{"upper":-963,"lower":-998,"deck_low":-998,"street":-928},
                [("upper","lower"),("lower","deck_low"),("street","upper")],
                measured_span=street_edge-edge("garden-roof-deep-wing",min),reference_span=810)
    c3=compare_level_differences(actual,{"upper":-963,"deck_high":-963,"grade":-1040},
                [("upper","deck_high"),("deck_high","grade")],
                measured_span=street_edge-edge("garden-roof-gallery",min),reference_span=606)
    delta=c1[0]["model_delta"]; ref=c1[0]["reference_delta"]
    return {"design_only":{"C1":c1,"C3":c3},"model_levels":actual,"model_span_convention":
            "ridge-to-street plus ridge-to-garden eave; measure normalized to section roof envelope",
            "internal_split_absolute_percent_gap":abs(delta-ref)*100,
            "model_meshes":len(meshes),"route_semantics":"not structural or actual accessibility validation"}

def main():
    p=argparse.ArgumentParser();p.add_argument('frozen',type=Path);p.add_argument('out',type=Path);p.add_argument('--expect-sha256',required=True)
    opt=p.parse_args();blob=opt.frozen.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=opt.expect_sha256:raise SystemExit("not the frozen model")
    out=inspect(json.loads(blob));out["frozen_sha256"]=opt.expect_sha256
    opt.out.write_text(json.dumps(out,indent=2)+'\n')

if __name__=="__main__":main()
