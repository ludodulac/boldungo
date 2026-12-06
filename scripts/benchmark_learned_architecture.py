"""Generate an architecture-only comparison and a separately labelled LEGO preview."""
from __future__ import annotations

import argparse
import json
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from brickhouse.render_inspection import Camera, render_views, scene_sha256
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



def open_access(photos, miter):
    paths = ref.validate_photos(photos)
    option, report = constructive.build(paths,"constructive",miter_landing=True,open_landing_access=True)
    inputs = {o.object_id:scene_sha256((o,)) for o in miter}
    outputs = {o.object_id:scene_sha256((o,)) for o in option}
    changed = {key for key in inputs.keys()|outputs.keys() if inputs.get(key)!=outputs.get(key)}
    if changed != {"portal-lintel","portal-upstand-left","portal-upstand-right"}:
        raise ValueError(f"Unrelated or missing access change: {changed}")
    return option,report


def probe_access(mesh, arrival):
    """Check low-level crossing at the joint, not human or statutory clearance."""
    x,y,z = arrival
    solids = [ref.xyz_bounds((o,)) for o in mesh if o.object_id.startswith("portal-")]
    # These four constructed portal components are exact axis-aligned blocks.
    blocked = lambda px,pz: any(lo[0]<=px<=hi[0] and lo[2]<=pz<=hi[2]
                                 and lo[1]<=y and hi[1]>=y-.043
                                 for b in solids for lo,hi in [(b["minimum"],b["maximum"])])
    results = [blocked(x+dx,z+dz) for dx in (-.04,-.02,0,.02,.04)
               for dz in (.008,.02,.033,.048,.065)]
    return {"sample_count":len(results),"blocked":sum(results),
            "below_deck_lintel_retained":blocked(x,z-.026),
            "scope":"Above-floor portal blocks at the modeled seam only; not full-route or regulatory clearance"}


def landing_closeup(prior, miter, candidate, out):
    """Same-camera detail. No changes to the surfaces for illustration."""
    views = (Camera("joint-dessus",(-.73,1.73,.88),(-.155,1.075,.275),1.85,focal_px=1290),
             Camera("joint-cote",(-1.11,1.58,.42),(-.16,1.09,.23),1.85,focal_px=1430))
    board = Image.new("RGB",(2250,1120),"#f5f6f8")
    draw = ImageDraw.Draw(board)
    large = ImageFont.truetype("DejaVuSans.ttf",32)
    small = ImageFont.truetype("DejaVuSans.ttf",24)
    draw.text((25,12),"Raccord escalier–palier : détail de la géométrie provisoire",font=large,fill="#28323b")
    items = ((prior,"1. Une rive hors du palier"),(miter,"2. Bords jointifs mais accès bouché"),
             (candidate,"3. Accès provisoirement ouvert"))
    for j,(mesh,label) in enumerate(items):
        draw.text((25+j*750,66),label,font=small,fill="#28323b")
        frames = render_views(mesh,views,width=720,height=480)
        for k,frame in enumerate(frames):
            board.paste(Image.open(BytesIO(frame.image_png)).convert("RGB"),(15+j*750,104+k*494))
    board.save(out/"landing-detail.webp",quality=90)


def run(photos, out):
    base, seam_only, prior, seam_report = build(photos)
    candidate, current = open_access(photos,seam_only)
    display = apply_lego_profile(candidate, independent_house_lego_profile(candidate))
    assert scene_sha256(candidate) == display.architecture_sha256
    renders = {name:ref.display_mesh(mesh,out,name) for name,mesh in
               (("prior",base),("alternative",candidate),("lego-preview",display.meshes))}
    ref.display_board(out,("prior","alternative","lego-preview"),
                      ("Architecture précédente","Variante du raccord","Aperçu LEGO distinct"),
                      "BOLDÜNGO : l’architecture d’abord, les choix LEGO à part","comparatif")
    landing_closeup(base,seam_only,candidate,out)
    proxies = {}
    components = {}
    for key,mesh,report in (("prior",base,prior),("seam_only_rejected",seam_only,seam_report),
                            ("alternative",candidate,current)):
        arrival = report["geometry"]["stair"]["flight_points"][-1]
        components[key] = ref.component_audit(mesh,arrival)
        components[key]["landing_access"] = probe_access(mesh,arrival)
        proxies[key],_ = ref.proxy_scores(mesh,out,key)
    return {"architecture_metrically_validated":False,"owner_dimensions_used":0,
            "canonical_scene_changed":False,"render_fingerprints":renders,
            "geometry_inspections":components,
            "appearance_proxy":proxies,
            "unchanged_families":["main volume","street and garden openings","terrain","timber deck",
                                  "timber post","masonry landing slab and below-floor lintel"],
            "hypothesis":"mitered seam plus provisional above-floor access; modeled fit, no metric or load verification",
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
