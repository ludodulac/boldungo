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


def pursue_functions(photos: list[PhotoInput], *, client, model: str, max_rounds: int = 2):
    """Discover first, then seek new discriminating features in indexed photos.

    This opt-in path never promotes provider proposals to reviewed evidence.
    Rounds are bounded, additive, and scoped to one unanswered question each.
    """
    from pydantic import BaseModel, ConfigDict, Field, ValidationError
    from brickhouse.functional_reasoning import FunctionalClueObservation, reason_about_objects

    if type(max_rounds) is not int or not 0 <= max_rounds <= 3:
        raise ValueError("max_rounds must be between 0 and 3.")

    class NewClues(BaseModel):
        model_config = ConfigDict(extra="forbid")
        object_id: str
        clues: list[FunctionalClueObservation] = Field(max_length=16)

    evidence = investigate_functions(photos, client=client, model=model)
    initial = reason_about_objects(evidence)
    attempted, history, pass_counts = set(), [], {}
    for _ in range(max_rounds):
        report = reason_about_objects(evidence)
        rows = sorted((o for o in report["objects"] if o["selected_role"] is None),
                      key=lambda o: (pass_counts.get(o["object_id"], 0), o["object_id"]))
        for row in rows:
            question = next((q for q in row["open_questions"] if q["id"] not in attempted), None)
            if question is None:
                continue
            obj = next(o for o in evidence.objects if o.object_id == row["object_id"])
            eligible = sorted(v.photo_index for v in obj.views if v.visibility == "visible")
            if eligible:
                break
        else:
            break
        attempted.add(question["id"])
        pass_counts[obj.object_id] = pass_counts.get(obj.object_id, 0) + 1
        keys = {c.key: c.description for h in FUNCTIONAL_CATALOG[obj.family]
                for c in (*h.supporting_clues, *h.excluding_clues)}
        observed_pairs = {(c.photo_index, c.clue_key) for c in obj.clues if c.status == "observed"}
        ranked = sorted(eligible, key=lambda i: (sum(j == i for j, _ in observed_pairs), i))
        context = {"object_id": obj.object_id, "question": question["question"], "views": [
            v.model_dump(mode="json") for v in obj.views if v.photo_index in eligible],
            "known_clues": sorted(observed_pairs), "roles": row["hypotheses"], "allowed_clues": keys}
        content = [{"type": "input_text", "text": json.dumps(context, ensure_ascii=False)}]
        for i in ranked:
            content.extend(({"type": "input_text", "text": f"Photo {i}"},
                            {"type": "input_image", "image_url": _data_url(photos[i-1]), "detail": "high"}))
        response = client.responses.create(
            model=model, instructions=(
                "Re-examine only the identified object across the indexed photos. Search for NEW visible "
                "features discriminating the roles, including counterevidence. The question and prior clues "
                "are leads, not proof. Confirm correspondence using fixed surroundings; if ambiguous, "
                "return no clue. Return only allowed keys with the original photo index and a tight normalized "
                "region for each directly observed feature. Do not copy previous clues or overwrite observations. "
                "Do not infer missing features from occlusion; an empty list is valid."),
            input=[{"role": "user", "content": content}],
            text={"format": {"type": "json_schema", "name": "boldungo_new_photo_clues",
                              "schema": NewClues.model_json_schema(), "strict": False}},
        )
        event = {"object_id": obj.object_id, "photo_order": ranked, "question": question["question"], "question_id": question["id"],
                 "new_observations": 0}
        try:
            new = NewClues.model_validate_json(response.output_text or "")
            if new.object_id != obj.object_id:
                raise ValueError("Wrong object.")
            additions = []
            for clue in new.clues:
                if clue.photo_index not in eligible or clue.clue_key not in keys:
                    raise ValueError("Out-of-scope clue.")
                pair = clue.photo_index, clue.clue_key
                if clue.status != "observed" or clue.region is None or pair in observed_pairs:
                    continue
                observed_pairs.add(pair)
                # The provider cannot overwrite or collide with identifiers in the dossier.
                additions.append(clue.model_copy(update={"id": f"followup:{len(history)}:{len(additions)}"}))
            if additions:
                payload = evidence.model_dump(mode="json")
                target = next(o for o in payload["objects"] if o["object_id"] == obj.object_id)
                target["clues"].extend(c.model_dump(mode="json") for c in additions)
                evidence = FunctionalEvidence.model_validate(payload)
            event["new_observations"] = len(additions)
            event["status"] = "new_observations" if additions else "no_new_usable_evidence"
        except (ValidationError, ValueError):
            event["status"] = "rejected_response"
        history.append(event)
    return evidence, {"first_pass": initial, "rounds": history, "final": reason_about_objects(evidence)}


def main():
    """Run the experimental OpenAI workflow only with explicit photo consent."""
    import argparse
    from pathlib import Path
    from openai import OpenAI

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("photos", type=Path, nargs="+")
    parser.add_argument("--model", required=True)
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True, help="New JSON output file.")
    parser.add_argument("--allow-provider-upload", action="store_true",
                        help="Explicitly send the supplied images to the configured OpenAI client.")
    args = parser.parse_args()
    if not args.allow_provider_upload:
        parser.error("Opt in to the provider upload, or use the local audit_photo_overlap script.")
    types = {".jpg":"image/jpeg",".jpeg":"image/jpeg",".png":"image/png",".webp":"image/webp"}
    if not 1 <= len(args.photos) <= MAX_VISION_PHOTOS or not 0 <= args.max_rounds <= 3:
        parser.error("Invalid number of photos or investigation rounds.")
    if any(p.suffix.lower() not in types for p in args.photos):
        parser.error("Only JPEG, PNG and WebP files are supported.")
    if args.output.exists() or sum(p.stat().st_size for p in args.photos) > 30_000_000:
        parser.error("Output must be new and photo bytes must not exceed 30 MB.")
    photos = [PhotoInput(p.read_bytes(),types[p.suffix.lower()],p.name) for p in args.photos]
    evidence, log = pursue_functions(photos,client=OpenAI(timeout=90, max_retries=0),
                                    model=args.model,max_rounds=args.max_rounds)
    with args.output.open("x",encoding="utf-8") as file:
        json.dump({"evidence":evidence.model_dump(mode="json"),"investigation":log},file,
                  indent=2,ensure_ascii=False)
        file.write("\n")


if __name__ == "__main__":
    main()
