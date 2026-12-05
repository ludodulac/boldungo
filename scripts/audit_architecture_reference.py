"""Read-only report from the established V0.2 ArchitecturalScene and Survey engines."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from brickhouse.scene import (
    ArchitecturalScene, analyze_scene_spatial_relations, analyze_stair_spatial,
    derive_scene_roof_geometry, validate_scene_against_survey,
)
from brickhouse.scene.physical_support import analyze_physical_support
from brickhouse.survey import ArchitecturalSurvey


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene",type=Path)
    parser.add_argument("survey",type=Path)
    parser.add_argument("--functional-evidence",type=Path,help="Report reviewed functional clues against the canonical model.")
    options=parser.parse_args()
    scene_raw=options.scene.read_bytes()
    survey_raw=options.survey.read_bytes()
    scene=ArchitecturalScene.model_validate_json(scene_raw)
    survey=ArchitecturalSurvey.model_validate_json(survey_raw)
    support, support_issues=analyze_physical_support(scene)
    roofs=derive_scene_roof_geometry(scene)
    stair=analyze_stair_spatial(scene)
    spatial=analyze_scene_spatial_relations(scene)
    fidelity=validate_scene_against_survey(survey,scene)
    bbox_pairs={tuple(sorted((p.subject_id,p.object_id))) for p in spatial.pairs if p.overlaps_3d is True}
    functional={}
    if options.functional_evidence:
        from brickhouse.functional_reference_audit import audit_reference_functions
        functional=audit_reference_functions(scene,json.loads(options.functional_evidence.read_text(encoding="utf-8")))
    print(json.dumps({
        **functional,
        "scene_sha256":hashlib.sha256(scene_raw).hexdigest(),
        "survey_sha256":hashlib.sha256(survey_raw).hexdigest(),
        "photographic_status":"not_certified",
        "support_states":Counter(x.state for x in support),
        "support_issues":[x.model_dump(mode="json") for x in support_issues],
        "unresolved_or_contradicted_support":[x.model_dump(mode="json") for x in support if x.state!="proven"],
        "roof_geometry":Counter(r.status for r in roofs),
        "stair_corridors":len(stair.corridors),"stair_endpoint_contacts":len(stair.endpoint_contacts),
        "stair_run_junctions":len(stair.run_junctions),
        "axis_aligned_envelopes":len(spatial.envelopes),
        "intersecting_envelope_pairs_only_not_solid_collision":len(bbox_pairs),
        "survey_fidelity_findings":[x.model_dump(mode="json") for x in fidelity],
    },ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
