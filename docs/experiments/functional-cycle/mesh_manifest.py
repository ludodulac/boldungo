"""Reopen a Blender output, validate closed solids and emit mesh-only digests.

Run with Blender -b model.blend --python-exit-code 1 --python this.py -- manifest.json.
Provenance/name changes alone do not count as geometry changes.
"""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy


def snapshot():
    groups={}
    provenance=Counter()
    for obj in bpy.context.scene.objects:
        if obj.type!="MESH":
            continue
        coords=[tuple(obj.matrix_world@v.co) for v in obj.data.vertices]
        assert all(math.isfinite(x) for v in coords for x in v),obj.name
        bm=bmesh.new();bm.from_mesh(obj.data)
        assert all(x.is_manifold for x in bm.edges),obj.name
        assert bm.calc_volume()>1e-8,obj.name
        bm.free()
        faces=[list(f.vertices) for f in obj.data.polygons]
        key=hashlib.sha256(json.dumps((coords,faces),separators=(",",":")).encode()).hexdigest()
        group=obj.users_collection[0].name
        groups.setdefault(group,[]).append(key)
        provenance[str(obj.get("provenance","unknown"))]+=1
    return {"groups":{k:sorted(v) for k,v in sorted(groups.items())},"provenance":dict(provenance)}


if __name__=="__main__":
    Path(sys.argv[sys.argv.index("--")+1]).write_text(json.dumps(snapshot(),indent=2)+"\n")
