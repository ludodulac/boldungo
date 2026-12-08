"""Offline image-only MapAnything (official Apache checkpoint), PyTorch CPU."""
import argparse
import errno
import hashlib
import json
import os
import resource
import socket
import time
from pathlib import Path


def require_filter():
    # The kernel, not a Python monkeypatch, must deny socket creation.
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
        try:
            s = socket.socket(family, socket.SOCK_STREAM)
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.EACCES):
                raise
        else:
            s.close()
            raise RuntimeError("offline kernel filter not present: refusing to read inputs")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--weights", type=Path, required=True)
    p.add_argument("--dino", type=Path, required=True)
    p.add_argument("--edge", type=int, default=504)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--square", action="store_true", help="Letterbox to square for mixed orientations")
    p.add_argument("--arrays", type=Path, required=True)
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--amp", action="store_true")
    p.add_argument("--private", action="store_true", help="Enforce kernel isolation before reading any image.")
    p.add_argument("images", nargs="+")
    a = p.parse_args()
    if a.private:
        require_filter()
    if len(a.images) < 2:
        raise ValueError("use at least two images")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch
    import cv2
    from PIL import Image, ImageOps
    import numpy as np
    from safetensors.torch import safe_open
    from mapanything.models import MapAnything
    from mapanything.utils.device import get_amp_dtype

    original_hub_load = torch.hub.load

    def local_dino(repo, name, *args, **kw):
        if repo != "facebookresearch/dinov2":
            raise ValueError(f"unapproved dynamic repository: {repo}")
        # The official checkpoint covers the whole model. Never load a second set of weights.
        kw.update(source="local", pretrained=False)
        return original_hub_load(str(a.dino.resolve()), name, *args, **kw)

    torch.hub.load = local_dino
    torch.set_num_threads(a.threads)
    torch.set_num_interop_threads(1)
    torch.set_autocast_cache_enabled(False)
    start = time.monotonic()
    weights = a.weights / "model.safetensors"
    config_path = a.weights/"config.json"
    hashes = {
        weights: "c5606f982ca7e70ca94deb152107cc105b1db5f45316d25a2f84e2ee212be2f5",
        config_path: "aa46cb2ed5a62bf9f421bea580f99d2905df5e7db31f451c6c56780d4eb89c85",
    }
    for file, expected_hash in hashes.items():
        with file.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest() != expected_hash:
                raise ValueError(f"official pinned digest mismatch: {file.name}")
    verified = time.monotonic()
    # Restore the original constructor import hook after the strict local load.
    try:
        model = MapAnything(**json.loads(config_path.read_text())).eval()
    finally:
        torch.hub.load = original_hub_load
    state = model.state_dict()
    with safe_open(str(weights), framework="pt", device="cpu") as src:
        actual = set(src.keys())
        expected = set(state)
        shared = lambda t: (t.data_ptr(), t.shape, t.stride(), t.dtype)
        loaded_storage = {shared(state[k]) for k in actual & expected}
        missing = [k for k in expected-actual if shared(state[k]) not in loaded_storage]
        if missing or actual-expected:
            raise ValueError(f"checkpoint mismatch ({len(missing)} missing/{len(actual-expected)} extra)")
        omitted_aliases = len(expected-actual)
        with torch.no_grad():
            for k in actual:
                dst = state[k]
                value = src.get_tensor(k)
                if dst.shape != value.shape:
                    raise ValueError(f"checkpoint shape mismatch at {k}")
                dst.copy_(value)
    del state
    n_params = sum(t.numel() for t in model.parameters())
    ready = time.monotonic()
    print(f"Strict load: {n_params:,} parameters, {ready-start:.1f}s", flush=True)

    # Consistent output raster for all views; with exact letterbox bookkeeping and EXIF normalization.
    ro = [np.asarray(ImageOps.exif_transpose(Image.open(f)).convert("RGB")) for f in a.images]
    shapes = [(im.shape[1], im.shape[0]) for im in ro]
    hw_ratio = 1. if a.square else np.median([h / w for w, h in shapes])
    w0 = max(14, round(a.edge/max(1.,hw_ratio)/14)*14)
    h0 = max(14, round(a.edge*min(1.,hw_ratio)/14)*14)
    views, margins = [], []
    for i, (im, (w,h)) in enumerate(zip(ro, shapes)):
        s = min(w0/w,h0/h)
        w1,h1 = round(w*s),round(h*s)
        x,y = (w0-w1)//2, (h0-h1)//2
        image = np.full((h0,w0,3), 127, dtype=np.uint8)
        image[y:y+h1,x:x+w1] = cv2.resize(im,(w1,h1),interpolation=cv2.INTER_AREA)
        z = (image/255.-np.array([.485,.456,.406]))/np.array([.229,.224,.225])
        views.append({"img":torch.tensor(z.transpose(2,0,1)[None], dtype=torch.float32),
                      "data_norm_type":["dinov2"], "true_shape":np.array([[h0,w0]]),
                      "idx":i,"instance":str(i)})
        margins.append((x,y,x+w1,y+h1))
    ran = time.monotonic()
    with torch.inference_mode():
        pred = model.infer(views, memory_efficient_inference=True, minibatch_size=1,
                           use_amp=a.amp, amp_dtype="bf16", apply_mask=False, mask_edges=False)
    duration = time.monotonic()-ran
    get = lambda k: np.stack([x[k][0].cpu().float().numpy() for x in pred])
    depth = get("depth_z")[...,0]
    k = get("intrinsics")
    rt = np.linalg.inv(get("camera_poses"))[:,:3]
    conf = get("conf")
    if not (np.isfinite(depth).all() and np.isfinite(k).all() and np.isfinite(rt).all()):
        raise RuntimeError("nonfinite outputs")
    np.savez_compressed(a.arrays,depth=depth,k=k,rt=rt,masks=margins,confidence=conf)
    info = {"views":len(views),"raster_wh":[w0,h0],"weight_sha256":hashes[weights],
            "dtype":str(get_amp_dtype(model.device, "bf16") if a.amp else torch.float32),
            "parameters":n_params,"verified_tied_aliases":omitted_aliases,"inference_seconds":round(duration,3),"threads":a.threads,
            "hash_verify_seconds":round(verified-start,3),"load_seconds":round(ready-verified,3),"max_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),
            "positive_depth_fraction":float(np.mean(depth>0)),
            "image_only":True,"kernel_network_filter_checked":a.private}
    a.summary.write_text(json.dumps(info,indent=2)+"\n")
    print(json.dumps(info,indent=2))


if __name__ == "__main__":
    main()
