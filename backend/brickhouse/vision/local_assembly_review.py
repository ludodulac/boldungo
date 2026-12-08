"""Offline multimodal proposals for architectural inspection, never verdicts.

The caller supplies thumbnails from the same authorized environment. The
model process can only return text; an external geometry and visibility gate
must verify any resulting candidate before a progressive rollback.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import http.client
from io import BytesIO
import json
from pathlib import Path
import re
from time import monotonic

from PIL import Image, ImageOps

_ALLOWED = {"A", "B", "UNKNOWN"}
_ISSUES = {"identity", "shape", "orientation", "proportions", "missing_component",
           "blocked_void", "support", "joint", "camera", "unknown"}
_MAX_ANSWER = 20_000
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,62}\Z")


def thumbnail(path, *, max_side=768):
    """Emit a small JPEG without Exif, path, GPS or other file metadata."""
    if not 128 <= max_side <= 1024:
        raise ValueError("max_side outside the supported thumbnail range")
    with Image.open(Path(path)) as raw:
        img = ImageOps.exif_transpose(raw).convert("RGB")
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out = BytesIO()
        img.save(out, format="JPEG", quality=86)
    return out.getvalue()


def _message(prompt, frames):
    if not 1 <= len(frames) <= 6 or any(not f.startswith(b"\xff\xd8") for f in frames):
        raise ValueError("provide one to six local JPEG thumbnails")
    return [{"role": "user", "content": [
        *[{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,"
           + base64.b64encode(frame).decode("ascii")}} for frame in frames],
        {"type": "text", "text": prompt}
    ]}]


class LoopbackVLM:
    """Only direct IPv4 loopback; no proxies, DNS, HTTP redirects or remote URLs."""
    def __init__(self, port, api_key, *, timeout=120):
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("a loopback port >=1024 is required")
        if not api_key or "\n" in api_key or "\r" in api_key:
            raise ValueError("a local server key is required")
        self.port, self.api_key, self.timeout = port, api_key, timeout

    def ask(self, prompt, frames, *, max_tokens=192, response_format=None):
        request = {"model": "local", "messages": _message(prompt, frames),
                   "temperature": 0, "max_tokens": max_tokens, "stream": False}
        if response_format is not None:
            request["response_format"] = response_format
        timer = monotonic()
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        try:
            con.request("POST", "/v1/chat/completions", json.dumps(request).encode(),
                        {"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key})
            resp = con.getresponse()
            if resp.status != 200:
                raise RuntimeError(f"Local inference failed with HTTP {resp.status}")
            data = resp.read(2_000_001)
            if len(data) > 2_000_000:
                raise ValueError("local model response exceeds limit")
            raw = json.loads(data)["choices"][0]["message"]["content"]
            if not isinstance(raw, str) or len(raw) > _MAX_ANSWER:
                raise ValueError("invalid local model response")
            return raw, round(monotonic() - timer, 3)
        finally:
            con.close()


@dataclass(frozen=True)
class Review:
    choice: str
    issue: str
    cue: str
    parsed: bool


def parse_review(raw):
    """Accept only a small record. Untrusted replies never become geometry/code."""
    if not isinstance(raw, str) or len(raw) > _MAX_ANSWER:
        return Review("UNKNOWN", "unknown", "", False)
    value = raw.strip()
    if value.startswith("```json") and value.endswith("```"):
        value = value[7:-3].strip()
    try:
        row = json.loads(value)
    except (ValueError, RecursionError):
        return Review("UNKNOWN", "unknown", "", False)
    if not isinstance(row, dict) or set(row) != {"choice", "issue", "cue"}:
        return Review("UNKNOWN", "unknown", "", False)
    choice, issue, cue = row["choice"], row["issue"], row["cue"]
    if (not all(isinstance(x, str) for x in (choice, issue, cue))
            or choice not in _ALLOWED or issue not in _ISSUES or len(cue) > 400):
        return Review("UNKNOWN", "unknown", "", False)
    return Review(choice, issue, cue, True)


def compare(client, photo, first, second, *, feature, max_side=672):
    """Present same reference and swaps to reveal preference for image order."""
    return compare_views(client, [photo], first, second, feature=feature, max_side=max_side)


def compare_views(client, photos, first, second, *, feature, max_side=672):
    if not isinstance(feature, str) or not _TOKEN.fullmatch(feature):
        raise ValueError("feature must be a short architectural identifier")
    photos = tuple(photos)
    if not 1 <= len(photos) <= 4:
        raise ValueError("provide one to four photo references per review")
    refs = [thumbnail(p, max_side=max_side) for p in photos]
    a, b = [thumbnail(p, max_side=max_side) for p in (first, second)]
    if a == b:
        raise ValueError("alternatives have identical visible thumbnails")
    prompt = (
        f"The first {len(refs)} images are reference photos of one building; "
        "the last two are render A then render B. Focus only on the following architectural "
        f"feature: {feature}. Which render is more faithful in the way the visible parts "
        "fit together? Ignore colour and framing. If changed perspective or occlusion "
        "prevents comparison, choose UNKNOWN. Use one JSON object only, exactly the fields "
        'choice ("A","B","UNKNOWN"), issue (' + ",".join(sorted(_ISSUES)) +
        '), cue (one short visible observation, not a dimension).'
    )
    raw_a, sec_a = client.ask(prompt, (*refs, a, b))
    raw_b, sec_b = client.ask(prompt, (*refs, b, a))
    ab, ba = parse_review(raw_a), parse_review(raw_b)
    agreement = (ab.choice, ba.choice) in (("A", "B"), ("B", "A"))
    same_issue = ab.issue == ba.issue and ab.issue not in {"unknown", "camera"}
    usable = agreement and same_issue and bool(ab.cue.strip()) and bool(ba.cue.strip())
    return {
        "feature": feature,
        "observations": [{"order": order, "answer": parsed.__dict__, "seconds": seconds,
                          "raw": raw} for order, parsed, seconds, raw in
                         (("forward", ab, sec_a, raw_a), ("reversed", ba, sec_b, raw_b))],
        "order_consistent": agreement,
        "proposal": ({"pick": "first" if ab.choice == "A" else "second",
                      "issue": ab.issue, "observed_cues": [ab.cue, ba.cue]} if usable else None),
        "verified": False,
        "acceptance": "independent architectural and geometry review required",
    }


def as_progressive_hint(result, *, stage, candidate_id, source_ids):
    """Bridge the multimodal experiment to the progressive review contract.

    This cannot target a rollback or assert a contradiction, even if a caller
    accidentally puts a truthy "verified" field in external model output.
    Use separate independent evidence to reject or promote an assembly.
    """
    sources = tuple(source_ids)
    if (type(stage) is not int or not 1 <= stage <= 6 or not isinstance(candidate_id, str)
            or not candidate_id or not sources or len(set(sources)) != len(sources)
            or any(not isinstance(s, str) or not _TOKEN.fullmatch(s) for s in sources)):
        raise ValueError("review requires a stage, candidate, and unique source IDs")
    return {"stage": stage, "candidate_id": candidate_id,
            "source": "local multimodal A/B: " + ", ".join(sources),
            "verdict": "uncertain", "verified": False,
            "proposal": result.get("proposal"),
            "order_consistent": result.get("order_consistent") is True,
            "method": "loopback_multimodal_only"}
