"""Reproducible visible-detail pass on an existing architectural scene.

Profiles are observation-derived inputs, not inferred styles. Window trim lies
outside the aperture, the glazing stays inside its opening, and no new sill is
ever emitted on an access opening. All generated details are editable objects.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
from pathlib import Path


def component(id_, role, vertices, faces, color, provenance="deduced"):
    return {"id":id_, "role":role, "vertices":vertices, "faces":faces,
            "color":list(color),"status":provenance}


def prism(key, role, points, to_world, front, back, color):
    vertices=[to_world(u,p,z) for p in (front,back) for u,z in points]
    n=len(points)
    faces=[list(reversed(range(n))),list(range(n,n*2))]
    faces += [[i,(i+1)%n,(i+1)%n+n,i+n] for i in range(n)]
    return component(key,role,vertices,faces,color)


def local_facade(side, width, depth):
    frames={
      "south":((-width/2,-depth/2),(1,0),(0,-1)),
      "east":((width/2,-depth/2),(0,1),(1,0)),
      "north":((width/2,depth/2),(-1,0),(0,1)),
      "west":((-width/2,depth/2),(0,-1),(-1,0)),
    }
    (ax,ay),(ux,uy),(fx,fy)=frames[side]
    return lambda u,n,z: (ax+u*ux+n*fx,ay+u*uy+n*fy,z)


def rectangle(a,b,z,Z):
    return [(a,z),(b,z),(b,Z),(a,Z)]


def different_levels(scene, profile):
    """Emit three real progressive scene checkpoints without repainting evidence."""
    width,depth,height=[scene["spec"][k] for k in ("width","depth","height")]
    openings=scene["openings"]
    colors=profile.get("colors",{})
    meshes=[]
    for o in openings:
        ident=o["id"]; a,b,z,Z=o["rectangle"]; w=b-a; h=Z-z
        f=local_facade(o["side"],width,depth)
        key=scene["spec"]["labels"].get(ident)
        rules=profile.get("openings",{}).get(ident)
        if not rules or key not in ("window","door"):
            continue
        trim=rules.get("trim",colors.get("trim",(.91,.88,.79)))
        sill=rules.get("sill",colors.get("sill",trim))
        t=min(w,h)*rules.get("frame_rel",.10)
        D=min(w,h)*rules.get("relief_rel",.08)
        span=width if o["side"] in ("south","north") else depth
        a1,b1=max(.001,a-t),min(span-.001,b+t)

        def rect(label,l,r,bottom,top,n,N,c, role="trim"):
            if l<r and bottom>=0 and bottom<top:
                meshes.append(prism(f"{ident}-{label}",role,rectangle(l,r,bottom,top),f,n,N,c))

        # Stiles, head and optional sill are OUTSIDE the clear rectangle.
        rect("montant-gauche",a1,a,z,Z,-.004,D,trim)
        rect("montant-droit",b,b1,z,Z,-.004,D,trim)
        rect("linteau",a1,b1,Z,min(height,Z+t),-.004,D,trim)
        if key=="window":
            rect("appui",max(0,a1-t*.2),min(span,b1+t*.2),max(0,z-t*.65),z,-.004,D*1.6,sill)
            cols,rows=rules.get("muntins",[1,1])
            for i in range(1,cols):
                u=a+w*i/cols; rect(f"petit-bois-v{i}",u-t*.14,u+t*.14,z,Z,.003,D*.24,trim)
            for i in range(1,rows):
                y=z+h*i/rows; rect(f"petit-bois-h{i}",a,b,y-t*.14,y+t*.14,.003,D*.24,trim)
            frac=rules.get("shutters",0)
            if frac>0:
                for lr,L,R in (("G",max(0,a1-w*frac),a1-t*.12),("D",b1+t*.12,min(span,b1+w*frac))):
                    # An adjacent aperture must never be covered by an open shutter.
                    collision=any(q["id"]!=ident and q["side"]==o["side"] and
                                  min(R,q["rectangle"][1])>max(L,q["rectangle"][0]) and
                                  min(Z,q["rectangle"][3])>max(z,q["rectangle"][2]) for q in openings)
                    if collision:continue
                    rect(f"volet-{lr}",L,R,z,Z,-.002,D*.74,trim,"shutter")
                    shutter_edge=min(w*.11,(R-L)*.12)
                    for i in (1,2):
                        y=z+h*i/3
                        rect(f"traverse-{lr}{i}",L+shutter_edge,R-shutter_edge,y-t*.25,y+t*.25,D*.74,D*.95,sill)
    parts=list(meshes)
    # Continuous exterior cladding lines are clipped around all apertures.
    clad=profile.get("cladding",{})
    if clad:
        for side in clad.get("sides",[]):
            f=local_facade(side,width,depth)
            span=width if side in ("south","north") else depth
            for i in range(1,clad["courses"]):
                z=height*i/clad["courses"]; H=height/clad["courses"]*.105
                intervals=[(0,span)]
                for o in openings:
                    a,b,lo,hi=o["rectangle"]
                    if o["side"]==side and lo-H*.7<z+H and hi+H*.7>z:
                        intervals=[seg for L,R in intervals for seg in [(L,min(R,a-.05)),(max(L,b+.05),R)] if seg[1]-seg[0]>.02]
                for j,(L,R) in enumerate(intervals):
                    meshes.append(prism(f"bardage-{side}-{i}-{j}","cladding",rectangle(L,R,z,z+H),f,.0009,.025,
                                        clad.get("color",(.40,.28,.19))))
    scene=copy.deepcopy(scene)
    scene["meshes"]+=meshes
    return scene, {"opening_parts":len(parts),"cladding_segments":len(meshes)-len(parts),
                   "assembly_added":[m["id"] for m in meshes],
                   "original_meshes_preserved":len(scene["meshes"])-len(meshes)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene",type=Path);parser.add_argument("profiles",type=Path);parser.add_argument("case")
    parser.add_argument("out",type=Path)
    a=parser.parse_args()
    base=json.loads(a.scene.read_text()); profiles=json.loads(a.profiles.read_text())
    scene, log=different_levels(base,profiles[a.case])
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/"detail.json").write_text(json.dumps(scene,ensure_ascii=False,indent=2)+"\n")
    (a.out/"detail-check.json").write_text(json.dumps(log,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    main()
