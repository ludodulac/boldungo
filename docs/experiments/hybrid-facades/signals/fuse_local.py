"""Generate local plane/shape candidates in camera coordinates, never a global registration."""
import argparse, json
from pathlib import Path
import cv2 as cv
import numpy as np
from brickhouse.vision.depth_plane_bridge import fit_region


def plane_intersections(uv_normal, k, anchor, normal):
    """Lift normalized vertices onto a fitted plane. Abstain on back-facing rays."""
    rays=np.c_[uv_normal,np.ones(len(uv_normal))] @ np.linalg.inv(k).T
    denom=rays@normal
    if np.any(np.abs(denom)<.03):
        return None
    scale=(anchor@normal)/denom
    if np.any(scale<=0):
        return None
    return (rays*scale[:,None]).tolist()


def candidate(d, mask, boundary):
    h,w=d['depth'].shape
    k=d['intrinsics']
    k_pixels=np.diag([w,h,1])@k
    k_pixels[:2,2]-=.5  # center of pixel (0,0) at (0.5/w, 0.5/h)
    result=fit_region(d['depth'],k_pixels,np.eye(3,4),mask,relative_tolerance=.012)
    result.pop('holdout_points',None)
    if not result.get('normal'): return result
    anchor,normal=np.array(result['anchor']),np.array(result['normal'])
    normal_image=d['normal'][mask & np.isfinite(d['depth'])]
    lengths=np.linalg.norm(normal_image,axis=1)
    align=np.abs(normal_image[lengths>1.e-6]@normal/lengths[lengths>1.e-6])
    if len(align):
        result['median_angle_to_moge_normal_head_deg']=float(np.degrees(np.median(np.arccos(np.clip(align,0,1)))))
    if boundary is not None:
        poly=plane_intersections(np.array(boundary),k,anchor,normal)
        if poly:
            result['camera_frame_outline']=poly
            p=np.array(poly)
            if len(p)==4:
                sides=np.linalg.norm(p-np.roll(p,1,axis=0),axis=1)
                result['outline_mean_horizontal_over_vertical']=float((sides[1]+sides[3])/(sides[0]+sides[2]))
    else:
        outlines,_=cv.findContours(mask.astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        if outlines:
            c=max(outlines,key=cv.contourArea)
            c=cv.approxPolyDP(c,.019*cv.arcLength(c,True),True).reshape(-1,2)
            result['camera_frame_outline']=plane_intersections((c+.5)/[w,h],k,anchor,normal)
    result['independent_sensor']=False
    return result


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--regions',type=Path,required=True)
    a.add_argument('--depth-dir',type=Path,required=True)
    a.add_argument('--mask-dir',type=Path,required=True)
    a.add_argument('--out',type=Path,required=True)
    args=a.parse_args();rows={}
    cv.setNumThreads(2)
    for view,regions in json.loads(args.regions.read_text()).items():
        with np.load(args.depth_dir/f'{view}-moge.npz') as data:
            d={key:data[key] for key in ('depth','intrinsics','normal','mask')}
        h,w=d['depth'].shape
        for r in regions:
            name=r['id']; key=f'{view}-{name}'
            if r.get('sam'):
                path=args.mask_dir/f'{view}-{r.get("sam_source",name)}.npz'
                if not path.exists(): continue
                with np.load(path) as a:
                    masks={name:cv.resize(a[name].astype('uint8'),(w,h),interpolation=cv.INTER_NEAREST).astype(bool) for name in ('focused','auto_best')}
                if r.get('clip_polygon'):
                    clip=np.zeros((h,w),np.uint8)
                    cv.fillPoly(clip,[np.rint(np.array(r['clip_polygon'])*[w-1,h-1]).astype('int32')],1)
                    masks={name:mask & clip.astype(bool) for name,mask in masks.items()}
                rows[key]={name:candidate(d,mask,r.get('boundary')) for name,mask in masks.items()}
            else:
                mask=np.zeros((h,w),np.uint8)
                cv.fillPoly(mask,[np.rint(np.array(r['polygon'])*[w-1,h-1]).astype('int32')],1)
                for x0,y0,x1,y1 in r.get('holes',[]):
                    mask[round(y0*h):round(y1*h),round(x0*w):round(x1*w)]=0
                rows[key]={'photo_guided_polygon':candidate(d,mask.astype(bool),r.get('boundary'))}
    args.out.write_text(json.dumps(rows,allow_nan=False,indent=2)+'\n')

if __name__=='__main__': main()
