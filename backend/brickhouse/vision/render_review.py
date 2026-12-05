"""Opt-in multimodal review of architectural render evidence.

This never runs implicitly: the caller chooses a configured client and decides
whether the rendered images may leave the machine. Provider suggestions are
hypotheses; neither they nor a visually consistent render grant certification.
"""
from __future__ import annotations

import base64
from dataclasses import asdict
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from brickhouse.render_inspection import RenderedView


class RenderFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    view_id: str
    object_id: str | None
    observable_symptom: str = Field(min_length=1, max_length=400)
    geometry_question: str = Field(min_length=1, max_length=400)
    category: Literal["floating", "collision", "support", "connection", "roof_gable", "position", "other"]
    confidence: Literal["low", "medium", "high"]


class RenderImageReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: list[RenderFinding] = Field(max_length=32)
    unknowns: list[str] = Field(max_length=32)


def review_render_images(views: tuple[RenderedView, ...], *, client, model: str) -> dict:
    if not 1 <= len(views) <= 8 or not model.strip():
        raise ValueError("review requires a model and between one and eight rendered views")
    if len({v.scene_sha256 for v in views}) != 1:
        raise ValueError("cannot review images from different scene revisions")
    if len({v.camera.view_id for v in views}) != len(views):
        raise ValueError("duplicate view identifier")
    content = []
    for view in views:
        geometry = {
            "view_id": view.camera.view_id,
            "camera": asdict(view.camera),
            "image_size_px": [view.width, view.height],
            "object_pixels": [asdict(item) for item in view.object_pixels],
        }
        if len(geometry["object_pixels"]) > 256:
            raise ValueError("review exceeds per-view object budget")
        content.append({"type": "input_text", "text": json.dumps(geometry, ensure_ascii=False)})
        encoded = base64.b64encode(view.image_png).decode("ascii")
        content.append({"type": "input_image", "image_url": "data:image/png;base64," + encoded, "detail": "high"})
    response = client.responses.create(
        model=model,
        instructions=(
            "Audit the supplied computer-generated architectural renders, all from one scene. "
            "Locate visible anomalies using view IDs and measured object pixel bounds. Look for "
            "apparently unsupported/floating elements, overlaps, implausible connections, "
            "roof-to-gable mismatches, and positioning. For each finding separate the visible "
            "symptom from a geometric question to verify. Set object_id to null if attribution "
            "is uncertain. Objects with no labelled visible pixels may be occluded; do not infer "
            "nonexistence. Do not compare to source photographs: none are provided here. "
            "Return unresolved unknowns even when there are no findings. Do not pass, fix, "
            " certify or claim fidelity from a render."
        ),
        input=[{"role": "user", "content": content}],
        text={"format": {"type": "json_schema", "name": "boldungo_render_review",
                         "schema": RenderImageReview.model_json_schema(), "strict": False}},
    )
    result = RenderImageReview.model_validate_json(response.output_text)
    by_view = {
        view.camera.view_id: {o.object_id for o in view.object_pixels if o.visible_pixels}
        for view in views
    }
    for finding in result.findings:
        if finding.view_id not in by_view:
            raise ValueError("render review cited an unknown view")
        if finding.object_id is not None and finding.object_id not in by_view[finding.view_id]:
            raise ValueError("render review cited an object not visible in its reported view")
    return {"scene_sha256": views[0].scene_sha256,
            "image_sha256": {v.camera.view_id: v.image_sha256 for v in views},
            "model": model, "kind": "hypotheses_only", "photo_comparison": "not_performed",
            "structural_certification": False, **result.model_dump()}
