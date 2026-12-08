"""Public five-view experiment: lift semantic detections into editable local 3-D.

Calibration/labels are produced offline. Cross-view agreement is checked using
independent SIFT tracks. Unlinked groups are separate files, never implicitly
registered. No target house, region, or operation is hardcoded.
"""
from __future__ import annotations

import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

PALETTE = {
    "roof": (129, 109, 94), "wall": (227, 215, 187), "window": (85, 145, 177),
    "door": (48, 113, 134), "steps": (203, 162, 89), "landing": (194, 161, 98),
    "guardrail": (62, 114, 94), "deck": (151, 110, 75), "post": (125, 88, 59),
    "parapet": (190, 160, 115), "eave": (156, 129, 94), "brace": (146, 98, 56),
    "french_door": (66, 162, 156), "pedestrian_door": (48, 113, 134),
}


def image_array(f):
    return np.asarray(ImageOps.exif_transpose(Image.open(f)).convert("RGB"))


def fit_raster(rgb, rectangle, shape):
    x, y, a, b = map(int, rectangle)
    img = np.full((*shape, 3), 127, np.uint8)
    img[y:b,x:a] = cv.resize(rgb, (a-x,b-y), interpolation=cv.INTER_AREA)
    return img


def unproject(pixels, z, k, rt):
    """Camera Z depth to 3-D, in the estimated shared frame."""
    xyz = (np.c_[pixels, np.ones(len(pixels))] @ np.linalg.inv(k).T) * z[:,None]
    return (xyz-rt[:,3]) @ rt[:,:3]


def project(points, k, rt):
    camera = points @ rt[:,:3].T + rt[:,3]
    px = camera @ k.T
    valid = camera[:,2] > 1e-8
    return px[:,:2] / np.where(valid, px[:,2], np.nan)[:,None], camera[:,2]


def tracks(images, rectangles, depth, k, rt, max_error):
    """All ten pairwise RGB checks; pose/structure were not fitted to these tracks."""
    detector = cv.SIFT_create(nfeatures=2200)
    matcher = cv.BFMatcher()
    features = []
    for image in images:
        h,w = image.shape[:2]
        s = 1000 / max(h,w)
        gray = cv.cvtColor(cv.resize(image,(round(w*s),round(h*s))),cv.COLOR_RGB2GRAY)
        p,d = detector.detectAndCompute(gray,None)
        xy = np.array([a.pt for a in p],dtype=float).reshape(-1,2) / [gray.shape[1],gray.shape[0]]
        features.append((xy,d))
    def ratio(a,b):
        if a is None or b is None or len(b)<2:
            return {}
        return {p.queryIdx:p.trainIdx for pair in matcher.knnMatch(a,b,k=2) if len(pair)==2
                for p,q in [pair] if p.distance < .75*q.distance}
    output=[]
    h,w=depth.shape[1:]
    for i,j in combinations(range(len(images)),2):
        a,b=features[i]; c,d=features[j]
        ab,ba=ratio(b,d),ratio(d,b)
        pairs=np.array([(u,v) for u,v in ab.items() if ba.get(v)==u],int).reshape(-1,2)
        row=dict(a=i+1,b=j+1,mutual=int(len(pairs)),inliers=0,usable_depth=0,median_diag=None,
                 fraction_within_limit=None,passes=False)
        if len(pairs)>=12:
            p,q=a[pairs[:,0]],c[pairs[:,1]]
            _, inlier=cv.findFundamentalMat(p*1000,q*1000,cv.FM_RANSAC,1.8,.99,3000)
            if inlier is not None:
                p,q=p[inlier[:,0]>0],q[inlier[:,0]>0]
                row["inliers"]=len(p)
                xy=lambda xs,m: m[:2]+xs*(m[2:]-m[:2])
                p,q=xy(p,rectangles[i]),xy(q,rectangles[j])
                px=lambda xy: np.clip(np.round(xy).astype(int),[0,0],[w-1,h-1])
                pi,qi=px(p),px(q)
                zp,zq=depth[i,pi[:,1],pi[:,0]],depth[j,qi[:,1],qi[:,0]]
                u,v=unproject(p,zp,k[i],rt[i]),unproject(q,zq,k[j],rt[j])
                u,_=project(u,k[j],rt[j]);v,_=project(v,k[i],rt[i])
                error=np.maximum(np.linalg.norm(u-q,axis=1),np.linalg.norm(v-p,axis=1))/np.hypot(w,h)
                finite=np.isfinite(error)&(zp>0)&(zq>0)
                error=error[finite]
                row["usable_depth"]=len(error)
                if len(error):
                    row["median_diag"]=round(float(np.median(error)),5)
                    row["fraction_within_limit"]=round(float(np.mean(error<=max_error)),5)
                    row["passes"]=bool(len(error)>=12 and np.mean(error<=max_error)>=.6)
        output.append(row)
    return output


def components(n, edges):
    """Complete-link sets: a single connected bridge never validates all views."""
    groups=[]
    for i in range(1,n+1):
        for g in groups:
            if all(tuple(sorted((i,j))) in edges for j in g):
                g.append(i)
                break
        else:
            groups.append([i])
    return groups


def ground_plane(xyz):
    c = np.median(xyz,axis=0)
    _, s, axes = np.linalg.svd(xyz-c,full_matrices=False)
    if s[1] < 1e-7:
        return None
    return c,axes


def patch(xyxy, depth, k, rt, shape):
    """Robust planar patch through box centre. Omit unsupported/nonplanar fits."""
    h,w=shape
    a,b,c,d=xyxy
    if not (c-a>=4 and d-b>=4):
        return None
    xx,yy=np.meshgrid(np.linspace(a+.12*(c-a),c-.12*(c-a),11),
                      np.linspace(b+.12*(d-b),d-.12*(d-b),11))
    pixels=np.c_[xx.ravel(), yy.ravel()]
    j,i=np.clip(np.round(pixels).astype(int),[0,0],[w-1,h-1]).T
    z=depth[i,j]
    good=np.isfinite(z)&(z>0)
    if np.sum(good)<36:
        return None
    pixels,z=pixels[good],z[good]
    pts=unproject(pixels,z,k,rt)
    fit=ground_plane(pts)
    if fit is None:
        return None
    center,axes=fit
    scale=np.linalg.norm(np.percentile(pts,90,axis=0)-np.percentile(pts,10,axis=0))
    if scale<1e-5:
        return None
    residual=np.abs((pts-center)@axes[2])/scale
    keep=residual<=.10
    if np.mean(keep)<.70:
        return None
    fit=ground_plane(pts[keep])
    if fit is None:
        return None
    center,axes=fit
    roi=np.array([[a,b],[c,b],[c,d],[a,d]])
    c0=unproject(np.array([[0,0.]]),np.zeros(1),k,rt)[0]
    rays=unproject(roi,np.ones(4),k,rt)-c0
    denom=rays@axes[2]
    if np.any(np.abs(denom)<.035):
        return None
    alpha=((center-c0)@axes[2])/denom
    if np.any((alpha<=0)|(alpha>np.median(z)*2.)):
        return None
    world=c0+alpha[:,None]*rays
    return world,round(float(np.mean(keep)),3),round(float(np.median(residual)),4)


def lifted_patches(frames, masks, depth, k, rt, opening_ids):
    result=[]
    index=1
    for v,row in enumerate(frames):
        view="P"+str(v+1)
        w,h=row["width"],row["height"]
        def opening_id(b):
            options=[]
            for tag,rec in opening_ids.items():
                target=rec.get("photo_region",{})
                if target.get("view")!=view:
                    continue
                q=target["bbox"]
                a=np.maximum(b[:2],q[:2]); z=np.minimum(b[2:],q[2:])
                overlap=np.prod(np.maximum(0,z-a)); union=(b[2]-b[0])*(b[3]-b[1])+(q[2]-q[0])*(q[3]-q[1])-overlap
                if union>0 and overlap/union>=.55:
                    options.append((overlap/union,tag))
            return max(options,default=(0.,None))[1]
        m=masks[v]
        emitted=set()
        for det in sorted(row["candidates"],key=lambda d:-d["score"]):
            role=det["role"]
            if role not in PALETTE or det["score"]<.29:
                continue
            b=np.clip(np.asarray(det["box_xyxy"])/[w,h,w,h],0,1)
            key=opening_id(b) if role in {"window","door"} else None
            if key and key in emitted:
                continue
            uv=b*np.tile(m[2:]-m[:2],2)+np.tile(m[:2],2)
            result_3d=patch(uv,depth[v],k[v],rt[v],depth[v].shape)
            if result_3d is None:
                continue
            xyz,inliers,error=result_3d
            if key:
                emitted.add(key)
            result.append(dict(id=key or f"{view}.{role}{index}",view=v+1,role=role,
                              box=b.tolist(),planarity=inliers,plane_relative_error=error,
                              vertices=xyz.round(8).tolist(),score=det["score"]))
            index+=1
    return result


def xy_iou(a,b):
    a0,b0=np.maximum(a[:2],b[:2]),np.minimum(a[2:],b[2:])
    common=np.prod(np.maximum(0,b0-a0))
    total=np.prod(a[2:]-a[:2])+np.prod(b[2:]-b[:2])-common
    return float(common/total) if total>0 else 0.


def conflicting_openings(patches,groups,masks,k,rt):
    """Match mutually projected, nearby candidates before comparing role labels."""
    result=[]
    def reproj(i,j):
        v=j["view"]-1
        pixels,_=project(np.asarray(i["vertices"]),k[v],rt[v])
        if not np.isfinite(pixels).all():
            return 0.
        m=masks[v]
        uv=(pixels-m[:2])/(m[2:]-m[:2])
        return xy_iou(np.r_[uv.min(axis=0),uv.max(axis=0)],np.asarray(j["box"]))
    candidates=[p for p in patches if "opening" in p["id"]]
    for a,b in combinations(candidates,2):
        if a["view"]==b["view"] or a["role"]==b["role"]:
            continue
        if not any(a["view"] in g and b["view"] in g for g in groups):
            continue
        ab,ba=reproj(a,b),reproj(b,a)
        if min(ab,ba)<.55:
            continue
        pa,pb=np.asarray(a["vertices"]),np.asarray(b["vertices"])
        separation=float(np.linalg.norm(pa.mean(axis=0)-pb.mean(axis=0)))
        norm=float(min(np.linalg.norm(pa[2]-pa[0]),np.linalg.norm(pb[2]-pb[0])))
        if separation>norm*.25 or norm<1e-8:
            continue
        first,other=sorted((a,b),key=lambda p:(-p["score"],p["id"]))
        result.append(dict(object_id=first["id"],code="opening_role_mismatch",verdict="unresolved",
                           view=f"P{first['view']}",bbox=first["box"],
                           measure=dict(other_object_id=other["id"],roles=[first["role"],other["role"]],
                               min_mutual_bbox_iou=round(min(ab,ba),4),center_error_in_diagonals=round(separation/norm,4))))
    return result


def meshes(output, patches, groups):
    for group in groups:
        stem="views-"+"-".join(map(str,group))
        obj=output/(stem+".obj")
        mtl=output/(stem+".mtl")
        with mtl.open("w") as f:
            for role,col in PALETTE.items():
                f.write(f"newmtl {role}\nKd "+" ".join(f"{z/255.:.4f}" for z in col)+"\n")
        with obj.open("w") as f:
            f.write("# Editable local visual patches; not a closed house or a surveyed plan.\n")
            f.write(f"mtllib {mtl.name}\n")
            n=1
            for p in (p for p in patches if p["view"] in group):
                f.write(f"o {p['id']}\nusemtl {p['role']}\n")
                for pt in p["vertices"]:
                    f.write("v "+" ".join(f"{x:.8g}" for x in pt)+"\n")
                f.write(f"f {n} {n+1} {n+2}\nf {n} {n+2} {n+3}\n")
                n+=4


def render_from_view(canvas, patches, index, shape, masks, k, rt, group, full_fit=False):
    a,b,c,d=masks[index]
    coordinates=[]
    for p in patches:
        if p["view"] not in group:
            continue
        uv,z=project(np.array(p["vertices"]),k[index],rt[index])
        if not np.all(np.isfinite(uv)):
            continue
        xy=(uv-[[a,b]])/[[c-a,d-b]]*[[shape[1],shape[0]]]
        if np.max(np.abs(xy))>1e5:
            continue
        coordinates.append((float(np.mean(z)),p,xy.round().astype(np.int32)))
    # Draw surfaces first and labels after, rather than hiding coplanar semantic patches.
    for z,p,xy in sorted(coordinates,key=lambda t:(t[1]["role"] not in {"wall","roof"},-t[0])):
        rgb=PALETTE[p["role"]]
        cv.fillConvexPoly(canvas,xy,rgb,lineType=cv.LINE_AA)
        cv.polylines(canvas,[xy],True,(43,50,59),1,cv.LINE_AA)
    return canvas


def load_module_activity(detections, patches, groups, masks, k, rt, originals):
    """Apply the shared functional engine, if installed; never create case questions manually."""
    from brickhouse.vision.detected_openings import opening_observations
    from brickhouse.vision.evidence_questions import infer_architecture
    state, obs = opening_observations(detections)
    from public_works import architectural_works
    structures,structural_obs,structural_debug=architectural_works(detections,originals)
    state["objects"].update(structures)
    obs.extend(structural_obs)
    current={x["id"]:x for x in patches}
    conflicts=conflicting_openings(patches,groups,masks,k,rt)
    issues=[]
    for id_,rec in state["objects"].items():
        if rec["family"]!="opening":
            continue
        g=current.get(id_)
        if g is None or g["plane_relative_error"]>.06:
            # Measured mismatch between an image proposal and the generated model.
            # Failure to lift the box is not evidence that the object itself is opaque.
            issues.append({"object_id":id_, "code":"opening_role_unresolved",
                              "verdict":"unresolved",
                              "view":rec["photo_region"]["view"],"bbox":rec["photo_region"]["bbox"],
                              "measure":{"geometry_patch_built":g is not None,
                                         "plane_relative_error":g["plane_relative_error"] if g else None,
                                         "initial_detector_role":rec["detector_role"]}})
    exploratory=infer_architecture(state,obs,[*conflicts,*issues])
    report=infer_architecture(state,obs,conflicts)
    report["input_state"]=state
    report["structural_diagnostics"]=structural_debug
    report["geometry_issues"]=issues
    report["exploratory_ranking"]=exploratory["questions"]
    report["exploratory_ambiguities"]=exploratory["ambiguities"]
    # A missing plane motivates collecting a better view, not necessarily
    # asking the owner to relabel an already correctly proposed window.
    return report


def compare(output, originals, patches, groups, masks, k, rt, shells=()):
    w=475
    h=355
    rows=(len(originals)+1)//2
    panel=np.full((rows*(h+42),4*w,3),236,np.uint8)
    for i,rgb in enumerate(originals):
        v=i+1
        g=next(g for g in groups if v in g)
        scale=min(w/rgb.shape[1],h/rgb.shape[0])
        ww,hh=round(rgb.shape[1]*scale),round(rgb.shape[0]*scale)
        source=cv.resize(rgb,(ww,hh),interpolation=cv.INTER_AREA)
        rendered=np.full_like(source,248)
        # Match the crop in the original, using only inferred cameras.
        from public_surface import shell_render
        shell_render(rendered,shells,g,source.shape,masks[i],k[i],rt[i],project)
        render_from_view(rendered,patches,i,source.shape,masks,k,rt,g)
        a,b=i//2*(h+42),i%2*2*w
        x,y=(w-ww)//2,(h-hh)//2
        panel[a+y:a+y+hh,b+x:b+x+ww]=source
        panel[a+y:a+y+hh,b+w+x:b+w+x+ww]=rendered
        cv.putText(panel,f"P{v} - photo", (b+10,a+h+24),cv.FONT_HERSHEY_SIMPLEX,.65,(30,35,46),1,cv.LINE_AA)
        cv.putText(panel,f"3D editable - groupe {','.join(map(str,g))}",(b+w+10,a+h+24),cv.FONT_HERSHEY_SIMPLEX,.62,(30,35,46),1,cv.LINE_AA)
    Image.fromarray(panel).save(output/"comparisons.jpg",quality=89)


def register_holdout(images, novel, depth, k, rt, margins, groups):
    """Fit only a novel camera; freeze patch geometry and validate on reserved RGB matches."""
    detector=cv.SIFT_create(nfeatures=3200)
    matcher=cv.BFMatcher()
    def features(image):
        h,w=image.shape[:2]; ratio=1000/max(h,w)
        g=cv.cvtColor(cv.resize(image,(round(w*ratio),round(h*ratio))),cv.COLOR_RGB2GRAY)
        p,d=detector.detectAndCompute(g,None)
        xy=np.array([a.pt for a in p],dtype=np.float64).reshape(-1,2)
        return xy,d,g.shape
    xyh,desh,shape=features(novel)
    W,H=shape[1],shape[0]
    def mutual(a,b):
        if a is None or b is None or len(a)<2 or len(b)<2:
            return []
        def winners(found):
            return {p.queryIdx:p.trainIdx for ps in found if len(ps)==2 for p,q in [ps]
                    if p.distance<.72*q.distance}
        f=winners(matcher.knnMatch(a,b,k=2));r=winners(matcher.knnMatch(b,a,k=2))
        return sorted((u,v) for u,v in f.items() if r.get(v)==u)
    candidates=[]
    for i, original in enumerate(images):
        xyd,des,src_shape=features(original)
        pairs=np.asarray(mutual(des,desh),int)
        if len(pairs)<20:
            continue
        p,q=xyd[pairs[:,0]],xyh[pairs[:,1]]
        counts=np.arange(len(p))
        # Reserve these hypotheses before computing geometry or choosing pose/focal length.
        validation=np.isin(counts%5,[0,3])
        _, inliers=cv.findFundamentalMat(p[~validation],q[~validation],cv.FM_RANSAC,1.8,.99,3000)
        if inliers is None or np.sum(inliers)<12 or np.sum(validation)<8:
            continue
        train=counts[~validation][inliers[:,0]>0]
        m=margins[i]
        p=p/np.array(src_shape[::-1])*(m[2:]-m[:2])+m[:2]
        ph,pw=depth.shape[1:]
        u,v=np.clip(np.round(p).astype(int),[0,0],[pw-1,ph-1]).T
        z=depth[i,v,u]
        valid=np.isfinite(z)&(z>0)
        train=train[valid[train]]
        if len(train)<12:
            continue
        world=unproject(p,z,k[i],rt[i])
        for scale in (.6,.8,1.0,1.3,1.6):
            focal=scale*max(W,H)
            K=np.array([[focal,0,W/2],[0,focal,H/2],[0,0,1]],float)
            ok,rv,tv,ins=cv.solvePnPRansac(world[train],q[train],K,None,iterationsCount=350,reprojectionError=10.)
            if not ok or ins is None or len(ins)<12:
                continue
            R,_=cv.Rodrigues(rv)
            RT=np.column_stack([R,tv[:,0]])
            uv,_=project(world[train],K,RT)
            mse=np.median(np.linalg.norm(uv-q[train],axis=1))
            if np.isfinite(mse):
                candidates.append((len(ins),-mse,i,scale,K,RT,world,q,validation&valid))
    if not candidates:
        return {"registered":False,"reason":"insufficient independent source matches"},None
    n,err,i,scale,K,RT,world,q,test=max(candidates,key=lambda x:x[:4])
    uv,_=project(world[test],K,RT)
    d=np.linalg.norm(uv-q[test],axis=1)/np.hypot(W,H)
    labels=np.flatnonzero(np.isfinite(d))
    rate=float(np.sum(d<=.03)/len(d))
    group=next(g for g in groups if i+1 in g)
    report=dict(registered=bool(rate>=.6 and len(labels)>=8),training_inliers=n,
                test_matches=int(len(d)),test_fraction_within_3pct=round(rate,4),
                median_diag_test=round(float(np.median(d[labels])),6) if len(labels) else None,
                source_view=i+1,source_group=group,estimated_focal_image_width=scale*(max(W,H)/W),
                tolerance="0.03 image diagonal; match selection independent of the model, not ground-truth camera")
    return report,(shape,K,RT,group) if report["registered"] else None


def comparison_holdout(output, novel, registered, patches, shells=()):
    if registered is None:
        return
    (h,w),k,rt,group=registered
    source=cv.resize(novel,(w,h),interpolation=cv.INTER_AREA)
    blank=np.full_like(source,248)
    from public_surface import shell_render
    shell_render(blank,shells,group,source.shape,np.array([0,0,w,h]),k,rt,project)
    render_from_view(blank,patches,0,source.shape,np.array([[0,0,w,h]]),k[None],rt[None],group)
    Image.fromarray(np.concatenate([source,blank],axis=1)).save(output/"heldout-comparison.jpg",quality=89)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--depth",type=Path,required=True)
    parser.add_argument("--detections",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--geometry-limit",type=float,default=.025)
    parser.add_argument("--holdout",type=Path,help="Probe camera registration only; never used to generate or select 3D")
    parser.add_argument("images",nargs=5,type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    cv.setNumThreads(1)
    cv.setRNGSeed(1208)
    originals=[image_array(x) for x in args.images]
    d=np.load(args.depth)
    depth,k,rt,masks=(d[x] for x in ("depth","k","rt","masks"))
    if len(depth)!=5:
        parser.error("depth bundle must contain exactly the five candidate views")
    detections=json.loads(args.detections.read_text())
    if "sets" in detections:
        detections=next(iter(detections["sets"].values()))
    if len(detections["views"])!=5:
        parser.error("detector bundle must contain exactly five views")
    checks=tracks(originals,masks,depth,k,rt,args.geometry_limit)
    groups=components(5,{(t["a"],t["b"]) for t in checks if t["passes"]})
    from brickhouse.vision.detected_openings import opening_observations
    state,obs=opening_observations(detections)
    patches=lifted_patches(detections["views"],masks,depth,k,rt,state["objects"])
    meshes(args.output,patches,groups)
    from public_surface import shell_obj,visible_shell
    shells=[]
    for i,(rgb,fr) in enumerate(zip(originals,detections["views"],strict=True)):
        proposals=[a for a in fr["candidates"] if a["role"]=="building" and a["score"]>=.45]
        if not proposals:
            continue
        pr=max(proposals,key=lambda x:x["score"])
        bounds=np.clip(np.array(pr["box_xyxy"])/([fr["width"],fr["height"]]*2),0,1)
        shell=visible_shell(rgb,bounds,masks[i],depth[i],k[i],rt[i],unproject)
        if shell:
            shells.append((i+1,shell))
    shell_obj(args.output,shells,groups)
    compare(args.output,originals,patches,groups,masks,k,rt,shells)
    manifest={"input_sha256":[hashlib.sha256(x.read_bytes()).hexdigest() for x in args.images],
              "input_count":len(args.images),"calibration_input":False,
              "projection_error_limit_diagonal":args.geometry_limit,"checks":checks,"groups":groups,
              "patch_count":len(patches),"patches":patches,
              "visible_shells":[{"view":i,"faces":len(s["faces"]),"coverage":s["mask_fraction_of_detector_box"],
                                  "scope":s["scope"]} for i,s in shells],
              "roles": {r:sum(p["role"]==r for p in patches) for r in sorted(set(p["role"] for p in patches))}}
    try:
        manifest["functional"]=load_module_activity(detections,patches,groups,masks,k,rt,originals)
    except ImportError as e:
        manifest["functional_not_run"]=str(e)
    (args.output/"geometry.json").write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n")
    if args.holdout:
        novel=image_array(args.holdout)
        hold,registered=register_holdout(originals,novel,depth,k,rt,masks,groups)
        hold["holdout_sha256"]=hashlib.sha256(args.holdout.read_bytes()).hexdigest()
        hold["geometry_sha256"]=hashlib.sha256((args.output/"geometry.json").read_bytes()).hexdigest()
        (args.output/"holdout.json").write_text(json.dumps(hold,indent=2,allow_nan=False)+"\n")
        comparison_holdout(args.output,novel,registered,patches,shells)


if __name__=="__main__":
    main()
