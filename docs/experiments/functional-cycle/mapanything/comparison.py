"""Private/local-only visual review of image-only depth and RGB correspondences."""
import argparse
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFont
from audit_vggt_cpu import mutual_sift,pixel_batch,sift_features,rebase_features


def panel(images, output, arrays):
    render=[]
    arrays=np.load(arrays)
    pix,bounds=pixel_batch(images,756)
    feats=rebase_features(sift_features(pix,bounds),bounds,arrays["masks"])
    pair=mutual_sift(feats[0][1],feats[1][1])
    ij=np.array(pair)[:,:2].astype(int).T
    xy=[f[0][idx] for f,idx in zip(feats,ij)]
    _,ref=cv.findFundamentalMat(*xy,cv.USAC_MAGSAC,2.5,.999,10000)
    if ref is None:
        raise ValueError("insufficient visual references")
    keep=ref.ravel().astype(bool)
    a,b=[f[keep] for f in xy]
    depth,k,rt=[arrays[v] for v in ("depth","k","rt")]
    samples=np.rint(a).astype(int)
    z=depth[0,samples[:,1],samples[:,0]]
    rays=np.linalg.solve(k[0],np.c_[a,np.ones(len(a))].T)*z[None,:]
    world=rt[0,:,:3].T@(rays-rt[0,:,3:4])
    t=k[1]@(rt[1,:,:3]@world+rt[1,:,3:4])
    q=t[:2].T/t[2,:,None]
    rgba=[]
    for i,(p,(l,t,r,bottom)) in enumerate(zip(images,arrays["masks"])):
        raw=ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        raw=raw.resize((r-l,bottom-t),Image.Resampling.LANCZOS)
        slim=depth[i,t:bottom,l:r]
        lo,hi=np.percentile(depth[i][np.isfinite(depth[i])& (depth[i]>0)],[5,95])
        pseudo=cv.applyColorMap(np.uint8(np.clip((slim-lo)/(hi-lo),0,1)*255),cv.COLORMAP_TURBO)[...,::-1]
        show=raw.copy()
        if i==1:
            d=ImageDraw.Draw(show)
            for original,pred in zip(b[::max(1,len(a)//90)],q[::max(1,len(a)//90)]):
                ox,oy=original-[l,t]; px,py=pred-[l,t]
                d.line((ox,oy,px,py),fill="#ff6648",width=1)
                d.ellipse((ox-1,oy-1,ox+1,oy+1),fill="#69e37c")
        rgba.append((show,Image.fromarray(pseudo)))
    w=max(r[0].width for r in rgba)
    h=max(r[0].height for r in rgba)
    mix=Image.new("RGB",(4*w+5*16,h+106),"#101f32")
    d=ImageDraw.Draw(mix)
    d.text((16,12),"MapAnything Apache · Profondeur relative et contrôles RGB",font=ImageFont.truetype("DejaVuSans-Bold.ttf",20),fill="#ffffff")
    labels=("Vue A","Profondeur A","Vue B + repères (vert)","Profondeur B")
    for idx,im in enumerate(i for row in rgba for i in row):
        x=16+(w+16)*idx
        d.text((x,47),labels[idx],font=ImageFont.truetype("DejaVuSans.ttf",16),fill="#ccddeb")
        mix.paste(im,(x,73))
    d.text((16,h+83),"Rouge : erreur de reprojection ; couleurs de profondeur normalisées indépendamment par vue.",font=ImageFont.truetype("DejaVuSans.ttf",14),fill="#ccddeb")
    mix.save(output,quality=91)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arrays",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("images",nargs=2)
    a=p.parse_args()
    panel(a.images,a.output,a.arrays)
