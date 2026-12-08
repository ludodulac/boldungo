"""Public photo-based hypotheses encoded in the architectural DSL.

No plans, public survey dimensions, model weights, or photographs are inputs to
these manifests. Their relative coordinates come from the visual examination
listed alongside each model, and are not reconstruction from bytes alone.
"""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path

from brickhouse.vision.architectural_program import execute_program
from brickhouse.vision.building_mass import write_obj


VIEWS = [f"P{i}" for i in range(1,6)]


def obs(i, p, k, n, s=None, status="observed"):
    row = dict(id=i, view=f"P{p}", kind=k, note=n, status=status)
    if s:
        row["side"] = s
    return row


def part(i, role, lo, hi, *e, shape="box", **opts):
    return dict(id=i, role=role, shape=shape, min=lo, max=hi, evidence=list(e), **opts)


def wedge(i, role, lo, hi, axis, high_end, *e, **opts):
    return part(i, role, lo, hi, *e, shape="wedge", axis=axis, high_end=high_end, **opts)


def opening(i, side, role, u, z, width, height, *e):
    return dict(id=i, side=side, role=role, u=u, z=z, width=width, height=height, evidence=list(e))


def link(s, t, rel, *e):
    return dict(source=s, target=t, relation=rel, evidence=list(e))


def work(i, k, e, parts, links=None, form=None):
    row = dict(id=i, kind=k, evidence=e, components=parts, links=links or [])
    if form:
        row["form"] = form
    return row


def jacobs():
    observations = [
        obs("roof-carport",1,"roof","At street left the shallow roof continues past a front support with a stationary car below it.","south"),
        obs("carport-clear",1,"void","Sky and shade separate the roof edge from the car roof; the dark back is not a full front wall.","south"),
        obs("return-street",2,"corner","An end of the boarded wall returns around a corner before the path.","east"),
        obs("low-boards",3,"wall","Dominant plain horizontal timber frontage has little visible street glazing.","south"),
        obs("flat-eaves",3,"roof","Roof looks nearly flat, with a higher red-brown mass projecting above and an overhang shadow.","south"),
        obs("clerestory",3,"window","Narrow strip of apparent clerestory openings runs under the taller street eave.","south"),
        obs("garden-glass",4,"opening","Garden elevation contrasts with street: a continuous series of tall glazed bays.","north"),
        obs("garden-corner",5,"corner","Two inner garden elevations meet across a recessed right-angle corner, partly behind trees.","north"),
        obs("garden-wing",5,"roof","Higher roof wing at image left and lower connecting side meet at the garden re-entrant.","east"),
        obs("hidden-carport-rear",1,"void","Back of the carport obscured by car and shadow; passage through is not established.",status="occluded"),
    ]
    works = [
        work("street-eaves","roof",["flat-eaves"],[
            part("wide-eave","roof",[-5.48,-2.16,2.52],[5.41,2.4,2.64],"flat-eaves"),
            part("high-eave","roof",[-.05,-2.12,2.74],[5.47,2.52,2.86],"flat-eaves","garden-wing"),
            part("service-block","chimney",[-1.95,.07,2.44],[-.47,1.31,3.2],"flat-eaves"),
            part("clerestory-dark","window",[.25,-2.105,2.48],[5.11,-2.08,2.75],"clerestory"),
        ],[], "Overhanging planar roof plates at staggered heights"),
        work("carport","porch",["roof-carport","carport-clear"],[
            part("canopy","roof",[-9.02,-2.22,2.23],[-4.92,2.22,2.37],"roof-carport"),
            part("front-post","support",[-8.84,-2.09,0],[-8.65,-1.92,2.23],"roof-carport"),
            part("rear-post","support",[-8.84,1.94,0],[-8.65,2.10,2.23]),
            part("far-side","wall",[-9.0,1.80,0],[-5.0,2.04,2.23],"hidden-carport-rear"),
            part("lane","free_space",[-8.25,-2.34,.14],[-5.30,.75,2.06],"carport-clear",shape="void"),
        ],[link("front-post","canopy","supports","roof-carport"), link("canopy","lane","covers","carport-clear")],
            "Carport roof held above the left approach"),
        work("garden-return","volume",["garden-corner","garden-wing","garden-glass"],[
            part("wing-back","wall",[2.24,2.099,.02],[5.0,2.29,2.57],"garden-corner"),
            part("wing-right","wall",[4.82,2.1,0],[5.0,7.12,2.57],"garden-wing"),
            part("wing-end","wall",[2.28,6.94,0],[5.0,7.12,2.57],"garden-wing"),
            part("wing-glazing","window",[2.28,2.10,.23],[2.31,7.0,2.35],"garden-glass"),
            part("wing-roof","roof",[1.96,2.06,2.53],[5.40,7.41,2.66],"garden-wing"),
            part("elbow","free_space",[-2.7,2.22,.13],[2.0,6.6,2.05],"garden-corner",shape="void"),
            *[part(f"wing-mullion-{i}","frame",[2.23,y,.09],[2.31,y+.07,2.53],"garden-glass",stage=6)
              for i,y in enumerate([2.62,3.30,3.98,4.66,5.34,6.02,6.70])],
        ],[link("wing-right","wing-roof","supports"),link("wing-glazing","wing-roof","joins","garden-glass")],
              "L-shaped garden wing with tall repeated glazing and open inner corner"),
    ]
    apertures = [opening(f"garden-bay-{i}","north","window",u,.31,.52,1.75,"garden-glass")
                 for i,u in enumerate([3.44,4.17,5.62,6.34,7.06,7.78,8.5,9.23])]
    return dict(id="jacobs-guided", views=VIEWS, observations=observations,
        house=dict(width=10,depth=4.2,height=2.54,roof=dict(kind="flat",axis="x",rise=0),
                   sides=dict(south=["low-boards"],north=["garden-glass"],east=["return-street"]),
                   works=works,openings=apertures),
        hypotheses=[dict(id="garden-L",note="The change in roof edge and convergent inner walls suggest an L; the remaining outer face is not visible.",evidence=["garden-corner","garden-wing"]),
                    dict(id="carport-end",note="Cover and lane are visible; closure depth and any secondary posts are hypotheses.",evidence=["roof-carport","carport-clear","hidden-carport-rear"])],
        decisions=[dict(note="Keep the main street wall solid and add glazing only to faces that have independent garden evidence.",evidence=["low-boards","garden-glass"]),
                   dict(note="Use two roof plates and a supported separate overhang rather than assume a full-height rectangular extension.",evidence=["flat-eaves","roof-carport"])],
    )


def venturi():
    observations = [
        obs("front-split",1,"roof","Two diagonal front blades rise to opposite sides of a narrow vertical gap; a tall solid mass behind is visible through and above it.","south"),
        obs("recess",1,"door","Central rectangular niche shows shadowed inner surfaces below a lintel; no through passage established.","south"),
        obs("asym-openings",1,"opening","A left taller rectangle and a right long horizontal band are not mirror images.","south"),
        obs("arch-line",1,"ornament","A shallow arch-shaped line on the facade is not a semicircular hole.","south"),
        obs("rear-rise",2,"roof","An asymmetric elevated upper feature is behind the front apex, distinct from the main low seam roof.","north"),
        obs("brick-flue",3,"chimney","Brick stack projects behind the upper sloping board; not the same face as the front plates.","north"),
        obs("side-plane",4,"roof","Long descending metal seam plane runs above the low side eave.","west"),
        obs("side-threshold",4,"opening","A glazed door-like threshold sits left of a small square light; recessed strip at the other end.","west"),
        obs("front-side-join",5,"corner","The side low eave meets the front gable face; front plate is not the full shape of the upper roof.","south"),
        obs("rear-light",2,"opening","Window and roof opening row visible along garden side.","north"),
        obs("hidden-east",2,"wall","One opposite long side is not independently verified.",status="unknown"),
    ]
    # Flat compiler cap is an internal datum, not a model judgement of the exterior.
    # Three pitched works distinguish asymmetric roof/split face/upper feature.
    works = [
        work("paired-pitched-roof","roof",["side-plane","front-side-join"],[
            wedge("near-plane","roof",[-5.15,-3.45,2.19],[.04,3.49,4.04],"x","max","side-plane",thickness=.11),
            wedge("far-plane","roof",[-.04,-3.45,2.19],[5.15,3.49,4.04],"x","min","front-side-join",thickness=.11),
            wedge("rear-left-gable","wall",[-5,3.28,2.16],[.04,3.40,4.05],"x","max","rear-rise"),
            wedge("rear-right-gable","wall",[-.04,3.28,2.16],[5,3.40,4.05],"x","min","rear-rise"),
        ],[], "Two metal seam slopes meet over the long low sides"),
        work("split-front","pediment",["front-split","front-side-join"],[
            wedge("left-blade","wall",[-5,-3.52,2.16],[-.27,-3.34,4.18],"x","max","front-split"),
            wedge("right-blade","wall",[.27,-3.52,2.16],[5,-3.34,4.18],"x","min","front-split"),
            part("behind-apex","wall",[-.97,-3.16,2.13],[.93,-2.89,4.98],"front-split"),
            part("joint-air","free_space",[-.23,-3.530,2.58],[.23,-3.22,4.09],"front-split",shape="void"),
        ],[], "Front gable composed of two separated triangular faces"),
        work("recessed-entry","porch",["recess"],[
             part("recess-back","wall",[-.89,-2.17,0],[.89,-2.04,1.70],"recess"),
             part("niche-left","wall",[-.97,-3.37,0],[-.88,-2.08,1.77],"recess"),
             part("niche-right","wall",[.89,-3.37,0],[.97,-2.08,1.77],"recess"),
             part("niche-ceiling","roof",[-.93,-3.36,1.70],[.93,-2.09,1.80],"recess"),
             part("inner-air","free_space",[-.79,-3.5,.15],[.79,-2.28,1.63],"recess",shape="void"),
        ],[link("niche-ceiling","inner-air","covers","recess")], "Shaded entry recess with back wall, not a tunnel"),
        work("raised-clerestory","roof",["rear-rise","brick-flue"],[
             wedge("high-roof","roof",[-1.48,-.43,4.01],[1.30,2.74,4.93],"x","max","rear-rise",thickness=.085),
             wedge("roof-face","wall",[-1.46,2.62,3.94],[1.27,2.73,4.86],"x","max","rear-rise"),
             part("highest-jamb","wall",[1.22,-.43,3.86],[1.31,2.71,4.85],"rear-rise"),
             part("stack","chimney",[-.14,1.22,4.32],[.56,2.00,5.52],"brick-flue"),
        ],[], "Set-back sloping clerestory and independent brick stack"),
    ]
    return dict(id="venturi-guided",views=VIEWS,observations=observations,
      house=dict(width=10,depth=6.7,height=2.16, roof=dict(kind="flat",axis="x",rise=0),
        sides=dict(south=["front-split"],north=["rear-light"],west=["side-threshold"]),
        works=works, openings=[
            opening("left-light","south","window",1.17,.23,1.22,1.21,"asym-openings"),
            opening("small-left-light","south","window",3.17,.73,.47,.47,"asym-openings"),
            opening("entry-cut","south","recess",5.00,0,1.78,1.70,"recess"),
            opening("ribbon","south","window",8.44,.69,2.36,.51,"asym-openings"),
            opening("back-left-light","north","window",1.6,.6,1.18,1.03,"rear-light"),
            opening("back-tall-light","north","window",5.35,.10,.95,1.41,"rear-light"),
            opening("back-right-light","north","window",7.77,.25,1.43,1.24,"rear-light"),
            opening("side-patio","west","door",1.02,.04,1.36,1.66,"side-threshold"),
            opening("side-square","west","window",3.8,.89,.58,.64,"side-threshold"),
        ]),
      hypotheses=[
        dict(id="split-not-roof",note="The two front slopes frame a split blade; the rear and sides reveal an independent high part.",evidence=["front-split","front-side-join","rear-rise"]),
        dict(id="recess-not-through",note="Use recessed volume with back (setback unresolved); do not infer an opening across the entire house.",evidence=["recess"]),
      ],
      decisions=[
        dict(note="Place the recessed mouth on the front, then move the closure back. Keep the two tall and ribbon apertures separate from it.",evidence=["recess","asym-openings"]),
        dict(note="Do not cut an arched doorway based on the arc-like applied line.",evidence=["arch-line"]),
        dict(note="Keep a pair of roof planes and a separate upper feature rather than thicken or raise the front wall.",evidence=["side-plane","front-split","rear-rise"]),
      ])



def inspect_and_revise(program,case):
    """Observations from paired read of v1 renders and original training views."""
    revised=deepcopy(program)
    works=revised["house"]["works"]
    if case=="jacobs":
        # v1 reads as a monolithic slab from the street. Add actual timber fascia and
        # fine wall relief without cutting a line of unsupported glass openings.
        finish=[
            part("fascia-low","frame",[-5.48,-2.16,2.52],[.04,-2.13,2.64],"flat-eaves",stage=6),
            part("fascia-high","frame",[-.05,-2.12,2.74],[5.47,-2.09,2.86],"flat-eaves",stage=6),
            part("clerestory-support","wall",[.02,-1.89,2.53],[5.0,-1.75,2.74],"clerestory"),
            *[part(f"joint-{i}","facing",[-4.96,-2.109,z],[4.97,-2.096,z+.020],"low-boards",stage=6)
              for i,z in enumerate([.21,.43,.65,.87,1.09,1.31,1.53,1.75,1.97,2.19,2.41])],
        ]
        for op in revised["house"]["openings"]:
            x,y,z=5-op["u"],2.102,op["z"]
            i=op["id"]
            w=op["width"]/2
            top=z+op["height"]
            finish.extend([
                part(i+"-glazing","window",[x-w,y-.02,z],[x+w,y-.014,top],"garden-glass",stage=6),
                part(i+"-jamb","frame",[x-w,y-.06,z],[x-w+.03,y+.015,top],"garden-glass",stage=6),
            ])
        works.append(work("boards-and-bays","facade",["low-boards","garden-glass"],finish,
                    form="Timber grooves outside; separate tall bay glazing inside the re-entrant"))
        revised["decisions"].append(dict(note="First render made the street timber skin and two roof layers read as one mass and left garden glazing visually blank. Add fascia, board joints, a narrow supporting clerestory strip and separate frames. Keep the L and carport void.",evidence=["low-boards","clerestory","garden-glass"]))
    else:
        detail=[]
        # Local facade is nearest y=-3.35. Approximate the applied shallow line with
        # narrow wedges, avoiding a false carved arch or blocking the cut.
        from math import sqrt
        n=20
        for i in range(n):
            x=-1.52+3.04*i/n
            X=-1.52+3.04*(i+1)/n
            z=lambda u: 1.45+.50*sqrt(max(0,1-(u/1.53)**2))
            lo,hi=sorted([z(x),z(X)])
            detail.append(wedge(f"trim-{i}","frame",[x,-3.55,lo],[X,-3.52,hi],"x",
                                "max" if z(X)>z(x) else "min","arch-line",thickness=.040,stage=6))
        for op in revised["house"]["openings"]:
            if op["side"]!="south" or op["role"]!="window":continue
            u,z=op["u"],op["z"]
            x=u-5
            w=op["width"]/2
            X=x+w
            h=op["height"]
            i=op["id"]
            detail.append(part(i+"-glass","window",[x-w,-3.329,z],[X,-3.321,z+h],"asym-openings",stage=6))
            for j in range(3 if "ribbon" in i else 1):
                a=x-w+.07+(j+.50)*(2*w-.15)/(3 if "ribbon" in i else 1)
                detail.append(part(i+f"-mullion-{j}","frame",[a,-3.38,z],[a+.03,-3.328,z+h],"asym-openings",stage=6))
            detail.extend([
                part(i+"-sill","frame",[x-w,-3.38,z],[X,-3.325,z+.04],"asym-openings",stage=6),
                part(i+"-head","frame",[x-w,-3.38,z+h-.04],[X,-3.325,z+h],"asym-openings",stage=6),
            ])
        works.append(work("front-applied-detail","facade",["arch-line","asym-openings"],detail,
                          form="Applied arch line and separately glazed asymmetrical openings"))
        # v1 leaves the high roof reading as a floating shelf. Add independent
        # closure only on the camera-confirmed rear, keep long-side light band uncertain.
        high=next(w for w in works if w["id"]=="raised-clerestory")
        high["components"].append(part("low-closed-side","wall",[-1.46,-.42,3.54],[-1.37,2.68,4.01],"rear-rise"))
        revised["decisions"].append(dict(note="First render left the applied arch missing and read the upper roof as a floating plate. Add thin applied trim, glazing and a closed edge where visible. Do not cut an arch hole or close the front split.",evidence=["arch-line","asym-openings","rear-rise"]))
    return revised


def profile_venturi(program):
    """Traced P1 facade proportions, projected approximation not a metric fit.

    P1 pixels: width 902, ground y474, eave y329, left apex y124.
    A different view or sloping grade would change the evidence for heights.
    The roof mass behind the apex and rear apertures are not on the same plane.
    """
    revised=deepcopy(program)
    revised["id"]="venturi-proportions"
    old_eave, new_eave, apex=2.16,1.61,3.88
    slope=(apex-new_eave)/(4.18-old_eave)
    rz=lambda z:round((z*new_eave/old_eave if z<=old_eave else new_eave+(z-old_eave)*slope),5)
    h=revised["house"]
    h["height"]=new_eave
    for op in h["openings"]:
        z=op["z"]
        Z=z+op["height"]
        if op["side"]=="south":
            coords={"entry-cut":(.00,1.55),"left-light":(.065,1.31),
                    "small-left-light":(.70,1.18),"ribbon":(.70,1.29)}
            z,Z=coords[op["id"]]
        else:
            z,Z=rz(z),rz(Z)
        op["z"]=z
        op["height"]=round(Z-z,4)
    for work in h["works"]:
        for prt in work["components"]:
            lo,hi=prt["min"],prt["max"]
            a,b=lo[2],hi[2]
            # Do not let the coordinate remap shift a facade opening away from
            # its glazing. Apply local transforms for the traced openings.
            keys=("left-light","small-left-light","ribbon")
            key=next((k for k in keys if prt["id"].startswith(k+"-")),None)
            if key and work["id"]=="front-applied-detail":
                old=next(o for o in program["house"]["openings"] if o["id"]==key)
                new=next(o for o in h["openings"] if o["id"]==key)
                fn=lambda z:round(new["z"]+(z-old["z"])*new["height"]/old["height"],5)
            elif work["id"]=="recessed-entry":
                fn=lambda z:round(z*.915,5)
            elif work["id"]=="front-applied-detail":
                # Arch ends at ground-relative height about 1.3, crowns at ~2.
                fn=lambda z:round(z*.95,5)
            else:
                fn=rz
            lo[2],hi[2]=fn(a),fn(b)
    revised["decisions"].append(dict(note="Trace P1 approximate façade fractions before revising: roughly 902 px width, 145 px to eave and 205 px from eave to blade apex. Lower the lower enclosure and preserve visible openings and passages rather than scaling the entire model. Camera is not calibrated; do not treat depth or rear elevation as corrected.",evidence=["front-split","asym-openings","recess"]))
    return revised

def save(program, out, case):
    result = execute_program(program)
    model = result["stages"][-1]["model"]
    out.mkdir(parents=True, exist_ok=True)
    (out/"program.json").write_text(json.dumps(program,indent=2,ensure_ascii=False)+"\n")
    model["hierarchy"]=model.get("assembly_hierarchy",{})
    for mesh in model["meshes"]:
        role = mesh["role"]
        if case=="jacobs":
            palette={"wall":[.39,.18,.087],"roof":[.34,.19,.12],"chimney":[.52,.26,.18],
                     "window":[.22,.23,.22],"facing":[.25,.12,.064],"floor":[.44,.27,.15],"frame":[.49,.27,.12],"support":[.37,.19,.10]}
        else:
            palette={"wall":[.46,.57,.60],"roof":[.30,.40,.48],"chimney":[.44,.23,.15],
                     "window":[.31,.45,.52],"frame":[.69,.75,.73]}
        if role in palette:
            mesh["color"]=palette[role]
    (out/"model.json").write_text(json.dumps(model,indent=2)+"\n")
    write_obj(model,out/"model.obj")
    return dict(meshes=len(model["meshes"]),status=result["state"],
                cuts=len(model["openings"]),rejected=model["rejected_openings"])


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["jacobs","venturi"])
    parser.add_argument("out", type=Path)
    parser.add_argument("--initial",action="store_true")
    parser.add_argument("--frontal-proportions",action="store_true")
    args=parser.parse_args()
    program={"jacobs":jacobs,"venturi":venturi}[args.case]()
    if not args.initial: program=inspect_and_revise(program,args.case)
    if args.frontal_proportions and args.case=="venturi": program=profile_venturi(program)
    result=save(program,args.out,args.case)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
