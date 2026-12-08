"""Small editable construction primitives for the public visual-control cases."""
from __future__ import annotations

from copy import deepcopy
from math import cos, sin, pi, hypot
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PROGRESSIVE = HERE.parent / "progressive-reconstruction"
sys.path.insert(0, str(PROGRESSIVE))
from render_gate import compare_clear_vis

from brickhouse.vision.assembly_hierarchy import build_hierarchy
from brickhouse.vision.building_mass import write_obj

COLOR = {"stone": [.88,.83,.73], "siding": [.30,.47,.54], "glass": [.13,.29,.34],
         "shingle": [.24,.28,.31], "trim": [.91,.85,.73], "floor": [.56,.48,.41]}


def mesh(id, role, vertices, faces, *, color, stage=4, status="assumed"):
    return {"id": id, "role": role, "vertices": vertices, "faces": faces,
            "color": COLOR.get(color,color) if isinstance(color,str) else color,
            "stage": stage, "status": status}


def prism(id, role, outline, z0, z1, **opts):
    """Use only convex planar polygons; nonconvex works use joined prisms."""
    n = len(outline)
    area = sum(x*Y-X*y for (x,y),(X,Y) in zip(outline,outline[1:]+outline[:1]))/2
    if n < 3 or abs(area) <= 1e-10 or z1 <= z0:
        raise ValueError(f"degenerate prism {id}")
    if area < 0:
        outline=list(reversed(outline))
    return mesh(id, role, [(x,y,z) for z in (z0,z1) for x,y in outline],
                [tuple(reversed(range(n))),tuple(range(n,2*n)),
                 *((j,(j+1)%n,(j+1)%n+n,j+n) for j in range(n))],**opts)


def block(id,role,x,X,y,Y,z,Z,**opts):
    return prism(id,role,[(x,y),(X,y),(X,Y),(x,Y)],z,Z,**opts)


def regular(cx, cy, r, n, rotation=0):
    return [(cx+r*cos(rotation+i*2*pi/n), cy+r*sin(rotation+i*2*pi/n)) for i in range(n)]


def band(id,role,a,b,t0,t1,z0,z1,offset=0.,**opts):
    """Panel along an oriented facade, not a metre estimate. Offset leftward."""
    x,y=a; dx,dy=b[0]-x,b[1]-y; length=hypot(dx,dy)
    return mesh(id,role,[(x+t*dx-offset*dy/length,y+t*dy+offset*dx/length,z)
                for t,z in ((t0,z0),(t1,z0),(t1,z1),(t0,z1))],[(0,1,2,3)],**opts)


def component(id,role,mesh_ids=(),*,source,mode="deduced",occupied="solid",orientation=None):
    item=dict(id=id,role=role,mesh_ids=list(mesh_ids),status=mode,occupied=occupied,evidence=[source])
    if orientation is not None:item["orientation"]=list(orientation)
    return item


def work(id,kind,variant,components,relations,source):
    return dict(id=id,kind=kind,form=variant,status="deduced",components=components,
                links=[dict(source=a,target=b,relation=r,status="deduced",evidence=[source]) for a,b,r in relations],
                evidence=[source])


def checkpoints(model, stage, out):
    """Replay exact editable geometry progressively; not six independent fits."""
    out.mkdir(parents=True,exist_ok=True)
    for i in range(1,7):
        variant=deepcopy(model)
        variant["meshes"]=[m for m in variant["meshes"] if stage[m["id"]] <= i]
        folder=out/f"phase-{i}"
        folder.mkdir(exist_ok=True)
        save(variant,folder/"model.json")


def save(model,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(model, ensure_ascii=False,indent=2)+"\n")
    write_obj(model,path.with_suffix(".obj"))


def topology_checks(model,segments):
    return [compare_clear_vis(model,a,b)["visible_fraction"] for a,b in segments]
