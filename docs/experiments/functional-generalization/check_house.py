"""Private, read-only Blender first-hit comparison. No inputs committed."""
from pathlib import Path
import json
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def audit(checks, plan):
    bpy.context.view_layer.update()
    dependency_graph = bpy.context.evaluated_depsgraph_get()
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    geometry = [(o, o.matrix_world.inverted_safe(), BVHTree.FromObject(o, dependency_graph))
                for o in meshes]

    def first(origin, direction, length, *, role=None):
        origin, direction = Vector(origin), Vector(direction).normalized()
        hits = []
        for obj, to_local, bvh in geometry:
            if role and obj.get("functional_role") != role:
                continue
            q, _, _, _ = bvh.ray_cast(to_local @ origin, to_local.to_3x3() @ direction)
            if q is not None:
                dist = ((obj.matrix_world @ q) - origin).dot(direction)
                if .00001 < dist <= length:
                    hits.append((dist, obj.name))
        return min(hits, default=None)

    f = checks["functional"]
    c = f["coordinates"]
    edge_x, dep_y = f["deck_outline"][1]
    wall_y = c["landing_out_y"]
    deck_z = f["openings"]["left"]["position"][1]
    x = c["left_edge"]
    probes = []
    for v in (.18, .4, .6, .82):
        y = dep_y+(wall_y-dep_y)*v
        probes.append(first((edge_x-.10,y,deck_z+.81),(1,0,0),.20,role="guardrail"))
    mouth = [[y,z,first((x-.96,y,z),(1,0,0),1.88)] for y,z,_ in f["walkable_lane_rays"]]
    wood = [[px,z,first((px,dep_y-.15,z),(0,1,0),-dep_y-.01)]
             for px,z,_ in f["under_timber_rays"]]
    px, py = c["post"]
    base, beam = c["ground_z"], c["beam_bottom"]
    support = {"post_to_terrain": first((px,py,base+.014),(0,0,-1),.10,role=None),
               "post_to_beam": first((px,py,beam-.014),(0,0,1),.10,role="beam")}
    turn = plan["module"]["turn_over_deck"] * deck_z
    heights = {
        "left_opening": f["openings"]["left"]["position"][2]-deck_z,
        "right_opening": f["openings"]["right"]["position"][2]-deck_z,
        "lower_rise": (turn-base)/checks["stairs_indicative"][0],
        "upper_rise": (deck_z-turn)/checks["stairs_indicative"][1],
        "wood_guard": .81,
    }
    return {"mesh_count":len(meshes), "guard_midgap_hits":probes,
            "mouth_clear_rays":sum(hit is None for *_,hit in mouth),
            "underwood_clear_rays":sum(hit is None for *_,hit in wood),
            "support_contacts":support,"relative_dimensions":heights,
            "stair_runs":checks["stair_runs"],"shell":checks["wall_shell"],
            "stage":"frozen model probes; not a photo fit or measurement"}


if __name__ == "__main__":
    checks, plan, output = map(Path, sys.argv[sys.argv.index("--")+1:])
    output.write_text(json.dumps(audit(json.loads(checks.read_text()),
                                       json.loads(plan.read_text())),
                                 ensure_ascii=False, indent=2)+"\n")
