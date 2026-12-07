"""Combine independent diagnostics without allowing a camera fit to set building dimensions."""
import json
from pathlib import Path

here=Path(__file__).parent
def read(name):return json.loads((here/name).read_text())

def decide(rectified, street_pose, portal):
    """Report decisions with explicit scopes; never convert local fit to survey geometry."""
    valid_apertures = all(v["after_pp"]<v["before_pp"] for v in rectified.values())
    pose0=street_pose['old_held']['rms_px']
    pose1=street_pose['new_held']['rms_px']
    valid_foot=sum(1 for r in portal['focal_sensitivity']
                   if r['valid_cheirality'] and r['alternative_p5_heldout_foot_px']
                        < r['geometry_holdout_foot_either_view_px'][1])
    return {
        "pignon_apertures": {"decision": "retain_detail_revision" if len(rectified)>=4 and valid_apertures else "keep_base",
                             "scope":"horizontal agreement on one rectified wall; not survey scale"},
        "p2_pose": {"decision":"leave_unregistered" if None in (pose0,pose1) or pose1>=pose0 else "compare_visually",
                    "held_rms_px":[pose0,pose1]},
        "p4_p5_portal": {"decision":"keep_local_variant_only" if valid_foot else "keep_base",
                         "passing_focal_hypotheses":valid_foot,
                         "scope":"no 3D registration to whole house and no evidence for interior depth"},
        "house_scale": {"decision":"no_metric_rescale",
                        "scope":"usual component dimensions are priors and some faces lack corroboration"},
    }

if __name__=='__main__':
    print(json.dumps(decide(read('facade-held-results.json'),read('street-result.json'),
                            read('../multiview-architecture/results.json')), indent=2))
