"""Evaluate simple conservative readouts from hand-annotated external controls."""
from hashlib import sha256
import json
from brickhouse.vision.inverse_evidence import Cue, assess_feature
from pathlib import Path

HERE = Path(__file__).parent

def readout(question, cues):
    visible = set(cues)
    if question == "opening":
        if "mouth_outline" not in visible:
            return "unknown"
        through = {"continuous_route", "far_background"} <= visible
        blocked = {"continuous_solid_at_threshold", "masonry_in_opening"} <= visible
        if through != blocked:
            return "through_visible" if through else "blocked_visible"
    elif question == "contact" and {"interlocking_seam", "joining_pegs"} <= visible:
        return "join_visible"
    return "unknown"

def unified_readout(view, question, cues):
    raw = readout(question, cues)
    kind = {"through_visible": "traversed_exit", "blocked_visible": "face_continuous",
            "join_visible": "contact_traced"}.get(raw, "projected_contact")
    feature = "contact" if question == "contact" else "passage"
    return assess_feature([Cue(view, kind, raw != "unknown")])[feature]

def main():
    data = json.loads((HERE / "controls.json").read_text())
    for example in data["cases"]:
        image = HERE / example["image"]
        if image.exists():
            assert sha256(image.read_bytes()).hexdigest() == example["sha256"]
        width, height = example["annotation_size"]
        cues = example["cues"]
        assert all(0 <= x < width and 0 <= y < height for trace in cues.values() for x, y in trace)
        q = example["question"]
        got = readout(q, cues)
        assert got == example["expected"], (example["id"], got)
        merged = unified_readout(example["id"], q, cues)
        assert merged.status == "provisional"
        assert merged.alternative == {"through_visible":"through", "blocked_visible":"no_opening_in_face",
                                      "join_visible":"shared_contact"}[got]
        print(example["id"], got, merged.status)
        for omitted in example["remove_each"]:
            assert readout(q, set(cues) - {omitted}) == "unknown"
            assert unified_readout(example["id"], q, set(cues) - {omitted}).status == "unknown"
            print("  sans", omitted, "→ unknown")
    conflict = {"mouth_outline", "continuous_route", "far_background", "continuous_solid_at_threshold", "masonry_in_opening"}
    assert readout("opening", conflict) == "unknown"
    assert readout("contact", {"projected_alignment"}) == "unknown"

if __name__ == "__main__":
    main()
