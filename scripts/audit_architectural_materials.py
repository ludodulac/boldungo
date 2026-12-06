"""Local CLIP image-patch material alternatives, tested for prompt/context sensitivity."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image,ImageOps

SOURCE="https://huggingface.co/openai/clip-vit-base-patch32/tree/3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268"
LABELS={
    "bois":("weathered wooden boards","visible timber with wood grain"),
    "enduit":("painted plaster render on an exterior wall","a textured rendered wall surface"),
    "béton":("rough exposed concrete","cast concrete surface"),
    "pierre":("natural stone masonry","rough stones laid as masonry"),
    "métal":("dark sheet metal","bent metal flashing or cladding"),
    "vitrage":("window glass","transparent or reflective glazing"),
    "voirie":("asphalt road paving","street pavement aggregate"),
    "indéterminé":("an ambiguous image patch of an unknown material","a shadow or a visually unclear surface"),
}
# The labelled patches are review proposals, not validation labels. Their
# nominal location is defined by generic relative coordinates, never metres.
HOUSE={
    "garde-corps jardin":(3,(.51,.551,.656,.625)),
    "mur haut côté rue":(2,(.22,.274,.52,.486)),
    "soubassement côté rue":(2,(.22,.547,.60,.668)),
    "mur du palier":(4,(.52,.438,.68,.513)),
    "zone de rive incertaine":(5,(.63,.333,.77,.395)),
    "baie avant":(1,(.654,.341,.741,.405)),
    "surface de la rue":(1,(.25,.737,.46,.802)),
}
PUBLIC={
 "sceaux":{"parement public":(1,(.41,.36,.59,.56))},
 "herz":{"parement public":(1,(.42,.37,.62,.56))},
}


def patch_at(image, box, padding):
    x,y,r,b=box
    dx=(r-x)*padding; dy=(b-y)*padding
    return image.crop((max(0,round((x-dx)*image.width)),max(0,round((y-dy)*image.height)),
                       min(image.width,round((r+dx)*image.width)),min(image.height,round((b+dy)*image.height))))


def summarize(logits):
    logits=np.asarray(logits,dtype=float)
    if logits.shape!=(4,len(LABELS)) or not np.isfinite(logits).all():
        raise ValueError("Expected finite scores for both prompts in both crops")
    winners=[list(LABELS)[i] for i in np.argmax(logits,axis=1)]
    ranks=[np.argsort(r)[::-1][:2] for r in logits]
    margins=np.sort(logits,axis=1)[:,-1]-np.sort(logits,axis=1)[:,-2]
    return {"first_rankings":winners,"alternatives_top2":sorted({list(LABELS)[k] for row in ranks for k in row}),
            "stable_top_across_four_trials":winners[0] if len(set(winners))==1 else None,
            "smallest_raw_margin":float(min(margins)),
            "material_certified":False}


def deny(event,_):
    if event in {"socket.connect","socket.connect_ex","socket.getaddrinfo","socket.sendto"}:
        raise PermissionError("The material audit is offline only.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--scope",choices=("house",*PUBLIC),required=True)
    parser.add_argument("photos",type=Path,nargs="+")
    a=parser.parse_args()
    with (a.model/"pytorch_model.bin").open("rb") as f:
        digest=file_digest(f,"sha256").hexdigest()
    if digest!=a.sha256:
        parser.error("Use a SHA-256 verified official checkpoint")
    os.environ.update(HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
    sys.addaudithook(deny)
    import torch
    from transformers import CLIPModel,CLIPProcessor

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    model=CLIPModel.from_pretrained(a.model,local_files_only=True,use_safetensors=False,weights_only=True).eval()
    proc=CLIPProcessor.from_pretrained(a.model,local_files_only=True)
    patches=HOUSE if a.scope=="house" else PUBLIC[a.scope]
    if len(a.photos)<max(v[0] for v in patches.values()):
        parser.error("Missing ordered input image")
    images=[]
    for p in a.photos:
        with Image.open(p) as im:
            images.append(ImageOps.exif_transpose(im).convert("RGB"))
    result={}
    for name,(index,box) in patches.items():
        photos=[patch_at(images[index-1],box,f) for f in (0.,.4)]
        rows=[]
        for i in (0,1):
            prompts=[("a close-up of "+p[i]) for p in LABELS.values()]
            encoding=proc(text=prompts,images=photos,return_tensors="pt",padding=True)
            with torch.inference_mode():
                rows.extend(model(**encoding).logits_per_image.numpy())
        result[name]=summarize(rows)
    report={"scope":a.scope,"source":SOURCE,"checkpoint_sha256":digest,"owner_dimensions_used":0,
            "protocol":"reviewed patch proposals, two crop margins and two text prompts; no validated material labels",
            "results":result}
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
