"""Public visual-review challenge; intentionally separate from raw-image pipeline."""
from pathlib import Path
import math
import argparse
import json
from brickhouse.vision.building_mass import build_model, write_obj
from facade_detail import component,local_facade,rectangle,prism,different_levels
from render_gate import component as box

BLUE=[.28,.45,.54]; CREAM=[.91,.86,.72]; SHALE=[.19,.25,.28]; GLASS=[.14,.29,.34]

def actual(spec):
    model=build_model(spec)
    def mesh(k,role,verts,faces,col,state="deduced"):
        model["meshes"].append(component(k,role,verts,faces,col,state))
    def block(k,role,bounds,col):
        q=box({"id":k,"role":role,"status":"deduced","bounds":bounds})
        q.pop("stage");q["color"]=col;model["meshes"].append(q)
    for m in model["meshes"]:
        if m["role"] in ("roof","gable"):
            m["color"]=SHALE
        elif m["role"]=="wall":
            m["color"]=BLUE if m["status"]!="assumed" else [.45,.55,.57]
    f=local_facade("south",spec["width"],spec["depth"])
    for o in model["openings"]:
        a,b,z,Z=o["rectangle"]
        mesh(o["id"]+"-glazing","window",[f(u,.003,v) for u,v in rectangle(a,b,z,Z)],[(0,1,2,3)],GLASS,"assumed")
    # The front gable is an observed composition, but its roof connection is assumed.
    block("projecting-bay","wall",[-.2,1.8,-4.30,-3.69,1.05,6.45],BLUE)
    block("projecting-bay-glazing","window",[.16,1.45,-4.32,-4.29,3.98,5.08],GLASS)
    block("projecting-bay-lower-glazing","window",[.17,1.40,-4.32,-4.295,1.34,2.52],GLASS)
    f2=local_facade("south",10.,8.66)
    mesh("front-pediment","gable",[(-.77,-4.34,6.12),(2.35,-4.34,6.12),(.79,-4.34,7.85)],[(0,1,2)],CREAM)
    for i,x in enumerate((-.90,2.48)):
        mesh(f"pediment-roof-{i}","roof",[(x,-4.53,6.12),(.79,-4.53,7.92),(.79,-1.7,7.92),(x,-1.70,6.12)],[(0,1,2,3)],SHALE,"assumed")
    arc=[(.80+.49*math.cos(i*math.pi/12),-4.348,6.44+.57*math.sin(i*math.pi/12)) for i in range(13)]
    mesh("front-arch","window",arc,[tuple(range(13))],GLASS)
    # Polygonal turret and its separate faceted cap.
    cx,cy,r=-3.12,-3.55,.97
    ring=[(cx+r*math.cos((i+.5)*math.pi/4),cy+r*math.sin((i+.5)*math.pi/4)) for i in range(8)]
    zs=(2.84,7.86)
    verts=[(x,y,z) for z in zs for x,y in ring]
    mesh("polygonal-turret","tower",verts,[(i,(i+1)%8,(i+1)%8+8,i+8) for i in range(8)],BLUE)
    cap=[(cx+(x-cx)*1.14,cy+(y-cy)*1.14,7.88) for x,y in ring]+[(cx,cy,9.12)]
    mesh("turret-cap","roof",cap,[(i,(i+1)%8,8) for i in range(8)],SHALE)
    for i in (4,5,6,7):
        a,b=ring[i],ring[(i+1)%8]
        def pane(t,z):
            x=a[0]+t*(b[0]-a[0]);y=a[1]+t*(b[1]-a[1])
            return (cx+1.013*(x-cx),cy+1.013*(y-cy),z)
        for floor,(z,Z) in enumerate(((3.77,5.02),(6.48,7.51))):
            mesh(f"turret-pane-{i}-{floor}","window",[pane(.18,z),pane(.82,z),pane(.82,Z),pane(.18,Z)],[(0,1,2,3)],GLASS)
    # Use a thin canopy + platform + real separate columns, not a solid porch.
    for i,bounds in enumerate(([-5.58,.44,-5.24,-3.70],[-5.58,-4.95,-3.72,-1.99])):
        block("porch-roof-"+str(i),"roof",[*bounds,2.87,3.04],SHALE)
        block("porch-floor-"+str(i),"platform",[*bounds,.54,.73],CREAM)
    for i,(x,y) in enumerate(((-5.43,-5.03),(-3.61,-5.03),(-1.64,-5.03),(.19,-5.03),(-5.43,-2.16))):
        block("porch-column-"+str(i),"support",[x-.09,x+.09,y-.09,y+.09,.73,2.87],CREAM)
    model["spec"]={**spec,"labels":{o["id"]:o["role"] for o in spec["openings"]}}
    model["unknowns"]+=spec["unknowns"]
    model,_=different_levels(model,{"openings":{o["id"]:{"muntins":[1,2],"frame_rel":.115} for o in spec["openings"]},
                                    "cladding":{"sides":["south"],"courses":18,"color":[.26,.39,.45]}})
    return model

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("spec",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    model=actual(json.loads(a.spec.read_text()))
    (a.out/"visuel-apres-essai.json").write_text(json.dumps(model,ensure_ascii=False,indent=2)+"\n")
    (a.out/"cameras.json").write_text(json.dumps([[-.62,-1.4,.28],[.72,-1.4,.37]]))
    write_obj(model,a.out/"visuel-apres-essai.obj")
