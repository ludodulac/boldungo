"""Guided Freiwald reassembly. No owner data, dimensions or camera calibration.

P1-P5 generate the observations; P6/P7 confirm visible junctions but are not
independent quantitative calibration. Start from the prior body, not prior work
meshes: tower, porch and pediment are replaced outright.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from math import cos, sin, pi
from pathlib import Path
import json

from public_work_geometry import (PROGRESSIVE, band, block, build_hierarchy, checkpoints,
                             component, mesh, prism, regular, save, topology_checks, work)
from freiwald_reviewed import actual
from brickhouse.vision.assembly_hierarchy import rebuild_work


def turret(cx,cy,r):
    ring=regular(cx,cy,r,8,pi/8)
    out=[]
    for i, (a,b) in enumerate(zip(ring, ring[1:]+ring[:1])):
        for j,(z,Z) in enumerate(((3.06,5.86),(5.86,7.77))):
            lo=z+(Z-z)*.23; hi=Z-(Z-z)*.12
            key=f"turret-facet-{i}-level-{j}"
            # Real perforations on photographed faces; opaque closure elsewhere.
            if i not in (4,5,6,7):
                out.append(band(key,"wall",a,b,0,1,z,Z,color="siding"));continue
            for n,(s,t,A,B) in enumerate(((0,1,z,lo),(0,1,hi,Z),(0,.14,lo,hi),(.87,1,lo,hi))):
                out.append(band(f"{key}-wall-{n}","wall",a,b,s,t,A,B,color="siding"))
            out.extend(band(f"{key}-frame-{n}","trim",a,b,s,t,A,B,-.025,color="trim",stage=6)
                       for n,(s,t,A,B) in enumerate(((.14,.20,lo,hi),(.81,.87,lo,hi),
                       (.20,.81,lo,lo+.09),(.20,.81,hi-.09,hi),(.50,.54,lo,hi))))
            out.append(band(f"{key}-pane","window",a,b,.14,.87,lo,hi,.065,color="glass"))
    out.extend(prism(f"turret-course-{i}","trim",regular(cx,cy,r+.084,8,pi/8),z,z+.12,color="trim",stage=6)
               for i,z in enumerate((3.06,5.79,7.69)))
    cap=regular(cx,cy,r*1.17,8,pi/8)
    out.append(prism("turret-cap-ring","roof",cap,7.76,7.91,color="trim"))
    out.append(mesh("turret-cap-hip","roof",[(x,y,7.91) for x,y in cap]+[(cx,cy,9.12)],
                    [(i,(i+1)%8,8) for i in range(8)],color="shingle"))
    return out


def porch():
    # Separate convex sub-patches touch along interfaces. The exposed outline
    # rounds the corner in facets; floor and roof share that contour.
    plans=[[(-4.75,-5.24),(.48,-5.24),(.48,-3.76),(-4.75,-3.76)],
           [(-5.4,-5.02),(-4.75,-5.24),(-4.75,-3.76),(-5.54,-3.76),(-5.62,-4.53)],
           [(-5.54,-3.76),(-4.75,-3.76),(-4.79,.02),(-5.43,.02)]]
    out=[]
    for i,plan in enumerate(plans):
        out.extend([prism(f"porch-roof-{i}","roof",plan,2.88,3.07,color="shingle"),
                    prism(f"porch-cornice-{i}","trim",plan,2.85,2.88,color="trim",stage=6),
                    prism(f"porch-floor-{i}","platform",plan,.56,.73,color="floor")])
    for i,(x,y) in enumerate(((-5.32,-4.75),(-4.59,-5.03),(-2.28,-5.03),(.20,-5.03),(-5.32,-2.35),(-5.31,-.18))):
        for j,dx in enumerate((-.095,.095)):
            r=.055 if i in (0,4) else .06
            out.append(prism(f"porch-post-{i}-{j}","support",regular(x+dx,y,r,12),.76,2.88,color="trim"))
        out.append(block(f"porch-plinth-{i}","support",x-.22,x+.22,y-.16,y+.16,.73,.76,color="stone"))
    for i in range(7):
        out.append(block(f"porch-entry-step-{i}","steps",-4.78,-3.18,-6.63+.199*i,-5.24,
                         0.,.73*(i+1)/7,color="floor"))
    return out


def pediment():
    # An arched window is set behind the entry face, not painted over the panel.
    L,R,C=-.84,2.42,.79
    front=-4.385
    foot,crest=6.11,7.83
    waist,rx,h=6.46,.51,.51
    edge=lambda x: crest-(crest-foot)*abs(x-C)/(R-C)
    xs=sorted(set([L,R,C,*[C+rx*cos(i*pi/20) for i in range(21)]]))
    def lower(x):return waist+h*max(0.,1-((x-C)/rx)**2)**.5 if abs(x-C)<=rx+1e-8 else foot
    roofend=-1.52
    out=[
        mesh("pediment-roof-west","roof",[(L-.17,front-.22,foot),(C,front-.22,crest+.1),(C,roofend,crest-.13),(L-.17,roofend,foot+.02)],[(0,1,2,3)],color="shingle"),
        mesh("pediment-roof-east","roof",[(R+.17,front-.22,foot),(C,front-.22,crest+.1),(C,roofend,crest-.13),(R+.17,roofend,foot+.02)],[(3,2,1,0)],color="shingle"),
        block("pediment-return-left","wall",L,L+.12,front,-3.72,6.11,6.39,color="siding"),
        block("pediment-return-right","wall",R-.12,R,front,-3.72,6.11,6.39,color="siding"),
    ]
    for j,(a,b) in enumerate(zip(xs,xs[1:])):
        xa,xb=lower(a),lower(b)
        if b<=C-rx+1e-8 or a>=C+rx-1e-8:xa=xb=foot
        out.append(mesh(f"pediment-face-{j}","gable",
                        [(a,front,xa),(b,front,xb),(b,front,edge(b)),(a,front,edge(a))],
                        [(0,1,2,3)],color="siding"))
    out.append(block("pediment-sill","trim",C-rx-.16,C+rx+.16,front-.10,front+.18,foot,waist,color="trim",stage=6))
    for j in range(20):
        def arc(i):return C+rx*cos(i*pi/20),waist+h*sin(i*pi/20)
        (x,z),(X,Z)=arc(j),arc(j+1)
        out.append(mesh(f"pediment-arch-reveal-{j}","trim",[(x,front,z),(X,front,Z),(X,front+.21,Z),(x,front+.21,z)],
                        [(0,1,2,3)],color="trim"))
        xw,zw=C+(x-C)*1.23,waist+(z-waist)*1.23
        Xw,Zw=C+(X-C)*1.23,waist+(Z-waist)*1.23
        out.append(mesh(f"pediment-arch-frame-{j}","trim",[(x,front-.025,z),(X,front-.025,Z),(Xw,front-.025,Zw),(xw,front-.025,zw)],[(0,1,2,3)],color="trim",stage=6))
        out.append(mesh(f"pediment-arch-window-{j}","window",[(C,front+.215,waist),(x,front+.215,z),(X,front+.215,Z)],[(0,1,2)],color="glass"))
    return out


def replace_assemblies(prior,triplet=("turret","porch","pediment")):
    groups={"turret":("polygonal-turret","turret-"),"porch":("porch-",),
            "pediment":("front-pediment","pediment-roof-","front-arch")}
    model=deepcopy(prior)
    source="Incoming guided baseline before deducing actual component identity"
    state=dict(id="freiwald-prior",components=model["meshes"],works=[
        work({"turret":"corner_turret","porch":"wrap_porch","pediment":"roof_gable"}[name],name,
             "single inherited composition",[
              component("prior-shape","envelope",[m["id"] for m in model["meshes"]
                  if m["id"].startswith(groups[name])],source=source)],[],source)
        for name in triplet])
    factory={"turret":lambda:turret(-4.02,-4.04,1.05),"porch":porch,"pediment":pediment}
    designs={k:factory[k]() for k in triplet}
    binding=describe({"meshes":[p for variants in designs.values() for p in variants]})
    for i,k in enumerate(("turret","porch","pediment")):
        if k not in triplet:
            continue
        declaration=binding[i]
        state=rebuild_work(state,declaration["id"],{**declaration,"meshes":designs[k]},
                          locked_meshes=tuple(m["id"] for m in prior["meshes"] if
                              not m["id"].startswith(tuple(p for g in groups.values() for p in g))),
                          candidate_id=f"freiwald-rebuild-{k}")
    model["meshes"]=state["components"]
    return model


def describe(m):
    ids=[x["id"] for x in m["meshes"]]
    def local(q):return [i for i in ids if q(i)]
    def pre(prefix,role,source,occ="solid",orientation=None):
        return component(prefix,role,local(lambda i:i.startswith(prefix)),source=source,
                         occupied=occ,orientation=orientation)
    a="P1/P2/P3, relus visuellement : corps facetté, vitrages en deux rangs et coiffe indépendante"
    b="P1/P2/P4, relus visuellement : auvent continu, poteaux jumelés et fond en retrait"
    c="P1/P3/P4, relus visuellement : tympan, arcade et deux rampants devant la toiture principale"
    return [
        work("corner_turret","turret","faceted_fenestrated_stack",[
            component("shell","wall",local(lambda i:i.startswith("turret-facet") and "-wall-" in i or
                          i.startswith("turret-facet") and i.endswith(("-0","-1")) and "-frame-" not in i),
                      source=a,orientation=[0,0,1]),
            component("windows","window",local(lambda i:i.startswith("turret-facet") and i.endswith("-pane")),source=a,occupied="surface"),
            component("frame","trim",local(lambda i:i.startswith("turret-facet") and "-frame-" in i),source=a,occupied="surface"),
            pre("turret-cap","roof",a),pre("turret-course","trim",a)],
             [("shell","windows","hosts"),("turret-cap","shell","covers"),("turret-course","shell","bounds"),("frame","windows","bounds")],a),
        work("wrap_porch","porch","platform_air_canopy_and_pairs",[
            pre("porch-floor","floor",b),pre("porch-roof","roof",b),
            component("pillars","post",local(lambda i:i.startswith(("porch-post","porch-plinth"))),source=b,orientation=[0,0,1]),
            pre("porch-cornice","trim",b),pre("porch-entry-step","stair",b),
            component("aisle","circulation",source=b,occupied="free")],
             [("pillars","porch-floor","founded_on"),("pillars","porch-roof","supports"),
              ("porch-entry-step","porch-floor","approaches"),
              ("porch-floor","aisle","bounds"),("porch-roof","aisle","covers"),("porch-cornice","porch-roof","bounds")],b),
        work("roof_gable","pediment","independent_transverse_roof_with_arch",[
            pre("pediment-roof","roof",c),pre("pediment-return","wall",c),
            pre("pediment-face","gable",c,"surface"),
            component("arch","opening",local(lambda i:i.startswith(("pediment-arch-reveal-","pediment-arch-frame-"))),source=c,occupied="surface"),
            pre("pediment-arch-window","window",c,"surface"),pre("pediment-sill","trim",c)],
             [("pediment-face","arch","hosts"),("pediment-roof","pediment-face","covers"),
              ("pediment-return","pediment-roof","joins"),("arch","pediment-arch-window","bounds"),("pediment-sill","arch","bounds")],c)
    ]


def experiment(out, blind):
    spec=json.loads((PROGRESSIVE/"freiwald_reviewed.json").read_text())
    prior=actual(spec)
    raw=json.loads(blind.read_text())
    save(raw,out/"automatic"/"model.json")
    save(prior,out/"previous-guided"/"model.json")
    revised=replace_assemblies(prior)
    revised["hierarchy"]=build_hierarchy(revised,describe(revised))
    save(revised,out/"reassembled"/"model.json")
    m=deepcopy(revised)
    m["meshes"].append(block("wrong-filled-recess","wall",-4.70,.47,-4.93,-3.78,.74,2.86,color="siding"))
    save(m,out/"solid-control"/"model.json")
    stages={x["id"]:int(x.get("stage",6 if x["role"]=="trim" else
            1 if x["role"] in ("roof","gable") else 3 if x["role"] in ("window","door") else 2)) for x in revised["meshes"]}
    checkpoints(revised,stages,out/"reassembled-stages")
    # Camera-neutral segment checks, not matched photographic depths.
    regions=[((-5.80,y,z),(-4.20,y,z)) for y in (-4.65,-4.49,-4.25) for z in (1.1,1.8)]
    simpler=[((x,-5.53,z),(x,-4.16,z)) for x in (-4.0,-3.20,-1.20) for z in (1.1,1.8)]
    report={"origin":"direct visual interpretation, not blind inference", "component_counts":{},
            "hierarchy":revised["hierarchy"], "rebuild_api":"rebuild_work",
            "separate_from_automatic":True,"unknowns":["depth and exact back connection",
            "support load path at the underside of horizontal turret band","non-frontal fenestration","camera pose"],
            "checks":{"front_open":topology_checks(revised,simpler),"front_solid":topology_checks(m,simpler),
                      "corner_open":topology_checks(revised,regions)},
            "replaced_count":len(set(x["id"] for x in prior["meshes"])-set(x["id"] for x in revised["meshes"])),
            "unchanged_meshes":sum(x in prior["meshes"] for x in revised["meshes"])}
    for k in ("turret","porch","pediment"):
        report["component_counts"][k]=sum(x["id"].startswith(k+"-") for x in revised["meshes"])
    (out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path);p.add_argument("blind",type=Path)
    a=p.parse_args();r=experiment(a.out,a.blind)
    print(json.dumps({k:v for k,v in r.items() if k!="hierarchy"},ensure_ascii=False,indent=2))
