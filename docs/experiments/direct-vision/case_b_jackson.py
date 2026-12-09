"""Direct visual reconstruction from the five frozen LoC Jackson House images.

Run from repository with PYTHONPATH=backend python .../case_b_jackson.py OUT.
Coordinates are ratios in arbitrary units; no historic drawings or cotes read.
"""
from argparse import ArgumentParser
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"architectural-reasoning"))
from public_guided import obs, part, wedge, opening, work, link
from brickhouse.vision.architectural_program import execute_program
from brickhouse.vision.building_mass import write_obj


def program(revision):
    observations=[
        obs("long-eave",1,"roof","Broad elevation, straight eave, dark ridge behind it; narrow gable turns away at left.","south"),
        obs("front-bays",1,"window","Read three upper sash bays between branches and two lower bays before canopy; dark center door, last bays screened by leaves.","south"),
        obs("front-canopy",1,"roof","Small peaked awning over the eave facade door, with dark diagonal wall brackets and no column trace.","south"),
        obs("front-base",1,"terrain","Stone base and a low stepped path through long grass; grade not measured.","south"),
        obs("north-roof",2,"roof","Narrow blank gable on the other end; short eave returns, not a second roof.","east"),
        obs("north-lights",2,"opening","One small lower square to photo left; two higher narrow lights on right, aligned vertically.","east"),
        obs("side-gable",3,"roof","Near-frontal gable, continuous diagonal rims, two short horizontal returns and a tiny central dark vent.","west"),
        obs("side-row",3,"opening","Three closely spaced upper sash lights; lower two tall sash and a broad left entry with sill below them.","west"),
        obs("side-base",3,"terrain","Foot of wall is masked by grass; the entry has local stone approach, not a full-width platform.","west"),
        obs("rear-long",4,"wall","Two distinct upper sash and three short lower lights on an eave wall. Tree obscures upper left; visible low lights at about .09/.39/.69 of façade and a cellar vent around .29.","north"),
        obs("rear-low",4,"opening","A dark, small rectangle low in the stone base.","north"),
        obs("side-door-layout",5,"opening","Broad flat projecting head and two tall central glazed leaves between slim subdivided sidelights. Below glass is a solid lower leaf or kick panel.","west"),
        obs("side-steps",5,"terrain","Stone approach has a broad lower nose and narrower upper block/threshold. Grass masks riser edges.","west"),
        obs("behind-tree",4,"wall","Do not model holes behind the left tree as if visible.", "north", status="occluded"),
    ]
    # Local cardinals below differ from real cardinals to align front to -Y.
    width=10.; depth=6.4; h=4.72; rise=1.38 if revision else 1.12
    ops=[]
    def add(key,side,role,u,z,w,H,*e):
        ops.append(opening(key,side,role,u,z,w,H,*e))
    for i,x in enumerate([1.37,3.04,4.87,6.65,8.35]):
        add(f"front-upper-{i}","south","window",x,2.78,.78,1.20,"front-bays" if i<4 else "behind-tree")
    for i,x in enumerate([1.37,3.04,6.65,8.35]):
        add(f"front-lower-{i}","south","window",x,.89,.82,1.36,"front-bays" if i<3 else "behind-tree")
    add("front-entry","south","door",4.87,.31,1.0,1.93,"front-canopy")
    for key,u,z,w,H in (("low",1.82,1.47,.65,.66),("tall",4.34,.88,.79,1.35),("upper",4.34,2.78,.79,1.20)):
        add("north-"+key,"east","window",u,z,w,H,"north-lights")
    for i,y in enumerate([1.23,3.19,5.08]):
        add(f"side-upper-{i}","west","window",y,2.78,.79,1.23,"side-row")
    for i,y in enumerate([3.19,5.08]):
        add(f"side-lower-{i}","west","window",y,.84,.83,1.34,"side-row")
    add("side-entry","west","door",1.24,.39,1.55 if revision else 1.22,1.92,"side-door-layout")
    for i,x in enumerate([2.85,6.65] if revision else [4.75,7.36]):
        add(f"rear-upper-{i}","north","window",x,2.8,.78,1.21,"rear-long")
    for i,x in enumerate([.87,3.90,6.90] if revision else [3.43,5.83,7.86]):
        add(f"rear-low-{i}","north","window",x,.73,.77,1.10 if revision else .70,"rear-long")
    add("rear-cellar","north","window",2.90 if revision else 8.44,.102,.59,.19,"rear-low")
    D=depth/2
    # House thresholds are independent so the side stair can't migrate to the front.
    works=[
        work("front-awning","porch",["front-canopy"],[
            wedge("left-pitch","roof",[-.91,-D-.82,2.35],[-.13,-D+.04,2.77],"x","max","front-canopy",thickness=.075),
            wedge("right-pitch","roof",[-.13,-D-.82,2.35],[.65,-D+.04,2.77],"x","min","front-canopy",thickness=.075),
            part("left-sleeper","beam",[-.87,-D-.76,2.31],[-.76,-D+.03,2.38],"front-canopy"),
            part("right-sleeper","beam",[.49,-D-.76,2.31],[.60,-D+.03,2.38],"front-canopy"),
            *([wedge("left-knee","support",[-.85,-D-.58,1.91],[-.79,-D+.04,2.32],"y","min","front-canopy",thickness=.08),
               wedge("right-knee","support",[.50,-D-.58,1.91],[.56,-D+.04,2.32],"y","min","front-canopy",thickness=.08)] if revision else
              [part("left-post","support",[-.85,-D-.63,0],[-.76,-D-.54,2.35],"front-canopy"),
               part("right-post","support",[.50,-D-.63,0],[.59,-D-.54,2.35],"front-canopy")]),
            part("air-below-awning","free_space",[-.60,-D-.70,.34],[.32,-D-.06,2.26],"front-canopy",shape="void",stage=5),
        ],[link("left-sleeper","left-pitch","supports","front-canopy"),link("right-sleeper","right-pitch","supports","front-canopy")],
          "Wall-held miniature gable over an open approach" if revision else "Trial lightweight porch with two corner posts"),
        work("front-approach","stair",["front-base"],[
            part("tread-low","platform",[-.81,-D-1.10,0],[.55,-D,.14],"front-base"),
            part("tread-high","platform",[-.75,-D-.62,.14],[.49,-D,.31],"front-base"),
        ],[link("tread-high","tread-low","joins","front-base")],"Low masonry treads"),
        work("side-approach","stair",["side-steps","side-door-layout"],[
            part("stone-lower","platform",[-6.05,1.03,0],[-5,2.89,.12],"side-steps"),
            part("stone-middle","platform",[-5.76,1.07,.12],[-5,2.85,.25],"side-steps"),
            part("stone-threshold","platform",[-5.41,1.13,.25],[-5,2.79,.39],"side-steps"),
            part("approach-air","free_space",[-5.91,1.24,.4],[-5.01,2.69,2.14],"side-steps",shape="void",stage=5),
        ],[link("stone-threshold","stone-middle","joins","side-steps"),link("stone-middle","stone-lower","joins","side-steps")],
          "Stepped side-door approach; hidden edge count is not a measurement"),
    ]
    finish=[
        # Thin material strips are a neutral reading of the b&w photos, not paint identification.
        part("gable-vent","window",[-5.026,-.12,5.19],[-5.003,.12,5.44],"side-gable",stage=6),
    ]
    def face_box(k,role,side,u,U,z,Z,prj,e,stage=6):
        if side=="south": lo=[u-5,-D-prj,z]; hi=[U-5,-D+.007,Z]
        elif side=="north": lo=[5-U,D-.007,z]; hi=[5-u,D+prj,Z]
        elif side=="east": lo=[5-.007,u-D,z]; hi=[5+prj,U-D,Z]
        else: lo=[-5-prj,D-U,z]; hi=[-5+.007,D-u,Z]
        return part(k,role,lo,hi,*e,stage=stage)
    for side in ('south','east','north','west'):
        L=width if side in ('south','north') else depth
        # Narrow eave band with short ends on the gable, corner boards on all walls.
        for j,(u,U) in enumerate([(0,.13),(L-.13,L)]):
            finish.append(face_box(f"{side}-corner-{j}","frame",side,u,U,.27,h,.052,["side-gable" if side=="west" else "long-eave"]))
        for j,(u,U) in enumerate([(0,.43),(L-.43,L)] if side in ("west","east") else [(0,L)]):
            finish.append(face_box(f"{side}-cornice-{j}","frame",side,u,U,h-.13,h,.15,["side-gable" if side=="west" else "long-eave"]))
        # Color the visible stone below the siding while leaving measured holes unfilled.
        seg=[(0,L)]
        for op in ops:
            if op["side"]!=side or op["z"]>.29: continue
            a,b=op["u"]-op["width"]/2,op["u"]+op["width"]/2
            seg=[p for l,r in seg for p in ([(l,min(a,r))] if l<a else [])+([(max(b,l),r)] if r>b else []) if p[1]>p[0]+.001]
        for j,(u,U) in enumerate(seg):
            finish.append(face_box(f"{side}-stone-{j}","facing",side,u,U,.002,.29,.032,["front-base"],stage=5))
    for op in ops:
        if op["evidence"]==["behind-tree"]: continue
        k,side,u,w,z=op["id"],op["side"],op["u"],op["width"],op["z"]
        Z=z+op["height"]; a=u-w/2; b=u+w/2; e=op["evidence"]
        frame=.065 if k!="side-entry" else .095
        for n,i,j,l,t,q in [
            ("jamb-l",a-frame,a,z,Z,.068),("jamb-r",b,b+frame,z,Z,.068),
            ("head",a-frame,b+frame,Z,Z+frame,.105),("sill",a-frame,b+frame,z-frame,z,.105)]:
            if l>=0: finish.append(face_box(f"{k}-{n}","frame",side,i,j,l,t,q,e))
        if revision and op["role"]=="window":
            finish.append(face_box(f"{k}-pane","window",side,a+.012,b-.012,z+.012,Z-.012,.009,e))
        if ("upper" in k or "lower" in k or "tall" in k) and op["role"]=="window":
            finish.append(face_box(f"{k}-rail","frame",side,a,b,(z+Z)/2-.024,(z+Z)/2+.024,.024,e))
            for j,t in enumerate((a+w/3,a+2*w/3) if revision else (u,)):
                finish.append(face_box(f"{k}-muntin-{j}","frame",side,t-.018,t+.018,z,Z,.024,e))
            if revision and "upper" in k:
                for j,t in enumerate((z+op["height"]/4,z+3*op["height"]/4)):
                    finish.append(face_box(f"{k}-mini-rail-{j}","frame",side,a,b,t-.012,t+.012,.024,e))
        if k=="front-entry" and revision:
            finish.append(face_box(f"{k}-leaf","door",side,a+.008,b-.008,z+.008,Z-.008,.018,e))
        if k=="side-entry" and revision:
            finish.append(face_box(f"{k}-light","window",side,a,b,z+.38,Z,.018,e))
            finish.append(face_box(f"{k}-kick","door",side,a,b,z,z+.38,.029,e))
            for j,q in enumerate([a+.21,u,b-.21]):
                finish.append(face_box(f"{k}-stile-{j}","frame",side,q-.032,q+.032,z,Z,.028,e))
            finish.append(face_box(f"{k}-rail","frame",side,a,b,z+1.10,z+1.148,.028,e))
            for j,t in enumerate([z+.72,z+1.48]):
                for i,(l,r) in enumerate([(a,a+.21),(b-.21,b)]):
                    finish.append(face_box(f"{k}-light-rail-{j}-{i}","frame",side,l,r,t,t+.033,.028,e))
    if revision:
        for i,(l,r) in enumerate(((-5.09,-4.995),(4.995,5.09))):
            for j,(a,b,high) in enumerate(((-D,0,"max"),(0,D,"min"))):
                finish.append(wedge(f"rake-{i}-{j}","frame",[l,a,h+.009],[r,b,h+rise+.009],"y",high,
                                "side-gable",thickness=.109,stage=6))
        for side in ('south','east','north','west'):
            L=width if side in ('south','north') else depth
            for q in range(1,5):
                z=.3+q*.855
                seg=[(.12,L-.12)]
                for op in ops:
                    if op["side"]!=side or op["evidence"]==["behind-tree"] or not op["z"]-.04<=z<=op["z"]+op["height"]+.05: continue
                    a,b=op["u"]-op["width"]/2-.06,op["u"]+op["width"]/2+.06
                    seg=[p for l,r in seg for p in ([(l,min(a,r))] if l<a else [])+([(max(b,l),r)] if r>b else []) if p[1]>p[0]+.001]
                for i,(a,b) in enumerate(seg):
                    finish.append(face_box(f"{side}-timber-{q}-{i}","board-joint",side,a,b,z,z+.012,.010,["long-eave"]))
    # Work component budget is capped at 64; split by contiguous faceted layers.
    for i in range(0,len(finish),60):
        works.append(work(f"finish-{i//60}","facade",["side-door-layout","side-gable"],finish[i:i+60],form="Editable trim; no measured paint color"))
    return dict(id="jackson-revised" if revision else "jackson-initial",views=["P1","P2","P3","P4","P5"],
        observations=observations, house=dict(width=width,depth=depth,height=h,roof=dict(kind="gable",axis="x",rise=rise),
        sides=dict(south=["long-eave"],east=["north-roof"],north=["rear-long"],west=["side-gable"]),
        levels=[2.5],openings=ops,works=works),
        hypotheses=[dict(id="gap-cover",note="The peaked awning and former side doorway are different objects. Compare freestanding posts to wall-held braces.",evidence=["front-canopy","side-door-layout"]),
        dict(id="relative-volume",note="Two unequal gable-end observations delimit a single eave-axis volume. Depth and interior remain hypotheses.",evidence=["north-roof","side-gable","long-eave"])],
        decisions=[dict(note="Use one shell; no mirror of the known lower windows across the opaque walls.",evidence=["rear-long","behind-tree"]),
        dict(note="Keep the side threshold at the end nearest the facade turn; separate flat trim from the front peaked shelter.",evidence=["side-steps","side-door-layout"])])


PALETTE={"wall":[.74,.72,.69],"gable":[.73,.71,.67],"floor":[.43,.41,.39],"roof":[.23,.23,.22],"window":[.22,.24,.25],"door":[.35,.27,.25],"frame":[.82,.81,.76],"facing":[.39,.38,.35],"board-joint":[.64,.63,.61],"platform":[.51,.49,.43],"support":[.35,.32,.23],"beam":[.31,.29,.25]}


def save(p,target):
    target.mkdir(parents=True,exist_ok=True)
    (target/"program.json").write_text(json.dumps(p,indent=2)+"\n")
    for stage in execute_program(p)["stages"]:
        model=stage["model"]
        for m in model["meshes"]:
            if m["role"] in PALETTE: m["color"]=PALETTE[m["role"]]
        base=target/f"phase-{stage['level']}"
        base.with_suffix(".json").write_text(json.dumps(model,indent=2)+"\n")
        write_obj(model,base.with_suffix(".obj"))
        print(base.name,len(model["meshes"]),len(model["openings"]),model["rejected_openings"])


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--initial",action="store_true")
    args=parser.parse_args()
    save(program(not args.initial),args.out)
