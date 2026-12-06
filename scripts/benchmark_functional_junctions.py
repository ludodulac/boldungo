"""Audit the real five-view roof/wall and window-head junction hypotheses."""
from __future__ import annotations

from argparse import ArgumentParser
import hashlib
import json
from math import atan,degrees
from pathlib import Path

from brickhouse.scene.photo_rectification import PlanarPhotoRectification,_homography
from brickhouse.vision.functional_junctions import JunctionHint,corroborate_junctions
from brickhouse.vision.line_junction_proposals import propose
from brickhouse.vision.structural_landmarks import StructuralObservation
from scripts.benchmark_real_landmarks import BENCH


def experiment():
    import cv2
    from brickhouse.scene.models import SceneRoof, SceneVolume
    from brickhouse.scene.roof_geometry import derive_roof_geometry

    def read(name):
        return json.loads((BENCH/name).read_text(encoding="utf-8"))
    data={}
    for entry in read("manifest.json")["photos"]:
        i=entry["photo_index"]
        file=BENCH/f"{i:02}-original.jpg"
        if hashlib.sha256(file.read_bytes()).hexdigest()!=entry["sha256"]:
            raise ValueError("Unexpected photograph bytes.")
        img=cv2.imread(str(file))
        data[i]=propose(img,crossing_sine=.12)
    if set(data)!=set(range(1,6)):
        raise ValueError("Expected five source views.")
    # Approximate look-up locations reviewed against the original images.
    # Anchors for a visible feature, not points fed to a calibration routine.
    # Pixel coordinates below are on the search raster (long edge 1000).
    hints=[]
    def add(i,name,xy,pattern,family,role,host,plane,rels):
        w,h=data[i]["size"]
        hints.append(JunctionHint(StructuralObservation(
           id=f"{i}:{name}",photo_index=i,family=family,function=role,part="junction",
           host=host,plane=plane,relations=rels,point={"x":xy[0]/w,"y":xy[1]/h}),
           pattern,.017 if name!="ridge" else .035))
    for i,coords in ((4,((344,314),(106,131),(169,178))),(5,((366,370),(217,249),(253,281)))):
        add(i,"gutter-end",coords[0],"eave_turn","roof","weather_cover","volume_main","left",
            {"above":"left-wall-plane","ends_at":"front-edge-of-left-wall"})
        for idx,pos in enumerate(coords[1:]):
            add(i,f"window-head-{idx}",pos,"opening_head","window","daylight","left-upper-window","left",
                {"in":"left-wall-plane","bounds":f"upper-window-jamb-{idx}","touches":"upper-window-lintel"})
    add(1,"ridge",(210,296),"gable_peak","roof","weather_cover","volume_main","front",
        {"above":"front-wall-plane","joins":"gable-slopes"})
    for name,p in (("eave-left",(26,351)),("eave-right",(411,325))):
        add(1,name,p,"eave_turn","roof","weather_cover","volume_main","front",
            {"above":"front-wall-plane","ends_at":name})
    result=corroborate_junctions(data,hints)
    observed={o.id:(o.point.x,o.point.y) for o in result["observations"]}
    # A pitch inferred from one visible half must survive the other half,
    # which was not used for fitting. The same approximate rectification
    # already used for the wall is extrapolated above it; report that limit.
    rect=PlanarPhotoRectification.model_validate(read("front-width-scale-evidence.json")["rectification"])
    h=_homography(rect)
    def project(p):
        x,y=p
        d=h[6]*x+h[7]*y+h[8]
        return ((h[0]*x+h[1]*y+h[2])/d,(h[3]*x+h[4]*y+h[5])/d)
    baseline=read("materialized-scene-v0.2.json")
    host=baseline["volumes"][0]
    roof=baseline["roofs"][0]
    found=[observed.get(f"1:{x}") for x in ("eave-left","ridge","eave-right")]
    pitches=[]
    if all(found):
        a,b,c=map(project,found)
        for u,v in (a,c):
            if abs(u-b[0])>.2:
                pitches.append(degrees(atan(abs(v-b[1])*host["height"]["value"]/
                                            (abs(u-b[0])*host["width"]["value"]))))
    disagreement=abs(pitches[0]-pitches[1]) if len(pitches)==2 else None
    status="unresolved" if disagreement is None else "rejected_disagreement" if disagreement>4 else "not_independently_calibrated"
    gable=derive_roof_geometry(SceneRoof.model_validate(roof),SceneVolume.model_validate(host))
    return {"views":[{"photo":i,"line_count":len(g["segments"]),"junction_count":len(g["graph"])} for i,g in data.items()],
            "found":{k:list(v) for k,v in observed.items()},
            "inspection":result["inspection"],
            "cross_view_matches":[x["candidate"].model_dump(mode="json") for x in result["matches"]],
            "pose_status":"not_calibrated","pitch":{"status":status,"estimates_deg":pitches,
            "disagreement_deg":disagreement,"preserved_deg":roof["pitch_degrees"]},
            "roof_mesh_check":{"backend_model":gable.status,"wall_z":gable.geometry.wall_top_z,
            "ridge_z":gable.geometry.ridge_z,"outer_eave_z":gable.geometry.eaves[0].z}}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    options=parser.parse_args()
    result=experiment()
    report=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if options.output:
        with options.output.open("x",encoding="utf-8") as file:
            file.write(report)
    print(report,end="")


if __name__=="__main__":
    main()
