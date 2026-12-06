"""Apply learned overlap evidence to architectural priorities for this experiment."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from brickhouse.scene.learned_guidance import PhotoInquiry, ViewOverlap, prioritize_inquiries

# Reviewed visibility only. These choices do not enter either matcher and
# no manually annotated homologous points are used in inference.
QUESTIONS = (
    PhotoInquiry("grands volumes et façades principales",(1,2,3,4,5),
                 "Relier réellement des angles d'un même mur ou de la même toiture aux cinq vues."),
    PhotoInquiry("volée d'escalier et palier maçonné",(3,4,5),
                 "Chercher séparément les deux bords de l'arrivée et les jambages du passage."),
    PhotoInquiry("platelage et appuis bois",(3,4,5),
                 "Séparer le platelage, le garde-corps et le contact du poteau avec le sol."),
    PhotoInquiry("niveaux du terrain",(2,3,4,5),
                 "Relier les niveaux de rue et du jardin sans confondre perspective et pente."),
    PhotoInquiry("ouvertures visibles",(2,3,4,5),
                 "Prouver l'identité des mêmes ouvertures avant tout déplacement 3D."),
)


def reconcile(dust, mast, vggt, vggt_local=None):
    overlaps = []
    if dust:
        for p in dust["pairs"]:
            overlaps.append(ViewOverlap("DUSt3R",*p["views"],
                           p["dust3r"]["status"] in {"epipolar_candidate","nonplanar_candidate"}))
    if mast:
        for pair,p in mast["sets"]["private"]["mast3r"]["pairs"].items():
            overlaps.append(ViewOverlap("MASt3R",*map(int,pair.split("-")),p["edge_supported"]))
    # VGGT pose residuals are a different experiment; never use them as a
    # positive pair vote, and never average their pixels with learned matches.
    vg_state = "not_run_or_not_provided" if vggt is None else "see separate pose_and_depth audit"
    depth_seed = None
    if vggt_local:
        before = vggt_local["scores"]["baseline"]["depth_median_pct_raster"]
        after = vggt_local["scores"]["pair_only"]["depth_median_pct_raster"]
        if (vggt_local.get("neither_model_used_audit_features") and before > after > 0
                and vggt_local["fixed_reference_matches"]>=16
                and min(vggt_local["occupied_cells"])>=3):
            depth_seed={"views":[4,5],"independent_feature_count":vggt_local["fixed_reference_matches"],
                        "depth_error_pct_before":before,"depth_error_pct_after":after,
                        "status":"seed_for_separate_calibration_attempt_only",
                        "merge_into_scene":False}
    return {"architecture_canonical_replaced":False,
            "vggt_local_depth_seed":depth_seed,
            "vggt_pose_diagnostic":vg_state,
            "scope":"Image-space leads from the same five inputs. Candidate pairs do not identify a building part.",
            "inquiries":prioritize_inquiries(QUESTIONS,overlaps)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dust","mast","vggt","vggt-local","output"):
        parser.add_argument(f"--{name}",type=Path,required=name=="output")
    a=parser.parse_args()
    args=[json.loads(p.read_text()) if p else None for p in (a.dust,a.mast,a.vggt,a.vggt_local)]
    a.output.write_text(json.dumps(reconcile(*args),ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    main()
