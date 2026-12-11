"""Reconstruct in a fresh directory from RGB and optionally photo annotations.

No import from pre-existing Bliesgau builders. This entry point reads only
JPEGs and an optional schema of image witnesses and explicit hypotheses.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import cv2 as cv
import numpy as np
from brickhouse.vision.photo_continuity import Trace, continuity, repeated_offsets, roof_fit, scale_intersection

def primitive(id, role, vertices, faces, status="assumed"):
    return {"id":id,"role":role,"status":status,"vertices":vertices,"faces":faces,
            "color": COLORS.get(role, (.47,.43,.38))}
COLORS={"wall":(.46,.395,.325), "roof":(.56,.57,.55), "floor":(.55,.51,.44),
        "beam":(.35,.28,.21), "support":(.57,.54,.49),"platform":(.63,.49,.33),
        "door":(.60,.43,.27),"window":(.28,.43,.47),"unknown":(.31,.41,.26)}
BOX=[[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]]

def box(id,role,x0,x1,y0,y1,z0,z1,status="assumed"):
    assert x0<x1 and y0<y1 and z0<z1, id
    return primitive(id, role, [[x,y,z] for z in (z0,z1) for x,y in
                                [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]],BOX,status)

def roof(id,x0,x1,y0,y1,z0,z1):
    return primitive(id,"roof",[[x,y,z+off] for off in (-.055,0) for x,y,z in
                     [(x0,y0,z0),(x1,y0,z0),(x1,y1,z1),(x0,y1,z1)]],BOX)

def face_wall(id,x0,x1,y,z0,z1,doors):
    # Break the wall around each actual curved/rectangular opening instead of
    # painting on a solid wall. The glazing gets its own editable solids.
    out=[]; bound=x0
    for i,(l,r,b,t,role) in enumerate(sorted(doors)):
        if not (bound<l<r<x1 and z0<=b<t<z1):
            raise ValueError(f"{id}: aperture outside the wall or overlap")
        out.append(box(f"{id}-pier-{i}","wall",bound,l,y-.025,y+.025,z0,z1))
        if z0<b: out.append(box(f"{id}-under-{i}","wall",l,r,y-.025,y+.025,z0,b))
        out.append(box(f"{id}-over-{i}","wall",l,r,y-.025,y+.025,t,z1))
        out.append(box(f"{id}-{role}-{i}",role,l+.015,r-.015,y-.009,y+.009,b+.007,t-.007,"deduced"))
        for j,u in enumerate([l,(l+r)/2,r-.022]):
            out.append(box(f"{id}-frame-{i}-{j}","beam",u,u+.022,y-.032,y+.032,b,t,"deduced"))
        bound=r
    out.append(box(f"{id}-end","wall",bound,x1,y-.025,y+.025,z0,z1))
    return out

def jpeg_scan(path):
    img=cv.imread(str(path),cv.IMREAD_GRAYSCALE)
    if img is None: raise ValueError("unreadable image")
    lines=cv.createLineSegmentDetector(cv.LSD_REFINE_STD).detect(img)[0]
    segs=[] if lines is None else [list(map(float,x[0])) for x in lines if np.linalg.norm(x[0][2:]-x[0][:2])>=18]
    return {"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"shape":img.shape,"segments":segs}

def line_support(segments, points, *, distance=4., angle_cos=.97):
    a,b=np.array(points, float); v=b-a; length=np.linalg.norm(v)
    if length==0: raise ValueError("zero-length witness")
    u=v/length; n=np.array([-u[1],u[0]]); hits=[]
    for row in segments:
        p,q=np.array(row,float).reshape(2,2); w=q-p
        if abs(w@u)/max(np.linalg.norm(w),1e-8)<angle_cos:
            continue
        if max(abs((p-a)@n),abs((q-a)@n))>distance:
            continue
        s,t=sorted(((p-a)@u,(q-a)@u))
        cover=min(t,length)-max(s,0)
        if cover>0: hits.append(cover/length)
    return round(max(hits,default=0),3)

def guides(sample, photos):
    a=sample["annotations"]
    if any(v["view"] not in photos for v in a.values()):
        raise ValueError("an annotation does not match an input photo")
    t=lambda v,k,p=0: Trace(v["view"],v["plane"],tuple(map(tuple,v[k])),v.get("contact_visible",True))
    g,h,p=a["high_door"],a["low_door"],a["beam_post"]
    edges=[Trace(a["stair"]["view"],a["stair"]["plane"],tuple(map(tuple,s))) for s in a["stair"]["edges"]]
    stairs=repeated_offsets(edges,tangent=(1,0),gravity=(0,-1),tolerance=.31)
    stair_side=line_support(photos[a["stair"]["view"]]["segments"],[(265,356),(312,333)],distance=4.)
    # Only the endpoints of supplied roles are tested. The automatic trace detector
    # may reject a real detail (minimum segment length), and does not name objects.
    line_checks={key:line_support(photos[row["view"]]["segments"],row[k])
                 for key,row,k in (("G13 door threshold",g,"edge"),("G13 deck join",g,"deck"),
                                    ("G09 outer beam",p,"beam"),("G08 partial ridge",a["roof"],"ridge"))}
    return {"high_threshold":continuity(t(g,"edge"),t(g,"deck"),shared_depth=True,sigma=4),
            "low_threshold":continuity(t(h,"edge"),t(h,"deck"),shared_depth=False,sigma=4),
            "post_beam":continuity(t(p,"beam"),t(p,"post_top"),shared_depth=True,sigma=4),
            "stair":stairs,"stair_oblique_line":stair_side,"line_coverage":line_checks,
            "roof_slope_comparison":roof_fit([]),
            "scale":scale_intersection([("door",1,1.9,2.2,True),
                    ("stair",(stairs.get("rise",9))/max(1,a["garden"]["door_y"][1]-a["garden"]["door_y"][0]),
                    .145,.190,False)])}

def assemble(sample, evidence):
    p=sample["scene_hypotheses"]; a=sample["annotations"]
    w,d=p["width"],p["depth"]; L,R=-w/2,w/2
    g,st=-d/2,d/2; gy=g-p["gallery_depth"]; ty=g-p["projected_side_wing_depth"]
    b=L+w*p["abri_end_fraction"]; tip=L+w*p["terrace_start_fraction"]; E=p["eave_height"]
    stair_edges=evidence["stair"].get("count_visible_edges",0)
    # Interior view establishes the ordering. Visible edge count is a lower
    # bound, not a proof of all the rises; model provisionally uses three.
    nominal_riser=median(p["nominal_stair_riser_per_door"])
    drop=-len(a["interior_stair"]["visible_nosing_y_approx"])*nominal_riser
    deck_low=drop  # explicit reversible assumption, reported below
    high=0.; grade=-p["relief_ground"]
    m=[]; phases={}
    def add(*items):m.extend(items)
    def take(n):phases[n]=list(m)
    add(box("high-floor","floor",b,tip,g,st,-.09,0),box("low-floor","floor",tip,R,ty+.43,st,drop-.09,drop))
    ridge=E+p["roof_rise"]
    gradient=(ridge-E)/abs(gy)
    add(roof("street-roof",L-.13,R+.13,0,st+.11,ridge,E),
        roof("garden-roof-gallery",L-.13,tip,gy,.003,E,ridge),
        roof("garden-roof-deep-wing",tip,R+.13,ty,.003,ridge+gradient*ty,ridge))
    take(1)
    add(box("street-grade-approx","unknown",L-.6,R+.6,st,st+1.6,-.21,-.19),
        primitive("orchard-terrain-provisional","unknown",[(L-1,ty-1,grade-.17),(R+1,ty-1,grade-.30),
               (R+1,g+.15,grade-.15),(L-1,g+.15,grade)],[[0,1,2,3]],"unknown"),
        box("closed-end-near-abri","wall",L,L+.045,g,-.56,-.075,E),
        box("study-end","wall",R-.045,R,g,st,drop,E))
    # G10 shows a circular opening, exact host end dimensions were not visible.
    # Split the study end into bands and run chord cutouts to make a real hole.
    m.pop()
    y0,z0,rad=.18,.58,.34
    n=14
    def end(id,aa,bb,cc,dd):
        if dd>cc and bb>aa:add(box(id,"wall",R-.045,R,aa,bb,cc,dd))
    def ring():
        iris=[]
        for i in range(28):
            tt=2*np.pi*i/28
            iris.append([R-.013,y0+rad*np.cos(tt),z0+rad*np.sin(tt)])
        return primitive("oculus-glazing","window",iris,[list(range(28))],"deduced")
    end("end-lower",g,st,drop,z0-rad);end("end-upper",g,st,z0+rad,E)
    for i in range(n):
        low=z0-rad+2*rad*i/n; highz=low+2*rad/n
        rr=max(0,rad**2-(((low+highz)/2)-z0)**2)**.5
        end(f"oculus-left-{i}",g,y0-rr,low,highz);end(f"oculus-right-{i}",y0+rr,st,low,highz)
    for name,xa,xb in [("abri",L,L+.034),("study",R-.034,R)]:
        add(primitive(f"gable-{name}","wall",[[xa,g,E],[xa,0,ridge-.055],[xa,st,E],
                    [xb,g,E],[xb,0,ridge-.055],[xb,st,E]],[[0,1,2],[5,4,3],[0,3,4,1],[1,4,5,2],[2,5,3,0]]))
    take(2)
    def aperture(pair,z,delta,role):
        c,s=pair; return (L+w*(c-s/2),L+w*(c+s/2),z,z+delta,role)
    garden=[aperture(o,0,1,"window") for o in p["garden_openings"]]
    street=[aperture(o,.53,.27,"window") for o in p["street_openings"]]
    st_entry=aperture(p["street_entry"],0,1,"door")
    # street has an unfilled porch bay to the left, its glazed entry assembly separate
    add(*face_wall("street",b,R,st,0,E,street+[st_entry]),*face_wall("gallery",b,tip,g,0,E,garden))
    lowedge=ty+.43
    add(*face_wall("salon",tip,R,lowedge,drop,ridge+gradient*lowedge-.08,
                  [(tip+.13,R-.18,drop,drop+.92,"window")]),ring(),
        box("abri-partition","wall",b-.034,b,-.55,st,grade,E),
        box("abri-back-wall","wall",L,b,-.59,-.55,grade,E))
    take(3)
    add(box("gallery-deck","platform",b,tip,gy,g+.005,-.07,0.0,"deduced"),
        box("salon-deck","platform",tip,R,ty,lowedge+.01,deck_low-.065,deck_low,"assumed"),
        box("abri-floor","floor",L,b,-.55,st,grade+.18,grade+.24))
    step_x=tip
    if stair_edges>=3:
        for i in range(stair_edges):
            z=deck_low-(stair_edges-i)*nominal_riser
            add(box(f"orchard-step-{i+1}","platform",step_x-(stair_edges-i)*.15,
                    step_x-(stair_edges-1-i)*.15,ty+.03,gy+.13,grade-.30,z,"deduced"))
    for i in range(len(a["interior_stair"]["visible_nosing_y_approx"])):
        z=drop+nominal_riser*(i+1)
        add(box(f"interior-step-{i+1}","platform",tip+.10-(i+1)*.14,tip+.10-i*.14,st-.74,st-.22,drop-.05,z,"deduced"))
    take(4)
    for i,x in enumerate(np.linspace(b+.06,tip-.055,5)):
        add(box(f"gallery-blade-{i}","support",x-.065,x+.065,gy+.035,g+.01,grade-.07, -.069),
            box(f"gallery-post-{i}","beam",x-.023,x+.023,gy+.035,gy+.087,0,E-.055,"deduced"))
    for i,x in enumerate([tip+.05,R-.07]):
        add(box(f"lower-blade-{i}","support",x-.049,x+.049,ty+.04,lowedge+.01,grade-.12,deck_low-.065),
            box(f"lower-post-{i}","beam",x-.026,x+.026,ty+.034,ty+.082,deck_low,ridge+gradient*ty-.055,"deduced"))
    for i,x in enumerate([L+.06, L+.46*(b-L), b-.075]):
        add(box(f"abri-post-{i}","beam",x-.026,x+.026,st-.05,st+.002,grade+.24,E-.052,"deduced"))
    # G01/G12 show a shadowed backing behind, not through-visibility
    # beneath the whole gallery. Its depth and buried contact are unknown.
    add(box("recessed-base-gallery","support",b,tip,g+.065,g+.18,grade-.10,-.071,"assumed"),
        box("base-below-street","support",b,R,st-.060,st+.026,-.20,0,"assumed"))
    take(5)
    add(box("gallery-edge-beam","beam",b,tip,gy+.03,gy+.091,E-.10,E-.052,"deduced"),
        box("wing-edge-beam","beam",tip,R,ty+.025,ty+.089,ridge+gradient*ty-.10,ridge+gradient*ty-.050,"deduced"))
    for i,x in enumerate(np.arange(b+.10,tip,.239)):
        r0, r1=gy+.05,g
        z=ridge+gradient*r0
        add(primitive(f"rafter-{i}","beam",[[xx,y,ridge+gradient*y+zoff] for zoff in (-.085,-.055)
                for xx,y in ((x,r0),(x+.022,r0),(x+.022,r1),(x,r1))],BOX))
    for i,x in enumerate(np.linspace(b+.04,tip-.055,5)[:-1]):
        nxt=np.linspace(b+.06,tip-.055,5)[i+1]
        add(box(f"gallery-rail-{i}","beam",x,nxt,gy+.06,gy+.085,.43,.455,"assumed"),
            box(f"gallery-bench-{i}","platform",x+.05,nxt-.05,gy+.073,gy+.24,.19,.215,"assumed"))
    # Street facade photo includes a glazed fixed leaf beside the entry.
    for obj in m:
        if obj["id"]=="street-door-2":
            obj["color"]=(.42,.49,.45)
    take(6)
    return {"spec":{"width":w,"depth":d,"height":E,"roof":{"rise":.5}},
            "phases":phases,"relation_assumptions":{"interior_low":drop,"gallery":high,"terrace_low":deck_low,
             "ground":grade,"longitudinal_stair":"inferred from exposed step-edge progression",
             "low_threshold_flush":"assumed (contact was not sufficiently visible)",
             "roof_slope":"same slope hypothesis; not registered","nominal_dimensions_only":True}}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("photos",type=Path);parser.add_argument("out",type=Path);parser.add_argument("--photo-guide",type=Path)
    opt=parser.parse_args(); opt.out.mkdir(parents=True,exist_ok=True)
    photos={p.stem:jpeg_scan(p) for p in sorted(opt.photos.glob("*.jpg"))}
    if not photos: raise SystemExit("No JPEGs")
    report={"origin":"RGB JPEGs without plans, EXIF camera data or old models",
            "photo_summary":{k:{**{i:j for i,j in v.items() if i!='segments'},
                                   "segments_ge_18px":len(v['segments'])} for k,v in photos.items()}}
    if opt.photo_guide:
        sample=json.loads(opt.photo_guide.read_text())
        data=guides(sample,photos); scene=assemble(sample,data)
        report.update(mode="photo_witness_guided",geometry_created=True,measurements=data,
                      relation_assumptions=scene["relation_assumptions"])
        for n, meshes in scene["phases"].items():
            (opt.out/f"phase-{n}.json").write_text(json.dumps({"spec":scene["spec"],"meshes":meshes},indent=1))
    else:
        report.update(mode="raw_rgb",geometry_created=False,
                      reason="segments do not identify surface roles, same-depth relations, or shared 3D")
    (opt.out/"inference.json").write_text(json.dumps(report,indent=2))

if __name__=="__main__":main()
