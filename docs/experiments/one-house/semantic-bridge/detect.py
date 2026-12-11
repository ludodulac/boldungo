"""Offline role proposals; no boxes, landmarks or masks supplied by a person."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/"scripts"))
import audit_architectural_objects as detector

# Same two prompts per role and two scales as the inherited detector. Include
# the beam itself rather than treating an entire roof as a structural beam.
detector.ROLES = {
    "wall": ("wall", "exterior facade wall"),
    "window": ("window", "glazed exterior window"),
    "door": ("door", "outside entrance door"),
    "roof": ("roof", "pitched building roof"),
    "post": ("support post", "vertical column"),
    "beam": ("beam", "horizontal wooden beam"),
    "steps": ("steps", "outdoor stair treads"),
    "deck": ("wooden deck", "raised outdoor timber deck floor"),
    "ground": ("ground", "surface of surrounding terrain"),
}
if __name__ == "__main__":
    detector.main()
