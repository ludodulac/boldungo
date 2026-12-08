"""Photo-guided hybrid replay, not an automatic validation of dimensions.

The existing local programme stays locked outside the reviewed edit. The
correction vocabulary comes from exact photo IDs. Geometric controls use
fixed scene locations from the separate guided exercise, transformed once
to the local programme frame. A good model-space control is not a survey.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

from brickhouse.vision.architectural_program import revise_loop
from brickhouse.vision.building_mass import write_obj

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"progressive-reconstruction"))
from render_gate import compare_clear_vis

_PATCHES={"jacobs":("carport",),"venturi":("split-front","recessed-entry","paired-pitched-roof")}
_GATE_SOURCE={
    "jacobs":"P1 car shelter is open between thin overhead plane and pavement, photo-guided interpretation",
    "venturi":"P1 split screen and bounded central recess, photo-guided interpretation",
}


def run(case,program,guide,out,*,relative_height=None):
    base=deepcopy(program)
    base["id"]="local-raw"
    own=base["house"]
    ref=guide["house"]
    target_h=own["height"] if relative_height is None else relative_height*own["width"]
    # Fixed reference frame for ALL candidates in this run. The bounds are
    # a direct reading of relative proportions, not calibrated dimensions.
    scale=[own["width"]/ref["width"],own["depth"]/ref["depth"],target_h/ref["height"]]
    plausible=(.19,.43) if case=="jacobs" else (.13,.23)
    if relative_height is not None and not plausible[0]<=relative_height<=plausible[1]:
        raise ValueError("the proposed height is outside the independently reviewed photo bracket")
    def coord(v):
        return [round(a*b,7) for a,b in zip(v,scale)]
    def translate_work(w):
        item=deepcopy(w)
        for c in item["components"]:
            for key in ("min","max"):
                if key in c:c[key]=coord(c[key])
            if "outline" in c:c["outline"]=[coord(v) for v in c["outline"]]
            for key in ("z0","z1","thickness"):
                if key in c:c[key]*=scale[2]
        return item
    ids=set(_PATCHES[case])
    source={r["id"]:r for r in guide["observations"]}
    unique_ids={x["id"] for x in base["observations"]}
    observations=[]
    for r in source.values():
        n={**r,"id":"review-"+r["id"]}
        if n["id"] in unique_ids:raise ValueError("unscoped evidence")
        observations.append(n)
    def remap(obj):
        if isinstance(obj, list):
            for x in obj:remap(x)
        if isinstance(obj, dict):
            if "evidence" in obj:obj["evidence"]=["review-"+x for x in obj["evidence"]]
            for sub in obj.values():remap(sub)
    works=[translate_work(w) for w in ref["works"] if w["id"] in ids]
    remap(works)
    ops=[{"op":"set_roof","value":dict(kind="flat",axis="x",rise=0)}]
    ops.extend({"op":"add_work","target":w["id"],"value":w} for w in works)
    if relative_height is not None:
        ops.insert(0,{"op":"set_mass","value":dict(width=own["width"],depth=own["depth"],height=target_h)})
    if case=="venturi":
        # Only the central entry cut is installed. Other doors/windows from
        # the local hypothesis survive unless they conflict with the cut.
        opening=next(deepcopy(o) for o in ref["openings"] if o["side"]=="south" and (
            "entry" in o["id"] or "recess" in o["id"]))
        remap(opening)
        for k,f in (("u",scale[0]),("width",scale[0]),("z",scale[2]),("height",scale[2])):
            opening[k]*=f
        def protects(o):
            if o["side"]!="south": return True
            return (abs(o["u"]-opening["u"])>=(o["width"]+opening["width"])/2
                    or o["z"]+o["height"]<=opening["z"]
                    or o["z"]>=opening["z"]+opening["height"])
        ops.append({"op":"set_openings","value":[*[o for o in own.get("openings",[]) if protects(o)],opening]})
    change=dict(id="hybrid-reviewed",note="Local programme revised from a direct visual reading of the same input photos.",
                evidence=[x["id"] for x in observations],operations=ops,observations=observations)

    def verify(model):
        source=_GATE_SOURCE[case]
        check=lambda name,v:dict(id=name,source=source,error=float(v),verified=True,maximum=.08)
        height=[]
        if relative_height is not None:
            ratio=model["spec"]["height"]/model["spec"]["width"]
            height=[dict(id="envelope-height-bracket",source="Direct relative eave-height bracket, same photos, nominal assumptions",
                         error=max(0.,plausible[0]-ratio,ratio-plausible[1]),maximum=.01,verified=True)]
        if case=="jacobs":
            # A bare free ray is not enough: the ground needs a canopy over
            # it as well. Check both occupancy conditions and the roof type.
            opens=compare_clear_vis(model,coord([-7.3,-2.36,1.1]),coord([-7.3,.65,1.1]),size=.009)
            spans=[m for m in model["meshes"] if m["role"]=="roof" and
                   min(x[0] for x in m["vertices"]) < -7.3*scale[0] < max(x[0] for x in m["vertices"])]
            grounded=[m for m in model["meshes"] if m["role"] in ("post","support") and
                      max(x[0] for x in m["vertices"])<-.49 and abs(min(x[2] for x in m["vertices"]))<.02]
            return [check("free-lane",1-opens["visible_fraction"]),
                    check("canopy-over-lane",not spans),check("grounded-post",not grounded),
                    check("main-roof-shape",model["spec"]["roof"]["kind"]!="flat"), *height]
        gap=compare_clear_vis(model,coord([0,-3.65,3.4]),coord([0,-3.22,3.4]),size=.006)
        portal=compare_clear_vis(model,coord([-.4,-3.62,.8]),coord([-.4,-2.25,.8]),size=.008)
        back=compare_clear_vis(model,coord([-.4,-3.62,.8]),coord([-.4,-1.85,.8]),size=.008)
        pediments=[m for m in model["meshes"] if m["id"].startswith("part-split-front-")]
        return [check("opening-visible",1-portal["visible_fraction"]),check("no-through-passage",back["visible_fraction"]),
                check("apex-space",1-gap["visible_fraction"]),check("split-screen-material",len(pediments)<2), *height]

    # Deliberate adverse candidate, not claimed to be a model suggestion:
    # add a filled bay exactly where the review needs to preserve emptiness.
    bad=deepcopy(change);bad["id"]="filled-negative-control"
    bad["note"]="Deliberate counterexample: solid fill in a photo-guided bounded void."
    lo,hi=([-8,-1.7,.1],[-6.7,-1.25,2.1]) if case=="jacobs" else ([-.8,-3.3,.01],[.4,-3.11,1.35])
    wall=dict(id="negative-infill",kind="volume",evidence=[],components=[
        dict(id="fixed-fill",role="wall",shape="box",min=coord(lo),max=coord(hi))])
    bad["operations"].append(dict(op="add_work",target=wall["id"],value=wall))
    # For the recess, block line of sight between the opening and its back.
    # This defeats the proposed improvement even if its roof is more accurate.
    choices=(bad,change)
    result=revise_loop(base,lambda _p,_r,events:choices[len(events)],verify,max_cycles=2)
    final=result["reconstruction"]["stages"][-1]["model"]
    out.mkdir(parents=True,exist_ok=True)
    (out/"model.json").write_text(json.dumps(final,indent=2)+"\n")
    (out/"program.json").write_text(json.dumps(result["program"],indent=2)+"\n")
    (out/"history.json").write_text(json.dumps(result["events"],indent=2)+"\n")
    write_obj(final,out/"model.obj")
    print(case,[(x["status"],x.get("reason"),x.get("errors")) for x in result["events"]])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",choices=_PATCHES)
    p.add_argument("program",type=Path);p.add_argument("guided",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--relative-height",type=float,help="photo-guided height / width scenario, not a measure")
    a=p.parse_args()
    run(a.case,json.loads(a.program.read_text()),json.loads(a.guided.read_text()),a.output,relative_height=a.relative_height)
