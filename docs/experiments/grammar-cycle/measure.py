"""Consume experimental meshes' finite measurements and reuse the engine grammar.

Run with Blender-generated witnesses.json and optional local input photos. No
images, ray coordinates, or camera poses are exported in the public report.
"""
from pathlib import Path
import argparse
import json

from brickhouse.vision.architectural_grammar import (CATALOGUE, Observation, ScaleCue,
    compare_reviews, compatible_scale, inspect_assembly, propose_assemblies)
from brickhouse.vision.assembly_relations import Part

STYLES = ("l-side", "l-front", "u-side", "l-return", "l-final")


def review(data):
    clear=sum(row["first_2_units"] is None for row in data["rays"])
    clear_approach=sum(row is None for row in data["approach"])
    hits=sorted({row["stop_4_units"][1].split(" ·")[0] for row in data["rays"] if row["stop_4_units"]})
    paths=[data[k] for k in ("low_flight","high_flight")]
    stair=data["part_witnesses"]["stair_turning"]
    stack=data["part_witnesses"]["deck_timber"]
    native=lambda ws:{name:Part(**w) for name,w in ws.items()}
    supports=inspect_assembly("deck_timber",native(stack))
    turn=inspect_assembly("stair_turning",native(stair))
    cover=inspect_assembly("covered_bay",native(data["part_witnesses"]["covered_bay"]),axis=data["bay_axis"])
    proposals=propose_assemblies(tuple(native(stack).values()),("deck_timber","raised_frame"),budget=12)
    props=CATALOGUE["stair_turning"].priors
    scale=compatible_scale([ScaleCue(p.quantity,f"stair-{k}",length,p)
        for k,r in enumerate(paths) for p,length in zip(props[:2],[(r["top"]-r["bottom"])/r["steps"],r["length"]/r["steps"]])]
        +[ScaleCue("height","street-door",2.03,CATALOGUE["wall_door"].priors[1]),
          ScaleCue("height","deck-guard",.92,CATALOGUE["guardrail"].priors[0])])
    return {"rays_clear":clear,"rays_total":len(data["rays"]),"approach_clear":clear_approach,
            "approach_total":len(data["approach"]),"ray_stop_types":hits,"parts":data["part_count"],
            "geometry_only":{"covered_bay":cover["state"],"bay_void":cover["void"]["state"],
                "exit_verified":cover["void"].get("exit_verified",False),
                "deck":supports["state"],"stair":turn["state"],"hypotheses":proposals["assignments_examined"],
                "stair_checks":{str(x["slots"]):x["state"] for x in turn["relations"]}},
            "proportion_screen":scale}


def compare(base, candidate):
    # Void occupancy is comparable only within one fixed orientation + mesh
    # ray protocol. For differing mouth directions the two counts are shown
    # side by side, not fed to a common higher-is-better axis.
    f=lambda row: Observation(row["rays_clear"]/row["rays_total"],"mesh-mouth-rays:x-oriented-v1")
    return compare_reviews({"voids":f(base)},{"voids":f(candidate)})


def cues(photos, overlay):
    import cv2
    from brickhouse.vision.architectural_image_cues import view_cues
    from brickhouse.vision.line_junction_proposals import propose
    rows=[]
    for j,path in enumerate(photos,1):
        rgb=cv2.cvtColor(cv2.imread(str(path)),cv2.COLOR_BGR2RGB)
        result=propose(rgb)
        directions=view_cues(rgb)
        rows.append(dict(view=f"P{j}",segments=len(result["segments"]),junctions=len(result["junctions"]),
                         directions=[{k:v for k,v in d.items() if k not in {"point"}} for d in directions["directions"]]))
        if overlay:
            w,h=result["size"]
            crop=cv2.resize(cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),(w,h))
            for a,b in result["segments"]:
                cv2.line(crop,tuple(map(round,a)),tuple(map(round,b)),(211,224,42),1,cv2.LINE_AA)
            for x,y in result["junctions"]:
                cv2.circle(crop,(round(x),round(y)),4,(61,62,244),-1,cv2.LINE_AA)
            cv2.imwrite(str(overlay/f"cues-{j}.jpg"),crop)
    return rows


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("renders",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--photos",type=Path,nargs=5)
    p.add_argument("--overlay",type=Path)
    a=p.parse_args()
    out={v:review(json.loads((a.renders/v/"witnesses.json").read_text())) for v in STYLES}
    res=dict(variants=out,reject_u=compare(out["l-side"],out["u-side"]),
             automatic_cues=cues(a.photos,a.overlay) if a.photos else None)
    a.output.write_text(json.dumps(res,indent=2,ensure_ascii=False)+"\n")
