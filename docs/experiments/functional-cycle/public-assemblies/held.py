"""Public held-photo silhouette check independent of the model's raycast."""
import json
from pathlib import Path
import sys

# Conservative interior of the visible door OPENING including dark aperture,
# not the outer archive/columns. Prepared from the photos without point overlays.
# Coordinates in the inherited 760x507 review raster. This is a semantic rectangle,
# not exact segmentation, corresponding 3D geometry, or a truth-depth sensor.
PHOTO_REGION={
    "entry": {"4":[431,373,526,507], "3":[388,344,461,459]},
    "herz": {"4":[448,254,537,386], "5":[367,281,466,420]},
}

def contains(box,px):
    x,y=px
    l,t,r,b=box
    return l<=x<r and t<=y<b

def summarize(key, data):
    out={}
    for var in ("unknown_filled","resolved"):
        record=data[var]
        variants={}
        for i,arr in record["reserved"].items():
            box=PHOTO_REGION[key][i]
            keep=[h for h in arr if contains(box,h["pixel"])]
            good=sum("Porte principale" in str(h["hit"]) or "Vantail" in str(h["hit"]) for h in keep)
            wall=sum("inventé" in str(h["hit"]) or "Bouchon" in str(h["hit"]) for h in keep)
            variants[i]={"projected":len(arr),"inside_photo_door":len(keep),"hits_door_or_leaf":good,"hits_false_block":wall}
        variants["approach"]=record["summary"]["approach"]
        variants["inspection_issues"]=record["engine_inspection"]["issue_counts"]
        out[var]=variants
    return out

if __name__=="__main__":
    src=Path(sys.argv[1])
    dst=Path(sys.argv[2])
    report={}
    for k in PHOTO_REGION:
        report[k]=summarize(k,json.loads((src/f"{k}-functional-results.json").read_text()))
    dst.write_text(json.dumps(report,indent=2)+"\n")
