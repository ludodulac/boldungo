"""Generate SAM 2.1 masks CPU-only, with Linux seccomp denying networking.

Requires a locally installed official SAM 2 source tree + local weights.
No automatically downloaded files, no annotation used by the predictor.
"""
import argparse
import ctypes
import errno
import hashlib
import json
import resource
import socket
from pathlib import Path
from time import perf_counter


def deny_network():
    """Fail closed. Filter inherited by native code, children and future threads."""
    lib = ctypes.CDLL('libseccomp.so.2')
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_rule_add.restype = ctypes.c_int
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_load.restype = ctypes.c_int
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError('Cannot initialize Linux seccomp')
    try:
        # A fresh Python process has no preconnected network socket. Deny
        # creating sockets and their connection/output APIs even from C.
        for name in (b'socket', b'socketpair', b'connect', b'sendto', b'sendmsg',
                     b'sendmmsg', b'io_uring_setup'):
            nr = lib.seccomp_syscall_resolve_name(name)
            if nr < 0 or lib.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, nr, 0):
                raise RuntimeError(f'Cannot add network filter for {name}')
        if lib.seccomp_load(ctx):
            raise RuntimeError('Cannot load network filter')
    finally:
        lib.seccomp_release(ctx)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM):
            raise RuntimeError('The network guard unexpectedly allowed an IPv4 socket')
    except PermissionError as exc:
        if exc.errno != errno.EPERM:
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--weights', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--points', type=int, default=10)
    parser.add_argument('--threads', type=int, default=2)
    parser.add_argument('images', nargs='+', type=Path)
    a = parser.parse_args()
    deny_network()
    import numpy as np
    import torch
    from PIL import Image, ImageOps
    from sam2.build_sam import build_sam2
    from sam2.automatic_mask_generator import SAM2AutomaticMaskGenerator
    torch.set_num_threads(a.threads)
    torch.set_num_interop_threads(1)
    cfg = 'configs/sam2.1/sam2.1_hiera_t.yaml'
    start = perf_counter()
    model = build_sam2(cfg, str(a.weights), device='cpu', apply_postprocessing=False)
    init_s = round(perf_counter()-start, 3)
    model.requires_grad_(False)
    generator = SAM2AutomaticMaskGenerator(model, points_per_side=a.points, points_per_batch=10,
        pred_iou_thresh=.80, stability_score_thresh=.92, crop_n_layers=0)
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    rng = np.random.default_rng(35854)
    palette = rng.integers(43, 251, (400,3))
    with torch.inference_mode():
        for i, path in enumerate(a.images, 1):
            image = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
            image.thumbnail((720,720), Image.Resampling.LANCZOS)
            rgb = np.array(image)
            t = perf_counter()
            proposal = generator.generate(rgb)
            seconds = round(perf_counter()-t, 3)
            masks = sorted(proposal, key=lambda x: -int(x['area']))
            stack = np.stack([m['segmentation'] for m in masks]) if masks else np.zeros((0,*rgb.shape[:2]), dtype=bool)
            preview = rgb.copy().astype(np.float32)
            occupied = np.zeros(rgb.shape[:2], dtype=bool)
            for k, s in enumerate(stack[::-1]):
                touched = s & ~occupied
                preview[touched] = .52 * rgb[touched] + .48 * palette[k % len(palette)]
                occupied |= touched
            name = f'{i:02d}'
            Image.fromarray(preview.astype(np.uint8)).save(a.out/f'{name}-overlay.jpg', quality=89)
            image.save(a.out/f'{name}-input.jpg', quality=90)
            np.savez_compressed(a.out/f'{name}-masks.npz', masks=stack)
            row = {'id':name, 'count':len(masks), 'inference_s':seconds,
                   'size_wh':list(image.size),'coverage':round(float(occupied.mean()),4)}
            if masks:
                row['max_mask_fraction'] = round(float(stack[0].mean()),4)
            rows.append(row)
            print(json.dumps(row),flush=True)
    with a.weights.open('rb') as f:
        digest = hashlib.file_digest(f,'sha256').hexdigest()
    result = {'checkpoint_sha256':digest,'checkpoint_bytes':a.weights.stat().st_size,
              'torch':torch.__version__,'device':'cpu-fp32','threads':a.threads,
              'configuration':cfg,'init_s':init_s,'grid':a.points,
              'pred_iou_min':.80,'stability_min':.92,'encoder_size':1024,
              'process_peak_mib':round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1),
              'network':'seccomp; IPv4 socket errno EPERM verified before reading images', 'views':rows}
    (a.out/'result.json').write_text(json.dumps(result, indent=2)+'\n')

if __name__ == '__main__':
    main()
