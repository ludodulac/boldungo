"""Public held-view opening ablation on inherited editable sections (Blender 4.x)."""
import runpy
import sys
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

folder=Path(sys.argv[sys.argv.index('--')+1]).resolve()
key=sys.argv[sys.argv.index('--')+2]
legacy=Path(sys.argv[sys.argv.index('--')+3]).resolve()
inspector=Path(sys.argv[sys.argv.index('--')+4]).resolve()
scene_inspect=runpy.run_path(str(inspector))["check_meshes"]
assert key in {"entry", "herz"}

# Load the inherited geometry functions, without rerunning that benchmark's
# private rendering loop. Assert its API sentinel rather than accepting a new
# layout silently. This is a bounded adapter to the pinned public experiment.
base=legacy.read_text()
sentinel="\nfor variant,active in [('flat',False),('joined',True),('refined',True)]:"
if base.count(sentinel)!=1:
    raise RuntimeError("Adapter expects model.py from the 31645e1 public assembly")
ns={"__name__":"inherited_public_model"}
exec(compile(base[:base.index(sentinel)],str(legacy),"exec"),ns)
A=ns["A"]
ns["setup"]()
ns["castle" if key=="entry" else "herz"](True,True)
block,world,camfn=ns["block"],ns["world"],ns["camera"]
sc=bpy.context.scene
wall_width=ns["S"]
sc.render.engine="BLENDER_WORKBENCH"
d=sc.display.shading
d.light="STUDIO"; d.studio_light="paint.sl";d.color_type="MATERIAL"; d.show_shadows=False
d.show_cavity=True; d.cavity_type="BOTH"; d.background_type="WORLD"
sc.world.color=(.10,.14,.18)
sc.render.resolution_x=760;sc.render.resolution_y=507;sc.render.resolution_percentage=100
sc.render.image_settings.file_format="JPEG"
sc.render.image_settings.quality=93
block("Sol de rendu (supposé)",-.4,1.4,-.23,.56,-.027,-.015,
      "ground","Appareils et sol","assumed")

if key=="entry":
    l,r,b,t=A["portals"][0]
    depth=A["deck_depth"]
    opening_label="Espace entre colonnes et porte"
    fill=block("Remplissage inventé sous balcon",l-.024,r+.024,depth-.006,depth-.001,
               max(.015,b),t+.009,"unknown","Limites inconnues","assumed")
    door_y=-.022
    starts=[(l+(r-l)*p,depth+.025,b+(t-b)*h) for p in (.28,.50,.72) for h in (.28,.46,.64)]
    target_word="Porte principale"
    question="Entre les colonnes, l’espace devant la porte est-il libre ou fermé par un mur ?"
else:
    l,r,b,t=A["leaf_refs"][1]
    depth=0.
    opening_label="Porche central derrière l’arc"
    fill=block("Bouchon supposé sous arc",l-.010,r+.010,-.013,-.009,
               b-.012,t+.009,"unknown","Limites inconnues","assumed")
    door_y=A["depths"][1]-.005
    starts=[(l+(r-l)*p,.041,b+(t-b)*h) for p in (.26,.47,.70) for h in (.26,.44,.61)]
    target_word="Vantail"
    question="Au centre de l’arc, la porte est-elle au bord de la façade ou au fond du porche ?"

camera_ids=(4,3 if key=="entry" else 5)
viewcams={}
view_info={}
for i in camera_ids:
    v=next(c for c in A["camera"] if c["id"]==i)
    view_info[i]=v
    viewcams[i]=camfn(f"EPFL {i:04d} · réservée",v["center"],
                    [v[k] for k in ("right","down","forward")],K=v["K"])
focus=((l+r)/2,depth*.23,b+(t-b)*.65)
oblique=camfn("Inspection · vue rapprochée",(focus[0]-.30,.62,focus[2]+.16),target=focus)
oblique.data.lens=54
for hint in ("Aucune conclusion sur la porte ouverte ou verrouillée.",
             "Profondeurs et appuis déduits, limites arrière inconnues."):
    sc[hint]=True


def cast(o,v,distance):
    deps=bpy.context.evaluated_depsgraph_get()
    hit,pos,_,_,obj,_=sc.ray_cast(deps,o,v,distance=distance)
    return {"hit":obj.name,"distance_relative":(pos-o).length/wall_width} if hit else {"hit":None}


def project(v,target):
    # The display overlay uses calibrated camera; no new fit from these held views.
    d=np.array(target)-v["center"]
    q=np.array([v[ax]@d if isinstance(v[ax],np.ndarray) else np.dot(v[ax],d)
                for ax in ("right","down","forward")])
    h=np.asarray(v["K"])@q
    return (h[:2]/h[2]).tolist()


def observe():
    bpy.context.view_layer.update()
    ground=[]
    reserve={}
    for p in starts:
        ground.append(cast(Vector(world(p)),Vector((0,1,0)),3*wall_width))
    for i in camera_ids:
        v=view_info[i]
        o=Vector(world(v["center"]))
        hits=[]
        for x,_,z in starts:
            candidate=(x,door_y,z)
            px,py=project(v,candidate)
            if not (0<=px<760 and 0<=py<507):
                continue
            direction=(Vector(world(candidate))-o).normalized()
            hits.append({**cast(o,direction,3*wall_width),"pixel":[px,py]})
        reserve[str(i)]=hits
    return {"approach":ground,"reserved":reserve}

def show(camera,variant,label):
    sc.camera=camera
    sc.render.filepath=str(folder/f"{key}-{variant}-{label}.jpg")
    bpy.ops.render.render(write_still=True)

answer=json.loads((folder/f"{key}-public-answer.json").read_text())
updated=answer["observer_substitute"]
if len(updated["affected"])!=1 or updated["state"]["objects"][updated["affected"][0]]["occupancy"]!="free_to_door":
    raise ValueError("the resolved public model requires the scoped observer answer")
results={"object":opening_label,"question":question,"experimental_replay":True,
         "source":"EPFL held-view check, inherited camera calibration; manually verified public observation not inference",
         "answer_source_views":[0,7] if key=="entry" else [2,6]}
def functional_spec():
    probes=[dict(start=world(p),end=world((p[0],door_y+.019,p[2])),
                 state="void", source_kind="photo", source=f"{key}-multi-view-observer") for p in starts]
    unknown={"start":world(((l+r)/2,door_y-.019,(b+t)/2)),
             "end":world(((l+r)/2,door_y-.048,(b+t)/2)),
             "state":"unknown","source_kind":"photo","source":f"{key}-interior-invisible"}
    return {"checks":[{"id":"free-approach","kind":"void","rays":probes},
                      {"id":"behind-door","kind":"void","rays":[unknown]}]}


for variant in ("unknown_filled","resolved"):
    s="forced wall from unknown evidence" if variant=="unknown_filled" else "free approach to an independently editable rear door"
    sc["hypothesis"]=s
    if variant=="resolved":
        bpy.data.objects.remove(fill,do_unlink=True)
    results[variant]=observe()
    results[variant]["engine_inspection"]=scene_inspect(functional_spec())
    for i,v in viewcams.items(): show(v,variant,f"held-{i}")
    show(oblique,variant,"inspect")
    sc.camera=oblique
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/f"{key}-{variant}.blend"),compress=True)

for variant in ("unknown_filled","resolved"):
    x=results[variant]
    for label,lst in [("approach",x["approach"])]+list(x["reserved"].items()):
        # Count explicitly. A no-hit ray never votes for a correct door.
        summary={"tested":len(lst),"doors_or_leaves":sum(target_word in str(y["hit"]) for y in lst),
                 "phantom_wall":sum("inventé" in str(y["hit"]) or "Bouchon" in str(y["hit"]) for y in lst)}
        x.setdefault("summary",{})[label]=summary
with open(folder/f"{key}-functional-results.json","w",encoding="utf-8") as f:
    json.dump(results,f,indent=2,ensure_ascii=False)
