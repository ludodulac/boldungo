"""Re-estimate fresh pinhole fits and audit the actual AIR model path."""
from pathlib import Path
import json,sys
import numpy as np
from air_house import make
from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses
from brickhouse.vision.bounded_surface_relations import Surface, inspect_surface_seams
from brickhouse.spatial_routes import SurfacePatch, RouteLeg, inspect_route

def assembly_points(c):
    m={x["id"]:x for x in make(6,c)["meshes"]}
    e=np.asarray(m["outer-canopy"]["vertices"])
    d=np.asarray(m["outside-deck"]["vertices"])
    y=d[:,1].min();z=d[:,2].max();p=e[:,2].max()
    fy=float(y);ry=float(d[:,1].max())
    right=m["front-right-pale-projection"]["vertices"]
    return dict(e_l=[-5,fy,p],e_r=[5,fy,p],e_b=[-5,ry,p],d_l=[-5,fy,z],d_r=[5,fy,z],
                d_b=[-5,ry,z],wing_lo=list(right[0]),wing_hi=list(right[4]),door=[1.77 if c>1 else 2.45,-.69,z+1.94],
                roof_mid=[1.05 if c>1 else -.15,fy+.09,p-.19])

def make_view(f,r,fax=None,rax=None):
    f1={k:v for a in f.values() for k,v in a.items()}
    f2={k:v for a in r.values() for k,v in a.items()}
    groups={k:g for g,a in (f|r).items() for k in a}
    return dict(fit=f1,reserved=f2,groups=groups,axis_fit=fax or {},axis_reserved=rax or {})
def seg(ax,a,b,g):
    return dict(axis=ax,segment=[a,b],group=g)
X=(1,0,0);Y=(0,1,0);Z=(0,0,1)
obs={
    "P3":make_view({"canopy-frame":{"e_l":[593,174],"e_r":[675,287],"e_b":[185,232]},
                    "deck-edge":{"d_l":[589,413],"d_r":[676,408],"d_b":[185,399]}},
                   {"inner-projection":{"wing_lo":[617,385],"wing_hi":[614,278]}},
                   {"west-support":seg(Z,[237,258],[242,393],"west-columns")},
                   {"west-panel-head":seg(Y,[246,256],[409,240],"west-panel-direction"),
                    "window-head":seg(X,[429,300],[532,332],"front-window-direction")}),
    "P4":make_view({"canopy-frame":{"e_l":[190,111],"e_r":[729,180],"roof_mid":[526,158]},
                    "deck-edge":{"d_l":[179,330],"d_r":[729,350],"d_b":[193,314]}},
                   {"inner-projection":{"wing_lo":[569,344],"wing_hi":[566,211]},
                    "threshold":{"door":[556,277]}},
                   {"central-upright":seg(Z,[526,162],[527,344],"center-column")},
                   {"unfitted-upright":seg(Z,[190,139],[190,325],"edge-column-direction"),
                    "unfitted-window-head":seg(X,[241,248],[495,261],"window-head-direction")})
}
prior={k:dict(image_size=size,focal_px_options=[580,700,860,1020,1240,1480,1750],
             center_bounds=[[-36,-42,-1],[9,-3.3,18]]) for k,size in [("P3",[960,640]),("P4",[960,480])]}
# Same input points; directions are kept in independent semantic groups.
h={f"cycle-{c}":assembly_points(c) for c in range(3)}

def get_patches(m):
    patch=[]
    for o in m["meshes"]:
        role={"floor":"ground" if o["id"]=="ground-reference" else "floor",
              "platform":"deck","ramp":"ramp","landing":"landing"}.get(o["role"],o["role"])
        for j,f in enumerate(o["faces"]):
            if len(f)<3:continue
            vertices=tuple(tuple(o["vertices"][i]) for i in f)
            patch.append(SurfacePatch(o["id"]+f":{j}",role,vertices,"solid",
                         "assumed" if o["status"]=="assumed" else "deduced",
                         "/".join(o["evidence"])))
    return patch

def route(m):
    P=get_patches(m)
    ramp=next(o for o in m["meshes"] if o["id"]=="access-ramp")
    (lo,Y0,h),(hi,Y1,z),(_,Y2,_),(_,_,_)=ramp["vertices"]
    yy=(Y0+Y2)*.5
    points=[(hi+.42,yy,z),(hi,yy,z),(lo,yy,h),(lo-.42,yy,h),
            (lo-.42,-1.98,h),(1.77,-1.98,h),(1.77,-.72,h)]
    legs=[RouteLeg("ramp" if n==1 else "deck",a,b) for n,(a,b) in enumerate(zip(points,points[1:]))]
    f=inspect_route(legs,P,radius=.15,headroom=1.80,max_riser=.23,model_complete=True,start_region_free=True,floor_transition_allowance=.022)
    square=((-.05,-3.61,.62),(-.05,-3.44,.62),(-.05,-3.44,1.95),(-.05,-3.61,1.95))
    w=SurfacePatch("injected-section","wall",square,"solid","deduced","negative control")
    x=inspect_route(legs,P+[w],radius=.15,headroom=1.80,max_riser=.23,model_complete=True,start_region_free=True,floor_transition_allowance=.022)
    masked=SurfacePatch("masked-section","wall",square,"unknown","unknown","occlusion control")
    u=inspect_route(legs,P+[masked],radius=.15,headroom=1.80,max_riser=.23,model_complete=True,start_region_free=True,floor_transition_allowance=.022)
    return dict(modeled=f,overfilled_negative=x,occlusion_negative=u,scope="only the simulated exterior sequence; no real dimensions or accessibility approval")

def junctions(c):
    m=make(6,c)
    W=5.; Y=m["spec"]["depth"]/2
    z=.57 if c else .4
    roof=m["spec"]["height"]-.19
    # Finite working faces: no automatic projection-to-3D or unknown rear infill.
    def face(n,p,e,views):
        return Surface(n,"air-"+str(c),tuple(p),evidence=e,views=views)
    d=[]
    d.append(face('roof-under',[(-W,-Y,roof),(W,-Y,roof),(W,Y,roof),(-W,Y,roof)],"inferred",("P2","P3","P4","P5")))
    d.append(face('rear-screen-boundary',[(-W,Y,z),(W,Y,z),(W,Y,roof),(-W,Y,roof)],"inferred",("P1","P2")))
    d.append(face('east-screen-boundary',[(W,-Y,z),(W,Y,z),(W,Y,roof),(W,-Y,roof)],"inferred",("P5",)))
    # An outer frame boundary is not a continuous opaque screen surface.
    a=inspect_surface_seams(d)
    return {"graph":a,"scope":"outer louvre workplane boundaries only, not a closed solid"}

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    results=compare_camera_hypotheses(h,obs,priors=prior,min_gain_px=4,max_group_regression_px=4,sigma_px=4,max_fit_rms_px=24)
    (out/"cameras.json").write_text(json.dumps(results,indent=2))
    (out/"route.json").write_text(json.dumps(route(make(6,2)),indent=2))
    (out/"seams.json").write_text(json.dumps({str(c):junctions(c) for c in range(3)},indent=2))
    print(results["status"],results["optical_envelope"]["status"])
    for c,views in results["candidates"].items():
        print(c,[(v,q.get("fit",{}).get("rms_px"),q.get("reserved"),q.get("reserved_directions")) for v,q in views.items()])
if __name__=="__main__":main(Path(sys.argv[1]))
