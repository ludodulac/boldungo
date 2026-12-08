"""Review whether a recurrent detected component is exported and visible.

Combines photo-derived proposals and actual semantic raster visibility. No
camera solved from apparent box size; only detect omissions under generic
frontal render angles. A visible object is not proof of correct orientation,
identity, details or position in the original five photos.
"""
from pathlib import Path
import argparse
import json

from brickhouse.vision.photo_render_comparison import render_label_evidence
from brickhouse.render_inspection import Camera
from render_gate import scene_objects


def review(result, models, folder):
    folders=Path(folder)
    folders.mkdir(parents=True,exist_ok=True)
    conclusions={}
    groups={}
    for f in result["memory"]["features"]:
        if f.get("state") in ("observed","deduced") and f.get("region"):
            kind=f["kind"]
            groups.setdefault(kind,set()).add(f["group"])
    for model in models:
        sid=model["id"]
        spec=model["spec"]
        extent=max(spec["width"],spec["depth"],spec["height"])
        C=(0,0,spec["height"]*.53)
        kinds={m["id"]:m["role"] for m in model["meshes"]}
        visible={}
        for i,k in enumerate((-0.45,0.0,0.45),1):
            o=(k*extent,-2.2*extent,spec["height"]*.70)
            frame,_=render_label_evidence(tuple(scene_objects(model)),Camera(f"front-{i}",o,C,extent*1.72),width=260,height=225)
            (folders/f"{sid}-{i}.png").write_bytes(frame.image_png)
            for x in frame.object_pixels:
                if x.visible_pixels>6:
                    visible.setdefault(kinds[x.object_id],[]).append({"view":i,"mesh":x.object_id,"pixels":x.visible_pixels})
        conclusions[sid]={"recurring_proposals":{k:len(v) for k,v in sorted(groups.items()) if len(v)>=2},
                          "visible_components":visible,
                          "missing_tower_despite_photo_proposal":len(groups.get("tower",()))>=2 and not visible.get("tower"),
                          "camera_comparison":"none; only nominal orthographic renders; presence, never reprojection accuracy"}
    (folders/"visibility-review.json").write_text(json.dumps(conclusions,ensure_ascii=False,indent=2)+"\n")
    return conclusions


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("result",type=Path);p.add_argument("output",type=Path)
    p.add_argument("models",nargs="+",type=Path)
    a=p.parse_args()
    review(json.loads(a.result.read_text()),[json.loads(x.read_text()) for x in a.models],a.output)
