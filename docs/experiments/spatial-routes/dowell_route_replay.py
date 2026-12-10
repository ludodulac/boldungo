"""Audit an actual public Dowell phase-6 JSON, never private imagery.

Web/catalogue data is not fetched. Generate the required stage with the original
BOLDÜNGO Dowell study script, then pass that JSON and an output path.
"""
from pathlib import Path
import json
import sys

from brickhouse.spatial_routes import RouteLeg, SurfacePatch, inspect_route, surface_relation


def top_bottom(mesh):
    return min(v[2] for v in mesh["vertices"]),max(v[2] for v in mesh["vertices"])


def patches(meshes):
    for mesh in meshes:
        for i, face in enumerate(mesh["faces"]):
            bounds=[tuple(mesh["vertices"][j]) for j in face]
            min_z,max_z=top_bottom(mesh)
            role=mesh["role"]
            if mesh["id"]=="emmarchement-front-palier" and all(abs(v[2]-max_z)<1e-8 for v in bounds):
                role="landing"
            if mesh["id"]=="dalle-balcon" and all(abs(v[2]-min_z)<1e-8 for v in bounds):
                role="soffit"
            # Model provenance is preserved; view IDs are not independently validated.
            yield SurfacePatch(f"{mesh['id']}:{i}",role,tuple(bounds),"solid",mesh["status"],
                               "editable-public-Dowell / "+",".join(mesh["evidence"]))


def evaluate(obj):
    lookup={m["id"]:m for m in obj["meshes"]}
    names=["emmarchement-front-palier","dalle-balcon"] + sorted(k for k in lookup if k.startswith("colonne-portique-"))
    chosen=[lookup[k] for k in names]
    solid=list(patches(chosen))
    floor=next(p for p in solid if p.role=="landing")
    soffit=next(p for p in solid if p.role=="soffit")
    z=floor.vertices[0][2]
    near_y=min(v[1] for v in floor.vertices)
    far_y=max(v[1] for v in floor.vertices)
    lo,hi=near_y+.2,far_y-.22
    requested=1.85
    width=.18
    leg=RouteLeg("landing",(0.,lo,z),(0.,hi,z))
    zy=z+requested-.04
    ym=(lo+hi)*.5
    def trial(surface, x, occupancy):
        # A negative/unknown control at the swept body's shoulder margin; not
        # part of the photograph-derived geometry.
        return SurfacePatch(surface,"soffit",
            ((x,ym-.01,zy),(x+.10,ym-.01,zy),(x+.10,ym+.01,zy),(x,ym+.01,zy)),
            occupancy,"deduced" if occupancy=="solid" else "unknown","injected counterexample")
    controls={
        "actual-model":solid,
        "forced-low-edge":solid+[trial("lowered-soffit",.166,"solid")],
        "same-height-outside-path":solid+[trial("off-axis-soffit",.23,"solid")],
        "unseen-low-edge":solid+[trial("unknown-boundary",.166,"occluded")],
    }
    out={name:inspect_route([leg], ps,radius=width,headroom=requested,max_riser=.25,
                           model_complete=True,start_region_free=True)
         for name,ps in controls.items()}
    for key,status in [("actual-model","modeled_route_clear"),("forced-low-edge","blocked"),
                       ("same-height-outside-path","modeled_route_clear"),("unseen-low-edge","unknown")]:
        assert out[key]["status"]==status, (key,out[key]["issues"])
    # A finite panel from one shaft is not assumed to be the whole column.
    bottom_rim=[p for p in solid if p.id.startswith("colonne-") and all(abs(v[2]-z)<1e-8 for v in p.vertices)]
    contacts=[surface_relation(floor,p) for p in bottom_rim]
    assert len(contacts)==4 and all(r["kind"]=="coplanar_overlap" for r in contacts)
    return dict(case="Dowell", provenance_notice="Public editable geometry only; no building dimensions calibrated",
                local_scope="center of existing porch landing; stair approach and passage through closed door not tested",
                observed_floor_z=z,modeled_soffit_z=soffit.vertices[0][2],
                local_clear_height_scene_units=soffit.vertices[0][2]-z,
                headroom_trial_units=requested,body_radius_trial_units=width,
                floor_contact_relations=contacts, trials=out)

if __name__=="__main__":
    scene,result=map(Path,sys.argv[1:])
    result.write_text(json.dumps(evaluate(json.loads(scene.read_text())),indent=2))
