"""Guided, local exterior hypothesis following the untouched Wall House 2 blind run."""
from __future__ import annotations

import argparse
from copy import deepcopy
from math import cos, sin, pi
from pathlib import Path
import json

from public_work_geometry import (band, block, build_hierarchy, checkpoints, component,
                             mesh, prism, regular, save, topology_checks, work)

GREY=[.57,.58,.56]
YELLOW=[.86,.55,.09]
PINK=[.76,.66,.65]
LAVENDER=[.62,.65,.74]
GREEN=[.48,.57,.45]
ORANGE=[.66,.25,.16]
GLASS=[.32,.52,.62]
TRIM=[.79,.81,.81]


def rounded_rectangle(cx,cy,w,d,r,steps=6):
    pts=[]
    for j,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for i in range(steps+1):
            t=(j+i/steps)*pi/2
            pts.append((cx+sx*(w/2-r)+r*cos(t),cy+sy*(d/2-r)+r*sin(t)))
    return pts


def upper_outline():
    # The long window line is horizontal in this variant; a change in plan
    # curvature plus perspective accounts for the projected apparent rise.
    points=[(-.9,-.38),(5.6,-.38),(5.65,-2.14),(5.64,-2.58),(5.53,-2.97),
            (5.28,-3.18),(4.83,-3.19),(4.33,-3.24),(3.86,-3.41),(3.42,-3.66),
            (2.99,-4.08),(2.61,-4.40),(2.15,-4.55),(1.54,-4.59),(.95,-4.49),
            (.40,-4.25),(-.10,-3.92),(-.40,-3.55),(-.62,-3.13),(-.72,-2.62),(-.90,-2.02)]
    return list(reversed(points))


def pavilion(key, outline, z,Z,color,glazing_segments,*,cap=True):
    """Assemble separate floors, exterior fragments, inset glazing and frames."""
    # The experimental points are star-shaped; use separate triangles so the
    # wavy frontage does not get a renderer-dependent false fan.
    # Split the slab about a point in the shared kernel for these outlines.
    mid=(sum(x for x,_ in outline)/len(outline),sum(y for _,y in outline)/len(outline))
    out=[mesh(key+"-underside","floor",[(x,y,z) for x,y in outline]+[(*mid,z)],
        [(len(outline),(i+1)%len(outline),i) for i in range(len(outline))],color=color,stage=2)]
    if cap:
        out.append(mesh(key+"-cover","roof",[(x,y,Z) for x,y in outline]+[(*mid,Z)],
            [(len(outline),i,(i+1)%len(outline)) for i in range(len(outline))],color=color,stage=1))
    wlo=z+.34*(Z-z); whi=z+.59*(Z-z)
    for i,(a,b) in enumerate(zip(outline,outline[1:]+outline[:1])):
        keyi=f"{key}-surface-{i:02d}"
        if i not in glazing_segments:
            out.append(band(keyi,"wall",a,b,0,1,z,Z,color=color,stage=2));continue
        for n,(s,t,A,B) in enumerate(((0,1,z,wlo),(0,1,whi,Z),(0,.035,wlo,whi),(.965,1,wlo,whi))):
            out.append(band(f"{keyi}-wall-{n}","wall",a,b,s,t,A,B,color=color,stage=2))
        out.append(band(keyi+"-glazing","window",a,b,.01,.99,wlo,whi,.028,color=GLASS,stage=3))
        for n,(s,t,A,B) in enumerate(((0,1,wlo,wlo+.027),(0,1,whi-.027,whi),(.960,1,wlo,whi))):
            out.append(band(f"{keyi}-frame-{n}","trim",a,b,s,t,A,B,-.015,color=TRIM,stage=6))
    return out


def shell(rise):
    out=[]
    out.append(block("pavilion-screen","wall",-4.6,6.35,-.18,.18,0,8.94,color=GREY,stage=2))
    knots=upper_outline()
    # Exclude side/back planes: continuous glaze only along exposed curvature.
    out+=pavilion("upper",knots,4.50,7.61,YELLOW,
                  [i for i,(a,b) in enumerate(zip(knots,knots[1:]+knots[:1])) if max(a[1],b[1])<-.80])
    mid=rounded_rectangle(2.16,-2.07,5.63,3.54,1.10)
    bottom=rounded_rectangle(2.06,-2.22,5.75,3.20,.69)
    for i,(ring,z,Z,col) in enumerate(((bottom,0,1.86,GREEN),(mid,2.11,4.24,PINK))):
        patches=pavilion(("base","middle")[i],ring,z,Z,col,list(range(11,24)),cap=True)
        for q in patches:
            if i==1 and max(a[0] for a in q["vertices"])>3.75 and q["role"]=="wall":q["color"]=LAVENDER
        out+=patches
    # Narrow returns touch the opaque plane; photo perspective doesn't expose
    # the complete route through it. Keep the hypothesized cuts unknown.
    for i,(z,Z) in enumerate(((.30,1.97),(2.44,4.03),(5.09,6.69))):
        out.append(block(f"lobby-link-{i}","window",1.3,3.92,-.62,-.18,z,Z,color=GLASS))
    for i,(z,Z) in enumerate(((1.86,2.11),(4.24,4.50))):
        for j,(x,y) in enumerate(((.72,-2.94),(3.53,-3.03),(4.70,-1.62))):
            out.append(prism(f"spacer-{i}-{j}","support",regular(x,y,.23,12),z,Z,color=GREY))
    out.append(prism("vertical-utility-core","wall",regular(4.44,1.18,.75,24),0,7.6,color=GREY,stage=2))
    # Secondary orange pavilion, suspended above visible grass. Exact support
    # count, stair and interior unknown.
    far=rounded_rectangle(3.76,10.73,4.54,4.26,1.06)
    out+=pavilion("orange",far,2.38,6.66,ORANGE,[1,2,7,8,9,10,11,12])
    out.extend([block("orange-support-east","support",4.58,5.10,10.68,11.44,0,2.38,color=GREY),
                block("orange-support-west","support",2.32,2.99,10.68,11.48,0,2.38,color=ORANGE)])
    # Linear access wing, standing apart from the orange pavilion until the rear
    # connection. Raised span + slanted cheek, not a solid block.
    x0,x1=4.88,6.54;y0,y1=1.79,11.62
    out.extend([block("bridge-span","beam",x0,x1,y0,y1,2.17,4.27,color=GREY),
                block("bridge-core","wall",x0,x1,1.47,2.67,0,2.17,color=GREY),
                block("bridge-middle-pier","support",x0,x1,7.27,7.64,0,2.17,color=GREY),
                block("bridge-end-core","wall",x0,x1,10.56,11.62,0,2.17,color=GREY),
                block("bridge-link-to-orange","beam",3.42,x0,9.52,10.46,2.7,3.85,color=GREY),
                block("bridge-end-door","door",5.21,6.19,y1,y1+.023,.09,1.86,color=[.34,.40,.44],stage=3),
                block("bridge-end-window","window",5.30,6.20,y1,y1+.023,2.95,3.78,color=GLASS,stage=3)])
    z=[(10.55,0),(10.55,2.17),(8.33,2.17)]
    out.append(mesh("bridge-slanted-cheek","wall",[(x,y,h) for x in (x0,x1) for y,h in z],
                    [(2,1,0),(3,4,5),(0,1,4,3),(1,2,5,4),(2,0,3,5)],color=GREY))
    if rise:
        out.append(mesh("bridge-tilted-roof","roof",[(x0,y0,4.27),(x1,y0,4.27),(x1,y1,4.27+rise),(x0,y1,4.27+rise),
                        (x0,y1,4.27),(x1,y1,4.27)],[(0,1,2,3),(0,3,4),(1,5,2),(4,3,2,5)],color=GREY,stage=4))
    return out


def identify(m):
    ids=[x["id"] for x in m["meshes"]]
    pro="P1/P2 confirm separation of stacked colored masses from screen and narrow gaps; geometry provisional."
    back="P3/P4/P5 public photographs show ground visible under raised masses; rear reach unknown."
    groups=[]
    for p,label,source in (("upper","raised_curvilinear_room",pro),("middle","fenestrated_room_on_spacers",pro),
                           ("orange","raised_rounded_pavilion",back)):
        def picks(substr):
            return [i for i in ids if i.startswith(p+"-") and substr in i]
        groups.append(work(p,"volume",label,[
            component("shell","wall",picks("-wall-")+[q for q in picks("-surface-") if q.count("-")==2],source=source),
            component("band","window",picks("-glazing"),source=source,occupied="surface"),
            component("cap","roof",picks("-cover"),source=source),
            component("floor","floor",picks("-underside"),source=source),
            component("underside","space_under",source=source,occupied="free")],
            [("shell","band","hosts"),("cap","shell","covers"),("floor","underside","covers")],source))
    groups.append(work("access-wing","passage","raised_access_wing_with_ground_openings",[
        component("span","beam",["bridge-span"],source=back,orientation=[0,1,0]),
        component("cheeks","support",["bridge-middle-pier","bridge-end-core","bridge-slanted-cheek"],source=back),
        component("opening","space_under",source=back,occupied="free")],
        [("cheeks","span","supports"),("span","opening","covers"),("cheeks","opening","bounds")],back))
    return groups


def experiment(out, automatic):
    initial=json.loads(automatic.read_text())
    save(initial,out/"automatic"/"model.json")
    spec=dict(width=12.,depth=18.,height=8.94,roof={"kind":"flat","rise":0})
    m=dict(id="screen_and_separated_lobes",spec=spec,meshes=shell(0.))
    relations=[dict(source="access-wing",target="orange",relation="approaches",status="assumed",
                    evidence=["P3/P4 overlap a span with the raised pavilion; doorway depth hidden."])]
    m["hierarchy"]=build_hierarchy(m,identify(m),work_links=relations)
    save(m,out/"guided"/"model.json")
    checkpoints(m,{x["id"]:x["stage"] for x in m["meshes"]},out/"guided-stages")
    variant={**m,"id":"alternate_local_roof_rise","meshes":shell(.89)}
    save(variant,out/"inclined-alternative"/"model.json")
    negative=deepcopy(m)
    negative["meshes"].extend([block("span-filled","wall",4.88,6.54,3.,7.,0,2.17,color=GREY),
                               block("orange-undercroft-filled","wall",1.84,5.62,9.52,11.76,0,2.38,color=ORANGE)])
    save(negative,out/"filled-control"/"model.json")
    rays=[((7.2,y,z),(4.2,y,z)) for y in (3.4,4.3,6.7) for z in (.6,1.22)]
    orange_rays=[((x,12.,z),(x,9.55,z)) for x in (3.13,3.73,4.36) for z in (.6,1.2)]
    ids=["bridge-span","pavilion-screen","orange-cover","upper-cover"]
    report={"origin":"P1-P5 direct visual interpretation after blind input freeze",
            "model_count":len(m["meshes"]),"alternative":"Raised wing slope could be a perspective effect. Neither slope is measured.",
            "diagnostic":{"held_segment":"Programmatic local controls guided by visible grass/sky, not metric/photogrammetric truth.",
              "span_open":topology_checks(m,rays),"span_filled":topology_checks(negative,rays),
              "orange_open":topology_checks(m,orange_rays),"orange_filled":topology_checks(negative,orange_rays)},
            "proportion_review":{"source":"Approximate same-view visible colored tier heights checked in P1 and P2; perspective and occlusion remain.",
               "rough_photo_shares":[[.44,.30,.26],[.47,.29,.24]],
               "first_model_shares":[.386,.331,.282],"revised_model_shares":[.438,.300,.262],
               "order":"upper / middle / lower; excludes air gaps; not metre estimates"},
            "horizons":[x for x in ids if x in {q["id"] for q in m["meshes"]}],
            "limits":["No global camera registration","No hidden interiors or structural safety certification",
                      "Different window openings and missing site vegetation remain","Gallery thumbnail exposed a white display model unintentionally; comparing detailed geometry is not blind."],
            "hierarchy":m["hierarchy"]}
    (out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("automatic",type=Path)
    a=p.parse_args();r=experiment(a.out,a.automatic)
    print(json.dumps({k:v for k,v in r.items() if k!="hierarchy"},ensure_ascii=False,indent=2))
