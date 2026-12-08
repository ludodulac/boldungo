"""Observably meaningful model-space controls, never calibrated fit scores."""
from argparse import ArgumentParser
import json
from pathlib import Path


CONTROLS = {
    "jacobs":[
        ("carport-lane", "P1",[-7.3,-2.36,1.1],[-7.3,.65,1.1],False),
        ("separate-cover", "P1",[-7.3,0,2.1],[-7.3,0,2.51],True),
        ("open-inner-elbow", "P5",[0,2.38,1],[0,6.6,1],False),
        ("return-wing", "P5",[3.2,7.50,1],[3.2,6.85,1],True),
    ],
    "venturi":[
        ("mouth-free","P1",[-.4,-3.62,.8],[-.4,-2.25,.8],False),
        ("not-a-tunnel","P1",[-.4,-3.62,.8],[-.4,-1.85,.8],True),
        ("front-split","P1",[0,-3.60,3.4],[0,-3.21,3.4],False),
        ("mass-behind-split","P1",[0,-3.60,3.4],[0,-2.87,3.4],True),
    ]
}


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def triangle_segment(start,end,a,b,c, eps=1.e-8):
    delta=sub(end,start)
    e1,e2=sub(b,a),sub(c,a)
    p=cross(delta,e2)
    det=dot(e1,p)
    if abs(det)<eps:
        return None
    t=sub(start,a)
    u=dot(t,p)/det
    if not -eps<=u<=1+eps:
        return None
    q=cross(t,e1)
    v=dot(delta,q)/det
    if not -eps<=v<=1-u+eps:
        return None
    distance=dot(e2,q)/det
    return distance if eps<=distance<=1-eps else None


def nearest_hit(meshes,start,end):
    nearest=None
    for m in meshes:
        v=m["vertices"]
        for face in m["faces"]:
            # Model faces in these probes are planar and convex (stock shell,
            # box and wedge walls). Do not use this as a general triangulator.
            for j in range(1,len(face)-1):
                d=triangle_segment(start,end,v[face[0]],v[face[j]],v[face[j+1]])
                if d is not None and (nearest is None or d < nearest[0]):
                    nearest=(d,m["id"])
    return None if nearest is None else dict(t=nearest[0],mesh=nearest[1])


def audit(model,case):
    rows=[]
    for desc,view,a,b,expected in CONTROLS[case]:
        hit=nearest_hit(model["meshes"],a,b)
        rows.append(dict(predicate=desc,photo_basis=view,first=a,last=b,expected_occupied=expected,
                         hit=hit,passed=bool(hit)==expected))
    return dict(case=case,scope="Guide frame only. These are geometry witnesses, not metric photogrammetry.",
                checks=rows,passes=sum(r["passed"] for r in rows),total=len(rows))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("case",choices=CONTROLS)
    p.add_argument("model",type=Path)
    a=p.parse_args()
    print(json.dumps(audit(json.loads(a.model.read_text()),a.case),indent=2))
