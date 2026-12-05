"""Opt-in photo investigation driven by the functional knowledge catalogue.

Nothing here runs automatically in production. The caller deliberately supplies
a client and images authorised for that provider. Returned objects/evidence
remain an unreviewed proposal, not edits to Survey or Scene.
"""
from __future__ import annotations

import json

from brickhouse.functional_knowledge import FUNCTIONAL_CATALOG, FUNCTIONAL_CATALOG_VERSION
from brickhouse.functional_reasoning import FunctionalEvidence
from .openai_provider import MAX_VISION_PHOTOS, PhotoInput, _data_url


def investigate_functions(photos: list[PhotoInput], *, client, model: str) -> FunctionalEvidence:
    if not model.strip() or not 1<=len(photos)<=MAX_VISION_PHOTOS:
        raise ValueError(f"A model and 1 to {MAX_VISION_PHOTOS} photos are required.")
    if any(not p.content or p.media_type not in {"image/jpeg","image/png","image/webp"} for p in photos):
        raise ValueError("Functional photo investigation requires nonempty JPEG, PNG or WebP images.")
    if sum(len(p.content) for p in photos)>30_000_000:
        raise ValueError("Photo byte budget exceeded.")
    catalogue = {
        family:[{"role":h.key,"function":h.function,
                 "supporting_clues":{x.key:x.description for x in h.supporting_clues},
                 "excluding_clues":{x.key:x.description for x in h.excluding_clues},
                 "questions":[q.suggested_evidence for q in h.questions]} for h in hs]
        for family,hs in FUNCTIONAL_CATALOG.items()
    }
    instructions = (
        "Investigate the function of detected architectural objects using every indexed photo. "
        "For each object compare the competing roles and actively seek positive evidence that would rule each one out. "
        "Return reviewable visible symptoms and candidate clues only, no hidden reasoning, invented dimensions or final role. "
        "Make one visibility assessment per photo for every object, even when occluded or outside the frame. "
        "Only mark a clue observed when the actual discriminating feature is visible, not merely a rectangular silhouette. "
        "Use named catalogue clue keys; mark inferred clues as inferred. A hidden conduit, route or bearing is unknown. "
        "Do not group local observations into a common object without a stable visual correspondence. "
        "If the function family is out of catalogue, return it as family unknown with no catalogue clues. "
        "This is an unreviewed proposal; use source model_proposed. Do not output corrections, structural certification or dimensions."
    )
    content = [{"type":"input_text","text":json.dumps({"catalogue_version":FUNCTIONAL_CATALOG_VERSION,
                                                      "photo_count":len(photos),"catalogue":catalogue},ensure_ascii=False)}]
    for index, photo in enumerate(photos, start=1):
        content.extend(({"type":"input_text","text":f"Photo {index}"},
                        {"type":"input_image","image_url":_data_url(photo),"detail":"high"}))
    result=client.responses.create(
        model=model, instructions=instructions, input=[{"role":"user","content":content}],
        text={"format":{"type":"json_schema","name":"boldungo_functional_evidence",
                        "schema":FunctionalEvidence.model_json_schema(),"strict":False}},
    )
    payload=json.loads(result.output_text)
    if not isinstance(payload,dict) or payload.get("photo_count")!=len(photos):
        raise ValueError("Functional evidence must cover the supplied photo count.")
    payload["source"]="model_proposed"
    return FunctionalEvidence.model_validate(payload)
