import copy,json
from pathlib import Path
w,d,h=8.6,11.2,2.6

def opening(id,side,u,z,wide,tall,status='observed',role='window'):
    return dict(id=id,side=side,u=u,z=z,width=wide,height=tall,status=status,role=role)

marks=[
 opening("entry_shutter","south",1.82,.83,1.52,1.18),
 opening("east_shutter_near","east",4.92,.88,2.43,1.18),
 opening("east_shutter_far","east",9.12,.88,2.03,1.18),
 opening("north_shutter_east","north",2.0,.95,1.16,1.03),
 opening("north_shutter_west","north",5.5,.95,1.43,1.03),
 opening("west_return_shutter","west",1.33,.89,1.35,1.12),
]
base=dict(width=w,depth=d,height=h,roof=dict(kind="gable",rise=1.53,axis="y",status="inferred"),levels=[0],
          openings=marks,sides=dict(south="observed",east="observed",north="observed",west="unknown"),
          unknowns=["Plan intérieur, structure cachée et niveau de dalle exact.", "Le long côté ouest n’est visible que près du coin nord-ouest.",
                    "Vue derrière le carport et liaison structurelle au-delà du claustra non vérifiées."],
          pose_evidence="lecture multimodale des cinq images; dimensions relatives, sans mesure ni EXIF")
def box(id,role,bounds,status):
    return dict(id=id,role=role,bounds=bounds,status=status)

extras=[
 box("porch_tiled_slab","slab",[-.6,4.3,-5.6,-3.04,0,.13],"inferred"),
 box("porch_front_post","post",[4.09,4.26,-5.62,-5.44,.13,2.6],"observed"),
 box("carport_roof","roof",[-2.8,4.9,6.37,11.9,2.44,2.61],"observed"),
 box("carport_lintel","wall",[4.48,4.8,6.7,11.62,2.15,2.44],"observed"),
 box("carport_screen_curb","wall",[4.26,4.44,5.60,6.78,0,1.12],"inferred"),
 box("carport_screen_cap","wall",[4.25,4.45,5.60,6.78,2.03,2.17],"inferred"),
 *[box(f"carport_screen_jamb_{i}","wall",[4.27,4.43,y,y+.12,1.12,2.03],"inferred") for i,y in enumerate((5.6,5.99,6.37,6.66))],
 *[box(f"carport_screen_bar_{i}","wall",[4.27,4.43,5.60,6.78,z,z+.08],"inferred") for i,z in enumerate((1.33,1.58,1.83))],
 box("carport_front_near_pier","post",[4.48,4.8,6.7,7.35,0,2.44],"observed"),
 box("carport_front_far_pier","post",[4.48,4.8,10.87,11.62,0,2.44],"inferred"),
 box("carport_inner_pier","post",[1.37,1.68,9.0,9.32,0,2.44],"observed"),
 box("carport_corner_inner_pier","post",[-2.55,-2.18,10.87,11.62,0,2.44],"inferred"),
]
a=copy.deepcopy(base)
a.update(id="recessed-porch-open-carport", porch=dict(side="south",side_corner="east",width=4.9,depth=2.56,status="inferred",
      bounds=[-.6,4.3,-5.6,-3.04],door=dict(u=5.5,z=.13,width=.97,height=2.03,status="observed")), extras=extras, extensions=dict(count=1))
b=copy.deepcopy(base)
b.update(id="continuous-box-shallow-canopy",width=9.4,depth=11.2, extensions=dict(count=1), extras=[x for x in extras if x["id"].startswith("carport")])
b["openings"].append(opening("entry","south",5.55,.13,.97,2.03,role="door"))
c=copy.deepcopy(a)
c.update(id="recessed-porch-filled-wing")
c["extras"]=[e for e in c["extras"] if e["id"].startswith("porch_")] + [
 box("attached-wing","wall",[-2.55,4.8,5.6,11.62,0,2.44],"assumed"), extras[2]]
c["unknowns"].append("Version témoin volontairement pleine : contredite par le passage éclairé de P4.")
cues=[]
def cue(source,group,prop,value,weight):
 cues.append(dict(source=source,group=group,property=prop,value=value,weight=weight))
for view, group in (("P1","entry-gable"),("P3","rear-gable"),("P5","rear-gable")):
 cue(view,group,"roof.kind","gable",.91)
 cue(view,group,"roof.axis","y",.83)
for view,group in (("P1","entry"),("P2","street"),("P3","rear"),("P4","street")):
 cue(view,group,"levels.count",1,.83)
cue("P2","street","width/depth",.77,.67)
cue("P1","entry","extensions.count",1,.31)
cue("P4","street","extensions.count",1,.95)
cue("P1","entry","porch.recess",True,1.)
cue("P2","street","porch.recess",True,.71)
cue("P4","carport","extension.open",True,1.)
cue("P2","street","extension.open",True,.37)
tracks=[]
def track(view,kind,desc,side):
 tracks.append(dict(view=view,kind=kind,descriptor=desc,side=side))
track("P1","roof","southern shallow gable on same main fascia","south")
track("P1","void","recessed entry under gable; tile floor and post","south")
track("P1","opening","entry corner door behind south plane","south")
for k in ["P2","P4"]:
 track(k,"opening","paired east awning windows repeated in fixed order along fascia","east")
 track(k,"roof","long east fascia above two shutter bays","east")
for k in ["P3","P5"]:
 track(k,"roof","north white vertical-clad gable reappears left of palm and behind carport","north")
 track(k,"opening","larger north shutter beside northwest corner / path","north")
track("P3","corner","northwest corner with white curved downspout","west")
track("P4","void","carport drive-through with light and visible pier inside","east")
track("P4","wall","pierced brick screen between roofed structures","east")
case=dict(label="Thorpe, bungalow pavillonnaire standardisé", specs=[a,b,c],cues=cues,tracks=tracks,angles=[[7,-12,4],[12,0,3],[-8,10,3],[11,8,3],[-6,13,3]],
 notes=["Maison individuelle préfabriquée de 1950; inscrite au patrimoine, mais logement pavillonnaire standard et non un logement contemporain.",
        "Repère local : sud = pignon d’entrée; est = long pan rue; nord = pignon arrière et carport; les noms ne sont pas un relevé cardinal.",
        "P1 terrasse d’entrée carrelée et retrait, P2–P4 les deux mêmes baies sous auvents, P3–P5 les retours du pignon + volets métalliques. La tour de P4 est un autre ouvrage hors modèle.",
        "Proportions approximatives : relever les rapports dans les photos n’en fait pas des cotes. Pas de mesures de référence, caméra, GPS ou plan lus.",
        "Les cloisons supposées derrière le carport restent non modélisées. Le claustra est schématisé et ajouré; son rattachement exact et son épaisseur restent inconnus."])
Path("thorpe.json").write_text(json.dumps(case,ensure_ascii=False,indent=2))
