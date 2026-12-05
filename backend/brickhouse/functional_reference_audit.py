"""Read-only cross-check of functional hypotheses on canonical ArchitecturalScene v0.2."""
from .functional_reasoning import reason_about_objects
from .scene.physical_support import analyze_physical_support
from .scene.stair_spatial import analyze_stair_spatial


def audit_reference_functions(scene, evidence):
    """Reuse explicit Survey→Scene mappings, never infer links from ID spelling."""
    report=reason_about_objects(evidence)
    supports, _ = analyze_physical_support(scene)
    spatial=analyze_stair_spatial(scene)
    runs={r.id for r in scene.stairs}
    platforms={p.id for p in scene.platforms}
    openings={o.id for o in scene.openings}
    result={}
    for obj in report["objects"]:
        ident, role = obj["object_id"], obj["selected_role"]
        checks=[]
        if role=="staircase":
            members=({ident} if ident in runs else set()) | {
                x.stair_run_id for x in scene.stair_system_links if x.survey_stair_system_id==ident
            }
            members &= runs
            if members:
                contacts=[c.model_dump(mode="json") for c in spatial.endpoint_contacts if c.stair_id in members]
                junctions=[j.model_dump(mode="json") for j in spatial.run_junctions
                           if j.first_stair_id in members and j.second_stair_id in members]
                checks.append({"code":"CANONICAL_STAIRS","status":"partial","scene_run_ids":sorted(members),
                    "model_endpoint_contacts":contacts,"model_junctions":junctions,
                    "model_support_assessments":[f.model_dump(mode="json") for f in supports if f.object_id in members],
                    "unknown":["tread geometry","bearing beyond modeled contacts","landing footprint at turn",
                               "side protection dimensions/continuity","metric correspondence to photos"]})
            else:
                checks.append({"code":"CANONICAL_LINK_MISSING","status":"unknown"})
        elif ident in openings:
            checks.append({"code":"CANONICAL_FEATURE","status":"unknown",
                           "reason":"The canonical record preserves an opening candidate; it does not prove its use."})
        elif ident in platforms:
            checks.append({"code":"CANONICAL_PLATFORM","status":"partial",
                           "model_support_assessments":[f.model_dump(mode="json") for f in supports if f.object_id==ident],
                           "unknown":["actual use","load capacity","photo-to-model registration"]})
        if not role:
            checks.append({"code":"ROLE_UNRESOLVED","status":"unknown"})
        if not checks:
            checks.append({"code":"ROLE_CHECK_MISSING","status":"unknown"})
        result[ident]=checks
    return {"functional_reasoning":report,"canonical_checks":result,
            "source_scene_schema":scene.schema_version,"scene_modified":False}
