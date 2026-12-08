"""Use actual raster occlusion as a replayable stage gate.

A protected opening must be independently nominated from an image. This tool
never infers that a dark area is a void, that its far end is visible, or that a
particular depth is real. It audits visibility of bounded test witnesses.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
from pathlib import Path
import numpy as np

from brickhouse.render_inspection import MeshObject, Camera
from brickhouse.vision.photo_render_comparison import render_label_evidence
from brickhouse.vision.progressive_architecture import reconstruct
from brickhouse.vision.building_mass import write_obj


def scene_objects(model):
    result=[]
    for mesh in model["meshes"]:
        vertices=mesh["vertices"]
        triangles=[]
        for f in mesh["faces"]:
            for i in range(1,len(f)-1):
                t=np.array([vertices[j] for j in (f[0],f[i],f[i+1])])
                if np.linalg.norm(np.cross(t[1]-t[0],t[2]-t[0]))>1e-10:
                    triangles.append(tuple(map(tuple,t.tolist())))
        if triangles:result.append(MeshObject(mesh["id"],tuple(triangles)))
    return result


def compare_clear_vis(model, start, end, size=.055):
    """Project a small fiducial at the end of one reserved clear segment."""
    a,b=np.array(start),np.array(end)
    d=b-a
    if np.linalg.norm(d)<=size or abs(d[2])>1e-8:
        raise ValueError("use a nondegenerate horizontal segment")
    c=d/np.linalg.norm(d)
    f=np.array([-c[1],c[0],0.])*size;g=np.array([0.,0.,size])
    p,q,r,s=map(tuple,(b-f-g,b+f-g,b+f+g,b-f+g))
    mark=MeshObject("bounded-clearance-witness",((p,q,r),(p,r,s)),(255,86,42))
    cam=Camera("segment-control",tuple(a),tuple(b),span=size*4)
    rendering, labels=render_label_evidence(tuple([*scene_objects(model),mark]),cam,width=48,height=48)
    ident=next(i for i,o in enumerate(rendering.object_pixels,1) if o.object_id==mark.object_id)
    pixels=labels[20:28,20:28]
    return {"visible_fraction":round(float((pixels==ident).mean()),4),
            "image_sha256":rendering.image_sha256,
            "scene_sha256":rendering.scene_sha256}


def make_review(probes, out=None):
    """Audit deliberately protected zones only, not a fictional photo overlap."""
    def review(level,model,memory):
        if level!=5:return []
        checks=[compare_clear_vis(model,a,b) for a,b in probes["segments"]]
        passes=sum(x["visible_fraction"]>=.95 for x in checks)
        evidence=dict(stage=5,candidate_id=model["id"],target_stage=4,
                      verdict="supports" if passes==len(checks) else "contradicts",
                      source=probes["source"],verified=True,
                      summary=f"{passes}/{len(checks)} bounded witness patches visible in simulated rays",
                      claim_limit="Model space under a photo-guided interpretation, not a measured physical clearance",
                      checks=checks)
        return [evidence]
    return review


def component(row):
    x,X,y,Y,z,Z=row["bounds"]
    return dict(id=row["id"],role=row["role"],stage=4,
                status="assumed" if row["status"]=="assumed" else "deduced",
                vertices=[(a,b,c) for c in (z,Z) for (a,b) in ((x,y),(X,y),(X,Y),(x,Y))],
                faces=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])


def thorpe_replay(data,out):
    specs=[]
    for j in (2,0): # Deliberately test the full volume before preserving the visible void.
        s=copy.deepcopy(data["specs"][j])
        s["levels"]=[];s["roof"]["status"]="deduced"
        s["components"]=[component(x) for x in s.pop("extras") if x["id"].startswith("carport") or x["id"]=="attached-wing"]
        # Secondary metal awnings are late-stage details; place from the
        # corresponding street apertures, not the carport or neighboring roof.
        for o in s["openings"]:
            if o["side"]!="east":
                continue
            x=s["width"]/2
            y=o["u"]-s["depth"]/2
            a,b=y-o["width"]/2-.07,y+o["width"]/2+.07
            z=o["z"]+o["height"]+.22
            points=[(x,a,z),(x+.54,a,z-.21),(x+.54,b,z-.21),(x,b,z)]
            s["components"].append(dict(id=o["id"]+"-awning",role="trim",stage=6,
                  status="deduced",color=[.78,.79,.78],faces=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],
                  vertices=[(X,Y,Z+h) for h in (0,.025) for X,Y,Z in points]))
        s["extensions"]=[]
        specs.append(s)
    v=[{"id":f"P{i}","features":[]} for i in range(1,6)]
    for v0 in v:
        v0["features"]=[{"id":str(i),"kind":r["kind"],"descriptor":r["descriptor"],"side":r["side"]}
                        for i,r in enumerate(data["tracks"]) if r["view"]==v0["id"]]
    anchors={"source":"Thorpe P4: luminous drive-through between piers, accepted in a guided read",
             "segments":[[[5.5,y,z],[-1.5,y,z]] for y in (7.72,8.35,10.05) for z in (.6,1.1,1.85)]}
    r=reconstruct({"views":v,"proposals":specs,"baseline_id":specs[0]["id"]},review=make_review(anchors))
    assert r["events"][0]["action"]=="rollback" and r["events"][0]["target_stage"]==4
    assert r["active_candidate"]==specs[1]["id"]
    out.mkdir(parents=True,exist_ok=True)
    for record in r["stages"]:
        model=record["model"]
        name=f"phase-{record['level']:02d}"
        (out/(name+".json")).write_text(json.dumps(model,ensure_ascii=False,indent=2)+"\n")
        write_obj(model,out/(name+".obj"))
    rejected=reconstruct({"views":v,"proposals":specs,"baseline_id":specs[0]["id"]})["stages"][4]["model"]
    (out/"reject-phase-05.json").write_text(json.dumps(rejected,ensure_ascii=False,indent=2)+"\n")
    write_obj(rejected,out/"reject-phase-05.obj")
    (out/"cameras.json").write_text(json.dumps([[1.1,-.60,.31],[1.1,.55,.31]]))
    report={k:r[k] for k in ("active_candidate","state","events","review_log","questions")}
    (out/"gate-summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("thorpe_spec",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();thorpe_replay(json.loads(a.thorpe_spec.read_text()),a.out)
