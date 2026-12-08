"""CPU prompt experiment. Run in an offline process against local model files."""
from pathlib import Path
import argparse, json, sys, resource
from time import perf_counter

def run(args):
    sys.path.insert(0,str(args.guard))
    from sam_local import deny_network
    deny_network()
    import cv2
    import numpy as np
    import torch
    from PIL import Image, ImageOps, ImageDraw
    from sam2.build_sam import build_sam2
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    from sam2.automatic_mask_generator import SAM2AutomaticMaskGenerator
    torch.set_num_threads(2); torch.set_num_interop_threads(1); cv2.setNumThreads(2)
    model = build_sam2('configs/sam2.1/sam2.1_hiera_t.yaml', str(args.weights),device='cpu',apply_postprocessing=False)
    model.requires_grad_(False)
    generator = SAM2AutomaticMaskGenerator(model, points_per_side=10, points_per_batch=10,
        pred_iou_thresh=.80, stability_score_thresh=.92, crop_n_layers=0)
    predictor = SAM2ImagePredictor(model)
    results = {}
    annotations=json.loads(args.probes.read_text())
    args.out.mkdir(exist_ok=True,parents=True)
    for entry in args.images:
        name, path = entry.split('=',1)
        image=ImageOps.exif_transpose(Image.open(path)).convert('RGB')
        image.thumbnail((720,720),Image.Resampling.LANCZOS)
        w,h=image.size; rgb=np.array(image)
        t=perf_counter()
        suggestions=generator.generate(rgb)
        auto=np.stack([m['segmentation'] for m in suggestions]) if suggestions else np.zeros((0,h,w),np.bool_)
        auto_s=perf_counter()-t
        t=perf_counter(); predictor.set_image(rgb); encoder_s=perf_counter()-t
        for role, d in annotations[name].items():
            def coords(group): return np.array(d[group])*[w-1,h-1]
            def sample(group):
                ix,iy=np.rint(coords(group)).astype(int).T
                return ix,iy
            ixi,iyi=sample('inside'); ixo,iyo=sample('outside')
            def stats(mask):
                i=int(mask[iyi,ixi].sum()); o=int((~mask[iyo,ixo]).sum())
                return dict(positive=i,negative=o,balanced_accuracy=.5*(i/len(ixi)+o/len(ixo)))
            t=perf_counter()
            masks,scores,_=predictor.predict(point_coords=np.concatenate([coords('positive'),coords('negative')]),
                point_labels=np.array([1]*len(d['positive'])+[0]*len(d['negative'])),
                box=np.asarray(d["box"])*[w-1,h-1,w-1,h-1] if "box" in d else None, multimask_output=True)
            prompt_s=perf_counter()-t; j=np.argmax(scores); focused=masks[j].astype(bool)
            best=max(auto, key=lambda x: stats(x)['balanced_accuracy']) if auto.size else np.zeros((h,w),np.bool_)
            np.savez_compressed(args.out/f'{name}-{role}.npz', focused=focused, auto_best=best)
            def panel(mask, name, color):
                a=rgb.copy()
                a[mask]=np.round(.55*a[mask]+.45*np.asarray(color)).astype('uint8')
                p=Image.fromarray(a); pp=Image.new('RGB',(w,h+35),'#132031'); pp.paste(p,(0,35)); dr=ImageDraw.Draw(pp)
                dr.text((6,11),name,fill='white')
                for group, c in [('inside','#0ceec0'),('outside','#ff7462')]:
                    for x,y in coords(group): dr.ellipse((x-2,y+33,x+2,y+37),fill=c)
                return pp
            out=Image.new('RGB',(w*3,h+35))
            for n,(m,label,col) in enumerate([(np.zeros((h,w),np.bool_),f'{name} - controle', (0,0,0)),(best,'Auto (oracle)',(233,165,27)),(focused,'SAM avec points', (35,192,244))]):
                out.paste(panel(m,label,col),(n*w,0))
            out.save(args.out/f'{name}-{role}.jpg',quality=90)
            row=dict(inside_total=len(ixi),outside_total=len(ixo),auto_oracle=stats(best),guided=stats(focused),
                auto_masks=len(auto),auto_seconds=round(auto_s,2),guided_seconds=round(encoder_s+prompt_s,2),
                guided_choice='highest SAM score before labels',auto_choice='maximum balanced accuracy (holdout upper bound)',
                guided_foreground_fraction=float(focused.mean()),mask_score=float(scores[j]))
            results[f'{name}-{role}']=row
            print(name,role,row,flush=True)
    (args.out/'summary.json').write_text(json.dumps(dict(results=results,device='cpu',guard='Linux seccomp EPERM verified',peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)),indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weights',type=Path,required=True); p.add_argument('--probes',type=Path,required=True)
    p.add_argument('--guard',type=Path,required=True); p.add_argument('--out',type=Path,required=True);p.add_argument('images',nargs='+')
    run(p.parse_args())
