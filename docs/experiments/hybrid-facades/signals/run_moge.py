"""Generate private camera-local evidence from a local MoGe-2 checkpoint."""
from pathlib import Path
import argparse, sys, json, hashlib, resource
from time import perf_counter

def run(a):
    sys.path.insert(0,str(a.guard))
    from sam_local import deny_network
    deny_network()
    from other_moge import read, save_view, calibrated_errors
    import cv2, torch
    import numpy as np
    from moge.model.v2 import MoGeModel
    torch.set_num_threads(2); torch.set_num_interop_threads(1); cv2.setNumThreads(2)
    a.out.mkdir(exist_ok=True,parents=True)
    t0=perf_counter(); model=MoGeModel.from_pretrained(a.weights).eval().requires_grad_(False)
    summary=dict(model='Ruicheng/moge-2-vits-normal',load_seconds=round(perf_counter()-t0,2),
                 network='seccomp EPERM verified',device='cpu-fp32', views={})
    with a.weights.open('rb') as f: summary['weights_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    outputs=[]
    with torch.inference_mode():
        for entry in a.images:
            name,p=entry.split('=',1); p=Path(p)
            im,old=read(p)
            arr=torch.from_numpy(im[...,::-1].copy()).permute(2,0,1)/255.
            t0=perf_counter(); output=model.infer(arr,num_tokens=800,use_fp16=False)
            seconds=round(perf_counter()-t0,2)
            row={k:v.cpu().numpy() for k,v in output.items()}
            np.savez_compressed(a.out/f'{name}-moge.npz', **row)
            row.update(im=im,old=old,name=p.name);outputs.append(row)
            save_view(row,a.out,name)
            ok=np.isfinite(row['depth'])&(row['depth']>0)
            s=dict(seconds=seconds,shape_hw=list(ok.shape),finite_positive_fraction=float(ok.mean()))
            summary['views'][name]=s
            print(name,s,flush=True)
    if a.truth is not None:
        summary['calibrated_public_transfer']=[calibrated_errors(outputs[0],x,a.truth) for x in outputs[1:]]
    summary['peak_mib']=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)
    (a.out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weights',type=Path,required=True)
    p.add_argument('--guard',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--truth',type=Path)
    p.add_argument('images',nargs='+')
    run(p.parse_args())
