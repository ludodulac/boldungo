"""Visually guided Bliesgau revision; deliberately separate from automatic inference."""
import argparse
import importlib.util
import json
from pathlib import Path
import numpy as np

def load_replay():
    path=Path(__file__).resolve().parents[1]/"photo-replay/rebuild.py"
    spec=importlib.util.spec_from_file_location("photo_replay",path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path);parser.add_argument("out",type=Path)
    opt=parser.parse_args()
    b,o=opt.baseline,opt.out
    o.mkdir(parents=True,exist_ok=True)
    replay=load_replay()
    p=json.loads((b/"phase-6.json").read_text())
    w,d=(p["spec"][s] for s in ("width","depth"))
    l,r,g,s=-w/2,w/2,-d/2,d/2
    # Overall grade is intentionally arbitrary between the two known zones.
    # G06/G08 show an apron against the slab, curb then street; G11/G12
    # show grass rising to the lower concrete edge, not its buried footing.
    corners=[(l-5,g-3.5,-.70),(l,g-3.5,-.68),(r,g-3.5,-.76),(r+5,g-3.5,-.74),
             (l-5,g,-.54),(l,g,-.50),(r,g,-.61),(r+5,g,-.66),
             (l-5,s,-.265),(l,s,-.215),(r,s,-.175),(r+5,s,-.15),
             (l-5,s+.80,-.29),(l,s+.80,-.25),(r,s+.80,-.21),(r+5,s+.80,-.18)]
    ground=replay.primitive("site-connected-schematic-grade","unknown",corners,
        [[4*j+i,4*j+i+1,4*j+i+5,4*j+i+4] for j in range(3) for i in range(3)],"assumed")
    ground["color"]=(.27,.31,.16)
    road=replay.primitive("road-visible-plane-unknown-grade","unknown",
        [(x,y,z) for x,y,z in [(l-5,s+.8,-.34),(r+5,s+.8,-.23),(r+5,s+9,-.26),(l-5,s+9,-.37)]],
        [[0,1,2,3]],"assumed")
    road["color"]=(.32,.30,.27)
    curb=replay.primitive("curb-visible-unmeasured","unknown",[
        (l-5,s+.8,-.34),(r+5,s+.8,-.23),(r+5,s+.8,-.18),(r,s+.8,-.21),
        (l,s+.8,-.25),(l-5,s+.8,-.29)],[[0,1,2,3,4,5]],"assumed")
    curb["color"]=(.48,.44,.38)
    # Continuous garden treads read as slender boards separated by darkness
    # (G01); not permission to infer the count hidden by vegetation.
    def stair(objects):
        steps=[m for m in objects if m["id"].startswith("orchard-step-")]
        if not steps:
            return []
        def bounds(m):
            v=np.asarray(m["vertices"])
            return v.min(0),v.max(0)
        treads=[]
        for i,m in enumerate(steps):
            (x,y,_),(u,v,z)=bounds(m)
            # Front visible edges are straight and slender; a slight inset
            # keeps tread noses distinct. Supports hidden by vegetation.
            treads.append(replay.box(f"orchard-tread-{i+1}","platform",x,u,y-.025,v+.035,z-.033,z,"deduced"))
        (x,y,_),_=bounds(steps[0])
        _,(u,v,z)=bounds(steps[-1])
        for i,yy in enumerate([y+.035,v-.068]):
            low_z=bounds(steps[0])[1][2]-.033
            # Notched support. Each tread makes contact but does not pierce
            # its stringer. The visible photograph does not establish this
            # joinery detail or the location of actual footings.
            bottom=low_z-.095
            for j,m in enumerate(steps):
                (sx,_,_), (ex,_,ez) = bounds(m)
                treads.append(replay.box(f"orchard-stringer-{i+1}-notch-{j+1}-hypothesis",
                    "beam",sx,ex,yy,yy+.038,bottom,ez-.033,"assumed"))
            treads.append(replay.box(f"orchard-stringer-foot-{i+1}-hypothesis",
                "support",x,x+.095,yy,yy+.038,-.67,bottom,"assumed"))
        return treads
    def extend_gallery_openings(objects):
        # G01 lower rail crosses a fourth large opening immediately before
        # the eave break; a curtain is visible. G15 was not used to fix its
        # opening type. Position/size on the façade remain provisional.
        outer=next((m for m in objects if m["id"]=="gallery-end"),None)
        if outer is None:
            return objects
        v=np.asarray(outer["vertices"])
        (x,y,z),(u,vv,top)=v.min(axis=0),v.max(axis=0)
        clear=replay.face_wall("gallery-fourth-provisional",x,u,(y+vv)/2,z,top,
                               [(x+.085,u-.060,z+.03,z+.99,"window")])
        for piece in clear:
            piece["status"]="assumed"
            if piece["role"]=="window":
                piece["color"]=(.38,.40,.36)
        return [m for m in objects if m["id"]!="gallery-end"]+clear

    for level in range(1,7):
        row=json.loads((b/f"phase-{level}.json").read_text())
        old=extend_gallery_openings(row["meshes"]) if level>=3 else row["meshes"]
        row["meshes"]=[m for m in old if m["id"] not in {"street-grade-approx","orchard-terrain-provisional"}
                       and not m["id"].startswith("orchard-step-")]
        if level>=2:
            row["meshes"] += [ground,road,curb]
        if level>=4:
            row["meshes"] += stair(old)
        (o/f"phase-{level}.json").write_text(json.dumps(row,indent=1)+"\n")
    # Keep identical framing for A/B so improvements cannot come from a new camera.
    (o/"framing.json").write_bytes((b/"framing.json").read_bytes())

if __name__=="__main__":
    main()
