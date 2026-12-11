"""Generate separately mirrored / downsampled inverse-depth maps, offline."""
import os
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0,str(Path(__file__).resolve().parents[4]/"scripts"))
from audit_architectural_depth import deny_network, load_local_depth

def main():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    sys.addaudithook(deny_network)
    import torch
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    infer=load_local_depth(Path(sys.argv[1]))
    out=Path(sys.argv[3])
    out.mkdir(parents=True,exist_ok=True)
    for p in sorted(Path(sys.argv[2]).glob("*.jpg")):
        with Image.open(p) as raw:
            rgb=np.asarray(ImageOps.exif_transpose(raw).convert("RGB"))
        np.save(out/(p.stem+".npy"),infer(np.ascontiguousarray(rgb[:,::-1]),392)[:,::-1])

if __name__=="__main__":
    main()
