from PIL import Image
from pathlib import Path
import json
d=Path(__file__).parent
ims = {
 "view-src-a": (d/"../progressive-blind/rgb/1.jpg", (18,345,590,588)),
 "view-src-b": (d/"../progressive-blind/rgb/6.jpg", (0,485,960,900)),
 "render-17": (d/"../works-public/freiwald/reassembled/model-1.png",(116,375,597,559)),
 "render-81": (d/"../works-public/freiwald/solid-control/model-1.png",(116,375,597,559)),
}
for name,(path,rect) in ims.items():
 Image.open(path).convert("RGB").crop(rect).save(d/f"{name}.jpg",quality=95)
prompt="The target area is under the shallow porch roof, between its two frontmost central posts. Report whether a person can stand just behind the line of these posts, or whether the strip immediately behind them is filled with a continuous vertical surface. Answer OPEN, BLOCKED or UNKNOWN. Give one visible cue about depth: an actual floor strip continuing behind the posts, occlusion of a rear wall, or a close wall hiding the floor. Do not decide based on whether you see posts or a canopy; those can be present in either case. If the floor edge or wall depth cannot be resolved say UNKNOWN."
rows=[
 {"id":"targeted-multiview-photo","photos":["view-src-a.jpg","view-src-b.jpg"],"open_prompt":prompt},
 {"id":"targeted-variant-17","photos":["render-17.jpg"],"open_prompt":prompt},
 {"id":"targeted-variant-81","photos":["render-81.jpg"],"open_prompt":prompt},
]
(d/"targeted.json").write_text(json.dumps(rows,indent=2)+"\n")
