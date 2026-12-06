"""Reconstruct two public EPFL scenes from images + supplied camera calibration.

No reference mesh or physical measurement enters the fit. Two complete views
are excluded from geometry construction and are triangulated independently.
The closed components are hypotheses, not a verification of unseen sides.
"""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import json
from itertools import combinations
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import ConvexHull, Delaunay, cKDTree

from brickhouse.render_inspection import Camera, MeshObject, render_views

SCENES = {"Herz-Jesu-P8": ("herzjesu_dense", (1, 5)),
          "entry-P10": ("castle_entry_dense", (2, 6))}
SOURCE = "https://documents.epfl.ch/groups/c/cv/cvlab-unit/www/data/multiview/denseMVS.html"


def load_views(directory):
    frames = []
    sift = cv.SIFT_create(nfeatures=6500, contrastThreshold=.018)
    for path in sorted(directory.glob("*.png")):
        z = cv.imread(str(path), cv.IMREAD_GRAYSCALE)
        if z is None:
            raise ValueError(f"Bad image: {path.name}")
        scale = min(1., 1024/max(z.shape))
        size = tuple(round(v*scale) for v in z.shape[::-1])
        tiny = cv.resize(z,size,interpolation=cv.INTER_AREA)
        keys, desc = sift.detectAndCompute(tiny,None)
        size_factor = np.diag((size[0]/z.shape[1],size[1]/z.shape[0],1.))
        calibration = path.with_suffix(".png.P")
        p = size_factor @ np.loadtxt(calibration)
        k, rot, camera, *_ = cv.decomposeProjectionMatrix(p)
        camera = (camera[:3,0]/camera[3,0]).astype(float)
        frames.append({"p":p, "eye":camera, "up":-rot[1], "right":rot[0],
                       "positions":np.asarray([key.pt for key in keys]),"desc":desc,"size":size,
                       "file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                       "camera_sha256":hashlib.sha256(calibration.read_bytes()).hexdigest()})
    return frames


def project(p, pts):
    h = pts @ p[:,:3].T + p[:,3]
    xy = np.divide(h[:,:2], h[:,[2]],out=np.full_like(h[:,:2],np.inf),where=abs(h[:,[2]])>1e-12)
    return xy,h[:,2]


def triangulate(a, b):
    # Cross-check appearance before any geometric filtering. Feature locations
    # are not supplied by the benchmark camera bundle.
    if a["desc"] is None or b["desc"] is None:
        return np.empty((0,3)), np.empty(0)
    matcher = cv.BFMatcher(cv.NORM_L2)
    def good(x,y):
        return {m.queryIdx:m.trainIdx for group in matcher.knnMatch(x,y,k=2)
                if len(group) == 2 for m,n in [group] if m.distance < .75*n.distance}
    ab,ba = good(a["desc"],b["desc"]),good(b["desc"],a["desc"])
    ij = [(i,j) for i,j in ab.items() if ba.get(j) == i]
    if not ij:
        return np.empty((0,3)),np.empty(0)
    i,j = np.array(ij).T
    q,r = a["positions"][i], b["positions"][j]
    out = cv.triangulatePoints(a["p"],b["p"],q.T,r.T)
    finite = abs(out[3]) > 1e-10
    pts, q,r = (out[:3,finite]/out[3,finite]).T, q[finite],r[finite]
    u,d = project(a["p"],pts); v,e = project(b["p"],pts)
    err = np.maximum(np.linalg.norm(u-q,axis=1),np.linalg.norm(v-r,axis=1))
    v1,v2 = pts-a["eye"],pts-b["eye"]
    s = np.linalg.norm(np.cross(v1,v2),axis=1)/(np.linalg.norm(v1,axis=1)*np.linalg.norm(v2,axis=1)+1e-12)
    ok = (d>0)&(e>0)&(s>.0436)&(err<1.6)
    return pts[ok],err[ok]


def fit_closed(points, up, right, eyes):
    """Fit a rectangular baseline then a closed convex exterior hypothesis."""
    center = np.median(points,axis=0)
    x = right-right.dot(up)*up
    x/=np.linalg.norm(x)
    y = np.cross(up,x)
    axes = np.stack((x,y,up),axis=1)
    coords = (points-center) @ axes
    lo,hi=np.quantile(coords,(.025,.975),axis=0)
    extent=hi-lo
    if np.min(extent) < 1e-7:
        raise ValueError("The calibrated views do not constrain 3D")
    unit = np.linalg.norm(extent)
    # Trim outliers with a single scale for all axes; keep real thin sections.
    trimmed = coords[((coords>=lo-.025*unit)&(coords<=hi+.025*unit)).all(axis=1)]
    verts=np.array(np.meshgrid(*zip(lo,hi),indexing="ij")).reshape(3,-1).T
    bounds = {"min":lo.tolist(),"max":hi.tolist(),"axes_from_camera_gravity_hint":axes.tolist()}
    variants = {name:(p @ axes.T+center,ConvexHull(p @ axes.T+center))
                for name,p in (("box",verts),("convex",trimmed))}
    # Fit an exterior wall in horizontal coordinates, independent of the
    # camera-bearing box. Keep scene-wide width/height but choose a real
    # supported *front* plane; the posterior closure is explicitly unverified.
    q=trimmed[:,:2]
    rng=np.random.default_rng(42)
    pairs=rng.integers(len(q),size=(768,2))
    directions=q[pairs[:,1]]-q[pairs[:,0]]
    lengths=np.linalg.norm(directions,axis=1)
    pairs,directions=pairs[lengths>.08*unit],directions[lengths>.08*unit]
    if len(pairs):
        normals=directions[:,[1,0]]*np.array([-1,1])
        normals/=np.linalg.norm(normals,axis=1)[:,None]
        camera_direction=(np.mean(eyes,axis=0)-center) @ axes[:,:2]
        normals*=np.where(normals @ camera_direction<0,-1.,1.)[:,None]
        offset=np.sum(normals*q[pairs[:,0]],axis=1)
        support=np.abs(q @ normals.T-offset)<.008*unit
        # Reject the strong planes that are clearly not an exterior face of
        # these observations. Eligibility depends only on fit samples.
        front=np.mean(q @ normals.T <= offset+.008*unit,axis=0)>.55
        score=support.sum(axis=0)*front
        best=int(np.argmax(score))
        if score[best]>=max(40,.08*len(q)):
            normal=normals[best]
            lateral=np.array([normal[1],-normal[0]])
            rotated=np.stack((q@lateral,q@normal,trimmed[:,2]),axis=1)
            lower,upper=np.quantile(rotated,(.025,.975),axis=0)
            upper[1]=float(np.median(rotated[support[:,best],1]))
            # Do not claim that closure can be located from the pictured front.
            lower[1]=min(lower[1],upper[1]-.12*unit)
            verts=np.array(np.meshgrid(*zip(lower,upper),indexing="ij")).reshape(3,-1).T
            back=np.column_stack((verts[:,0,None]*lateral+verts[:,1,None]*normal,verts[:,2]))
            pts=back @ axes.T+center
            variants["facade_guided"]=(pts,ConvexHull(pts))
            bounds["facade_fit"]={"inliers":int(score[best]),"trimmed_fit_samples":len(trimmed),
                                   "rear_closure":"unsupported_completion",
                                   "wall_normal":((axes[:,:2] @ normal).tolist())}
    return variants,bounds,float(unit)


def score_surface(hull, points, scale):
    # Signed support-plane distance, not nearest triangle distance outside
    # corners. It is a lower bound outside a convex hull and exact inside.
    normals=hull.equations[:,:3]; offsets=hull.equations[:,3]
    signed = np.max(points @ normals.T + offsets,axis=1)/scale
    distances=abs(signed)
    return {"median_abs_plane_residual_diag":float(np.median(distances)),
            "p90_abs_plane_residual_diag":float(np.quantile(distances,.90)),
            "near_surface_at_2pct_diag":float(np.mean(distances<=.02)),
            "points_outside":int(np.sum(signed>0))}


def write_obj(path,vertices,hull):
    # Emit only exposed vertices. Preserve all closed facets.
    ids = hull.vertices
    lookup = {int(i): j+1 for j,i in enumerate(ids)}
    with path.open("w") as f:
        f.write("# Calibrated-image massing hypothesis, source units not guaranteed metric\n")
        for i in ids:
            f.write("v "+" ".join(f"{x:.8g}" for x in vertices[i])+"\n")
        for face, equation in zip(hull.simplices,hull.equations,strict=True):
            a,b,c = vertices[face]
            if np.cross(b-a,c-a).dot(equation[:3]) < 0:
                face=face[[0,2,1]]
            f.write("f "+" ".join(str(lookup[int(i)]) for i in face)+"\n")


def observed_surface(points, frames, scale):
    """Triangulate short, depth-compatible patches, leaving unknown gaps open.

    Unlike the closed hypotheses this mesh represents only neighboring stereo
    evidence. The 2D screen-space triangulation is done independently for
    three training views chosen before holdout scoring.
    """
    faces=set()
    for frame in frames:
        p,z=project(frame["p"],points)
        width,height=frame["size"]
        ids=np.flatnonzero((z>0)&(p[:,0]>=0)&(p[:,0]<width)&(p[:,1]>=0)&(p[:,1]<height))
        ids=ids[np.argsort(z[ids],kind="stable")]
        _,cell=np.unique(np.floor(p[ids]/12).astype(int),axis=0,return_index=True)
        ids=ids[cell]
        if len(ids)<4:
            continue
        face_ids=ids[Delaunay(p[ids]).simplices]
        screen=p[face_ids]; world=points[face_ids]
        max_px=np.max(np.linalg.norm(screen-np.roll(screen,1,axis=1),axis=2),axis=1)
        max_world=np.max(np.linalg.norm(world-np.roll(world,1,axis=1),axis=2),axis=1)
        area=np.linalg.norm(np.cross(world[:,1]-world[:,0],world[:,2]-world[:,0]),axis=1)
        good=(max_px<48)&(max_world<.065*scale)&(area>5e-8*scale*scale)
        faces.update(tuple(sorted(face)) for face in face_ids[good])
    return np.asarray(sorted(faces),dtype=int).reshape((-1,3))


def surface_assets(out,name,points,faces,frame,scale):
    ids=np.unique(faces)
    lookup={i:j for j,i in enumerate(ids,1)}
    with (out/f"{name}-observed.obj").open("w") as f:
        f.write("# Observed stereo patches only; intentional unfilled gaps\n")
        for i in ids:
            f.write("v "+" ".join(f"{x:.8g}" for x in points[i])+"\n")
        for face in faces:
            f.write("f "+" ".join(str(lookup[int(i)]) for i in face)+"\n")
    center=np.median(points,axis=0)
    pts=(points-center)/scale
    by_shade={}
    illumination=np.array([.38,.49,.78])
    for tri in pts[faces]:
        n=np.cross(tri[1]-tri[0],tri[2]-tri[0]); n/=np.linalg.norm(n)
        color=tuple(int(c*(.6+.1*round(abs(n @ illumination)*4))) for c in (198,213,225))
        by_shade.setdefault(color,[]).append(tuple(tuple(v) for v in tri))
    parts=tuple(MeshObject(str(i),tuple(t),color) for i,(color,t) in enumerate(by_shade.items()))
    eye=frame["eye"]-center
    eye/=np.linalg.norm(eye)
    w,h=900,640
    view=render_views(parts,(Camera("near-training",tuple(eye*3),(0.,0.,0.),1.3,tuple(frame["up"])),),
                      width=w,height=h)[0]
    with Image.open(BytesIO(view.image_png)) as image:
        image.save(out/f"external-{name}-surface.webp",quality=88)
    return ids


def model(vertices,hull,anchor,scale):
    # Normalize for render safety and use separate tint per normal. The board
    # is intentionally untextured; no input or reference photos leave the fit.
    verts=(vertices-anchor)/scale
    mesh=[]
    for i,face in enumerate(hull.simplices):
        tri=tuple(tuple(v) for v in verts[face])
        n=hull.equations[i,:3]
        shade=.62+.38*abs(n@np.array([.38,.49,.78]))
        mesh.append(MeshObject(f"surface-{i}",(tri,),tuple(int(c*shade) for c in (198,213,225))))
    return tuple(mesh)


def board(path,title,results,points,up,right,scale):
    anchor=np.median(points,axis=0)
    h = right-right.dot(up)*up
    h/=np.linalg.norm(h)
    v=np.cross(up,h)
    cameras=tuple(Camera(str(i),tuple(d*3), (0.,0.,0.), 1.65,tuple(up))
                  for i,d in enumerate((v+.7*h+.44*up,-v+.6*h+.6*up,-h+.55*up)))
    w,height=640,560
    names={"box":"boîte de base","convex":"enveloppe convexe","facade_guided":"façade dominante"}
    im=Image.new("RGB",(w*len(results),3*height+63),"#f5f6f8")
    dr=ImageDraw.Draw(im)
    try: font=ImageFont.truetype("DejaVuSans.ttf",24)
    except OSError: font=ImageFont.load_default()
    for col,name in enumerate(results):
        dr.text((18+col*w,12),f"{title} : {names[name]}",
                font=font,fill="#283747")
        for row,frame in enumerate(render_views(model(*results[name],anchor,scale),cameras,width=w,height=height)):
            im.paste(Image.open(BytesIO(frame.image_png)).convert("RGB"),(col*w,58+row*height))
    im.save(path,quality=88)


def run(directory,out,name,holdout):
    frames=load_views(directory)
    if len(frames) < 6:
        raise ValueError("At least four fit and two disjoint held-out views are required")
    fit=[i for i in range(len(frames)) if i not in holdout]
    pts=[]; pairs=[]
    for i,j in combinations(fit,2):
        p,e = triangulate(frames[i],frames[j])
        if len(p):
            pts.append(p); pairs.append({"fit_views":[i,j],"retained":len(p)})
    if len(pts)<3:
        raise ValueError("Not enough fit stereo pairs")
    points=np.concatenate(pts)
    # Prevent a texture-rich stereo pair from dominating solely by duplicate
    # counts; neighboring 3D estimates snap to one deterministic representative.
    distance=np.median(np.linalg.norm(points-frames[fit[0]]["eye"],axis=1))
    _,voxel_ids=np.unique(np.rint(points/(.00125*distance)),axis=0,return_index=True)
    points=points[voxel_ids]
    up=np.mean([frames[i]["up"] for i in fit],axis=0); up/=np.linalg.norm(up)
    right=frames[fit[len(fit)//2]]["right"].copy()
    results,bounds,scale=fit_closed(points,up,right,np.array([frames[i]["eye"] for i in fit]))
    p,e=triangulate(*(frames[i] for i in holdout))
    if len(p)<10:
        raise ValueError("Insufficient independent stereo evidence")
    center=np.median(points,axis=0)
    # Remove mismatches wildly distant from the fitted subject, not ordinary
    # holdout points outside one of the tested variants.
    near=np.linalg.norm(p-center,axis=1) < 1.5*scale
    p,e=p[near],e[near]
    if len(p)<10:
        raise ValueError("Insufficient holdout stereo near target")
    norms = (np.array([f["eye"] for f in frames])-center)
    norms /= np.linalg.norm(norms,axis=1)[:,None]
    spread = float(np.degrees(np.arccos(np.clip(np.min(norms @ norms.T),-1,1))))
    stats={}
    for variant,(vertices,hull) in results.items():
        edges = [tuple(sorted((int(face[i]),int(face[(i+1)%3]))))
                 for face in hull.simplices for i in range(3)]
        _,counts=np.unique(edges,axis=0,return_counts=True)
        stats[variant] = {"vertices":len(hull.vertices),"faces":len(hull.simplices),
                          "closed_edge_pairing":bool((counts==2).all()),
                          "holdout":score_surface(hull,p,scale)}
        if not stats[variant]["closed_edge_pairing"]:
            raise ValueError("The envelope is not closed")
        write_obj(out/f"{name}-{variant}.obj",vertices,hull)
    board(out/f"external-{name}.webp",name,results,points,up,right,scale)
    source_frames=[frames[fit[i]] for i in (0,len(fit)//2,len(fit)-1)]
    faces=observed_surface(points,source_frames,scale)
    detail=None
    if len(faces):
        ids=surface_assets(out,name,points,faces,source_frames[1],scale)
        d,_=cKDTree(points[ids]).query(p)
        detail={"vertices":len(ids),"faces":len(faces),"status":"open_parts_only",
                "median_holdout_nearest_vertex_diag":float(np.median(d)/scale),
                "not_comparable_to_closed_plane_metric":True}
    base=stats["box"]["holdout"]
    for variant,record in stats.items():
        h=record["holdout"]
        record["vs_box"] = ("baseline" if variant=="box" else
            "better_on_measured_points_only" if
            h["median_abs_plane_residual_diag"] < base["median_abs_plane_residual_diag"]
            and h["p90_abs_plane_residual_diag"] <= base["p90_abs_plane_residual_diag"]
            and h["near_surface_at_2pct_diag"] >= base["near_surface_at_2pct_diag"]
            else "no_nonregressing_improvement")
    return {"system":"calibrated_sparse_stereo_closed_coarse_exterior",
            "photo_authors":"C. Strecha et al. CVPR 2008", "data":SOURCE,
            "views":[{k:f[k] for k in ("file","sha256","camera_sha256")} for f in frames],
            "fit_views":fit,"holdout_views":list(holdout),"fit_pairs":pairs,
            "fit_voxels":len(points),"holdout_points":len(p),
            "holdout_median_pair_reprojection_px_at_1024":float(np.median(e)),
            "maximum_view_separation_deg_around_fit_median":spread,
            "unseen_closure_status":"hypothesis_only",
            "architectural_semantics_or_roof_completeness_validated":False,
            "metric_scale_claimed":False,"owner_dimensions_used":False,"known_camera_calibration_used":True,
            "bounds":bounds,"variants":stats,"observed_surface":detail}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True,help="Extract EPFL images and P-matrices into named scene folders")
    parser.add_argument("--output",type=Path,required=True)
    opt=parser.parse_args()
    opt.output.mkdir(parents=True,exist_ok=True)
    cv.setNumThreads(2)
    result={name:run(opt.data/folder/folder/"urd",opt.output,name,holdout)
            for name,(folder,holdout) in SCENES.items()}
    (opt.output/"external-reconstruction.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
