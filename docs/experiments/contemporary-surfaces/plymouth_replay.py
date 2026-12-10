"""Partial photo geometry, no supplied GPS/EXIF, topography or owner measures."""
import json,sys
from pathlib import Path
import numpy as np
from plymouth import make
from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses
from brickhouse.vision.dimension_hypotheses import Anchor, inspect_dimensions

def landmarks(c):
    m={x["id"]:x for x in make(6,c)["meshes"]}
    g=m["main-slope-garden"]["vertices"]
    s=m["main-slope-street"]["vertices"]
    A=dict(eave_gnear=g[0], eave_gfar=g[1], ridge_near=g[-1],ridge_far=g[-2], eave_snear=s[0],eave_sfar=s[1])
    for i in range(3):
        q=m[f"garage-front-gable-{i}"]["vertices"]
        A[f"garage_{i}"]=q[-1]
    return A

def item(p,q,axfit,axhold):
    return dict(fit=p,reserved=q,groups={k:("main-ridge" if k.startswith("ridge") else
                    "street-eave" if k.startswith("eave_s") else "garden-eave" if k.startswith("eave_g")
                    else "recess-garage-"+k[-1]) for k in (*p,*q)},axis_fit=axfit,axis_reserved=axhold)

def line(a,b,axis,g):return dict(segment=[a,b],axis=axis,group=g)
X=(1,0,0);Y=(0,1,0);Z=(0,0,1)
obs={
"P1":item(dict(eave_gnear=[1140,1064],eave_gfar=[1292,415],ridge_near=[1055,718],
               ridge_far=[1191,382],eave_snear=[650,774],eave_sfar=[901,438]),
          dict(garage_0=[848,652],garage_1=[979,492],garage_2=[1062,368]),{},
          {"one-end-jamb":line([814,920],[810,951],Z,"near-building-plumb")}),
"P5":item(dict(eave_gnear=[992,850],eave_gfar=[1436,457],ridge_near=[946,611],
               ridge_far=[1305,393],eave_snear=[648,713],eave_sfar=[1023,466]),
          dict(garage_0=[758,511],garage_1=[951,435],garage_2=[1102,352]),{},
          {"deck-hand-rail":line([1103,704],[1156,727],Y,"reserved-deck-cross-direction")})}
pri={
"P1":dict(image_size=[1467,1100],focal_px_options=[930,1160,1360,1560,1830,2270],
          center_bounds=[[-100,-100,4],[12,-1,100]]),
"P5":dict(image_size=[1467,1100],focal_px_options=[930,1160,1360,1560,1830,2270],
          center_bounds=[[-100,1,4],[12,100,100]])}

def dimensions():
    def a(id,f,l,lo,hi,view,visibility="clear",certainty="observed"):
        return Anchor(id,f,l,(lo,hi),"wide nominal architectural feasibility range",
                      view=view,relative_error=.11,visibility=visibility,role_certainty=certainty)
    case_air=[a("door","doors",1.94,1.8,2.25,"P4","partly_occluded","inferred"),
              a("glass","window-height",1.62,1.35,2.20,"P3"),
              a("outside-rail","guard",.91,.80,1.18,"P5"),
              a("closed-core-height","levels",2.61,2.25,3.30,"P2")]
    case_ply=[a("garage-head","garage-opening",1.68,1.75,2.30,"P1","partly_occluded","inferred"),
              a("deck-shutter","doors",1.54,1.75,2.22,"P3","partly_occluded","inferred"),
              a("deck-railing","guard",.8,.78,1.15,"P5"),
              a("rear-level-offset","levels",2.23,2.35,3.40,"P2"),
              a("rear-glazing","window-height",.84,.62,1.50,"P3")]
    return {"air":inspect_dimensions(case_air),"plymouth":inspect_dimensions(case_ply),
            "scope":"Hypothetical priors cross-check model ratios only; no physical scale applied and no owner datum"}
if __name__=="__main__":
    out=Path(sys.argv[1])
    # Cycle 2 has different near-end crossing but the main eaves/hip anchor
    # geometry is unchanged: fits should be equal under the same evidence.
    geo={f"cycle-{c}":landmarks(c) for c in range(3)}
    r=compare_camera_hypotheses(geo,obs,priors=pri,min_gain_px=6,max_group_regression_px=8,
                                sigma_px=8,max_fit_rms_px=27)
    for n,views in r["candidates"].items():
        print(n,[(k,v["status"],round(v.get("fit",{}).get("rms_px",0),1),round((v.get("reserved") or {}).get("balanced_px",0),1)) for k,v in views.items()])
    (out/"cameras.json").write_text(json.dumps(r,indent=2))
    (out.parent/"dimensions.json").write_text(json.dumps(dimensions(),indent=2))
    print(r["status"],r["optical_envelope"]["status"])
