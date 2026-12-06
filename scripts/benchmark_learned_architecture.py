"""Generate an architecture-only comparison and a separately labelled LEGO preview."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from brickhouse.render_inspection import scene_sha256
from brickhouse.scene.lego_personalization import apply_lego_profile, independent_house_lego_profile
from scripts import benchmark_independent_house as ref, reconstruct_constructive_house as constructive


def build(photos):
    paths = ref.validate_photos(photos)
    base, prior = constructive.build(paths, "constructive")
    alternate, current = constructive.build(paths, "constructive", miter_landing=True)
    # This alternative must not mediate uncertain learned correspondence into
    # scale or pose. It is an architectural fit between two nominal envelopes.
    edited = {a.object_id for a,b in zip(base,alternate,strict=True) if scene_sha256((a,)) != scene_sha256((b,))}
    expected = {"stair-upper", "stair-upper-parapet--1", "stair-upper-parapet-1"}
    if edited != expected:
        raise ValueError(f"Unrelated or missing geometry change: {edited ^ expected}")
    return base, alternate, prior, current


def run(photos, out):
    base, candidate, prior, current = build(photos)
    display = apply_lego_profile(candidate, independent_house_lego_profile(candidate))
    assert scene_sha256(candidate) == display.architecture_sha256
    renders = {name:ref.display_mesh(mesh,out,name) for name,mesh in
               (("prior",base),("alternative",candidate),("lego-preview",display.meshes))}
    ref.display_board(out,("prior","alternative","lego-preview"),
                      ("Architecture précédente","Variante du raccord","Aperçu LEGO distinct"),
                      "BOLDÜNGO : l’architecture d’abord, les choix LEGO à part","comparatif")
    proxies = {}
    components = {}
    for key,mesh,report in (("prior",base,prior),("alternative",candidate,current)):
        components[key] = ref.component_audit(mesh,report["geometry"]["stair"]["flight_points"][-1])
        proxies[key],_ = ref.proxy_scores(mesh,out,key)
    return {"architecture_metrically_validated":False,"owner_dimensions_used":0,
            "canonical_scene_changed":False,"render_fingerprints":renders,
            "geometry_inspections":components,
            "appearance_proxy":proxies,
            "unchanged_families":["main volume","street and garden openings","terrain","timber deck",
                                  "timber post","masonry landing and portal"],
            "hypothesis":"mitered seam: width and centreline retained; nominal contact, no new photo calibration",
            "lego_preview":{"profile":display.profile_id,"mesh_count":len(display.meshes),
                           "architecture_sha256":display.architecture_sha256,
                           "display_sha256":display.display_sha256,
                           "architectural_evidence":display.architectural_evidence,
                           "assembly_validated":display.assembly_validated,
                           "edits":{e.object_id:e.choice for e in display.edits}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,default=ref.PHOTOS)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    result = run(args.photos,args.output)
    (args.output/"architecture-audit.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
