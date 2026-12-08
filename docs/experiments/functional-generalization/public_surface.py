"""Conservative visible shell from a detector rectangle, RGB and resolved depth.

The shell contains visible triangles only. No rear face, interior volume, or
unobserved fill is generated. Masking is experimental: an overlapping neighbor
can remain a false positive, so geometry is never assigned structural roles.
"""
from collections import defaultdict

import cv2 as cv
import numpy as np


def visible_shell(image, normalized_box, margin, depth, k, rt, unproject):
    H,W=depth.shape
    x,y,a,b=map(int,margin)
    rgb=np.full((H,W,3),127,np.uint8)
    rgb[y:b,x:a]=cv.resize(image,(a-x,b-y),interpolation=cv.INTER_AREA)
    u,v,s,t=(np.asarray(normalized_box)*[a-x,b-y,a-x,b-y]+[x,y,x,y]).round().astype(int)
    # Minimum padding for GrabCut's background state, even in a tight photo.
    u,v=max(1,u),max(1,v); s,t=min(W-2,s),min(H-2,t)
    if s-u<14 or t-v<14:
        return None
    mask=np.zeros((H,W),np.uint8)
    try:
        cv.grabCut(rgb,mask,(u,v,s-u,t-v),np.zeros((1,65)),np.zeros((1,65)),3,cv.GC_INIT_WITH_RECT)
    except cv.error:
        return None
    visible=((mask&1)>0).astype(np.uint8)
    n,labels,stat,_=cv.connectedComponentsWithStats(visible,8)
    if n<=1:
        return None
    label=1+int(np.argmax(stat[1:,cv.CC_STAT_AREA]))
    visible=cv.erode((labels==label).astype(np.uint8),np.ones((3,3),np.uint8))
    # Neither an empty detector box nor the full photograph counts as a shell.
    frac=float(np.sum(visible)/((s-u)*(t-v)))
    if not .10<=frac<=.96:
        return None
    verts,faces,colors=[],[],[]
    index={}
    def point(q):
        if q not in index:
            index[q]=len(verts)
            verts.append(q)
        return index[q]
    step=max(2,round(max(H,W)/115))
    a_mean=np.median(depth[visible>0])
    if not np.isfinite(a_mean) or a_mean<=0:
        return None
    for row in range(v,t-step,step):
        for col in range(u,s-step,step):
            cell=np.s_[row:row+step+1,col:col+step+1]
            z=depth[cell]
            # Do not bridge silhouette edges or obvious depth jumps.
            if (not np.all(visible[cell]) or not np.isfinite(z).all() or np.min(z)<=0
                    or np.ptp(z)>.035*a_mean):
                continue
            q=((col,row),(col+step,row),(col+step,row+step),(col,row+step))
            A,B,C,D=map(point,q)
            faces.extend(((A,B,C),(A,C,D)))
            color=np.median(rgb[cell].reshape(-1,3),axis=0)
            colors.extend((color,color))
    if len(faces)<30:
        return None
    points=np.asarray(verts,int); X,Y=points.T
    xyz=unproject(points,depth[Y,X],k,rt)
    return dict(vertices=xyz,faces=np.asarray(faces,int),colors=np.asarray(colors,np.uint8),
                mask_fraction_of_detector_box=round(frac,4),scope="localized visible surface; unverified instance")


def shell_obj(folder, shells, groups):
    for group in groups:
        stem="shell-"+"-".join(map(str,group))
        obj=folder/(stem+".obj")
        mtl=folder/(stem+".mtl")
        colors=set()
        with obj.open("w") as f:
            f.write("# Visible geometry only. Do not treat unseen regions as walls.\n")
            f.write(f"mtllib {mtl.name}\n")
            offset=1
            for i,shell in shells:
                if i not in group:
                    continue
                f.write(f"o visible_surface_P{i}\n")
                for pt in shell["vertices"]:
                    f.write("v "+" ".join(f"{z:.7g}" for z in pt)+"\n")
                bins=defaultdict(list)
                for face,rgb in zip(shell["faces"],shell["colors"],strict=True):
                    bins[tuple(int(v)//16 for v in rgb)].append(face)
                for rgb,faces in bins.items():
                    colors.add(rgb)
                    f.write("usemtl "+"c_%d_%d_%d"%rgb+"\n")
                    for face in faces:
                        f.write("f "+" ".join(str(int(v)+offset) for v in face)+"\n")
                offset+=len(shell["vertices"])
        with mtl.open("w") as f:
            for rgb in sorted(colors):
                f.write("newmtl "+"c_%d_%d_%d"%rgb+"\n")
                f.write("Kd "+" ".join(f"{((z*16+8)/255):.5f}" for z in rgb)+"\n")


def shell_render(canvas, shells, group, shape, margin, k, rt, project):
    x,y,a,b=margin
    draw=[]
    for i,sh in shells:
        if i not in group:
            continue
        uv,z=project(sh["vertices"],k,rt)
        uv=(uv-[[x,y]])/[[a-x,b-y]]*[[shape[1],shape[0]]]
        faces=sh["faces"]
        ok=np.all(np.isfinite(uv[faces])&(np.abs(uv[faces])<1e5),axis=(1,2))
        xy=uv[faces[ok]].round().astype(np.int32)
        d=z[faces[ok]].mean(axis=1)
        draw.extend(zip(d,xy,sh["colors"][ok],strict=True))
    for _,q,rgb in sorted(draw,key=lambda x:-x[0]):
        cv.fillConvexPoly(canvas,q,tuple(map(int,rgb)),lineType=cv.LINE_AA)
