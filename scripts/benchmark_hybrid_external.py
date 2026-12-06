"""Finite architectural plane patches from coherent public-photo groups.

This is a calibrated-frame transfer benchmark, not an automatic registration
of disconnected cameras and not a watertight or semantically certified model.
Fit-only thresholds are fixed below; entire stereo pairs are withheld.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from io import BytesIO
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pycolmap as pc

from brickhouse.render_inspection import Camera, MeshObject, render_views
from scripts import benchmark_external_massings as mass
from scripts import benchmark_independent_transfer as transfer


@dataclass(frozen=True)
class Patch:
    role: str
    triangles: np.ndarray
    support: tuple[int, int]
    residual: float
    normal: np.ndarray


def unit(a):
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    return np.divide(a, n, out=np.zeros_like(n*a), where=n>1e-12)


def unique_points(points, voxel):
    if not len(points):
        return np.empty((0,3))
    _,i = np.unique(np.floor(np.asarray(points)/voxel).astype(int), axis=0, return_index=True)
    return np.asarray(points)[i]


def fit_patches(points, memberships, up, *, limit=9, seed=1902):
    """Fit bounded planes and materialize densely supported cells, not closure.

    Memberships mark group evidence for each common-frame point. A joint plane
    never increases the confidence of an individual cell absent local samples.
    Distances and tile size are expressed as fractions of the fit diagonal.
    """
    up=unit(np.asarray(up, float))
    points=np.asarray(points, float)
    memberships=np.asarray(memberships, bool)
    if memberships.shape!=(len(points),2) or not np.isfinite(points).all() or np.linalg.norm(up)<.9:
        raise ValueError("Invalid common-frame points/group labels/up direction")
    tol, cell=.0075,.032
    rng=np.random.default_rng(seed)
    pending=np.arange(len(points))
    patches=[]
    for _ in range(limit):
        if len(pending)<32:
            break
        q=points[pending]
        sample=q[rng.integers(len(q),size=(480,3))]
        ns=unit(np.cross(sample[:,1]-sample[:,0],sample[:,2]-sample[:,0]))
        valid=np.linalg.norm(ns,axis=1)>.9
        ns,a=ns[valid],sample[valid,0]
        if not len(ns):
            break
        ds=np.sum(ns*a,axis=1)
        close=np.abs(q @ ns.T-ds) <= tol
        # Flat lines are not planes. Rank by independent occupied 3D cells,
        # not raw repeated texture matches or a prefered architectural shape.
        coarse=np.floor(q/.024).astype(int)
        _,idx=np.unique(coarse,axis=0,return_index=True)
        scores=close[idx].sum(axis=0)
        winner=None
        for j in np.argsort(-scores,kind="stable")[:24]:
            rows=q[close[:,j]]
            if len(rows)<24 or scores[j]<18:
                break
            c=np.median(rows,axis=0)
            _,_,axes=np.linalg.svd(rows-c,full_matrices=False)
            centered=(rows-c)@axes[:2].T
            if min(np.ptp(np.quantile(centered,(.1,.9),axis=0),axis=0))<.055:
                continue
            winner=axes[-1],c,axes[:2]
            break
        if winner is None:
            break
        normal,c,axes=winner
        distances=np.abs((q-c) @ normal)
        inliers=distances<=tol
        rows=q[inliers]
        if len(rows)<24:
            break
        xy=(rows-c) @ axes.T
        cells=np.floor(xy/cell).astype(int)
        occupied,counts=np.unique(cells,axis=0,return_counts=True)
        viable=occupied[counts>=2]
        if len(viable)<6:
            # Remove only the strongest rejected fit, not its neighbours.
            pending=pending[~inliers]
            continue
        coords=(viable[:,None,:]+np.array([[0,0],[1,0],[1,1],[0,1]]))*cell
        corners=coords @ axes+c
        triangles=corners[:,[[0,1,2],[0,2,3]],:].reshape(-1,3,3)
        dot=abs(normal@up)
        role=("vertical" if dot<.24 else "level" if dot>.9 else "inclined")
        patches.append(Patch(role,triangles,tuple(memberships[pending[inliers]].sum(axis=0).tolist()),
                             float(np.median(distances[inliers])),normal))
        pending=pending[~inliers]
    return patches


def point_triangle_distance(points, tri, block=48):
    """Exact finite-triangle distances; no infinite support-plane shortcut."""
    points=np.asarray(points,float)
    tri=np.asarray(tri,float).reshape((-1,3,3))
    if not len(tri):
        return np.full(len(points),np.inf)
    a,b,c=np.moveaxis(tri,1,0)
    ab,ac=b-a,c-a
    n=np.cross(ab,ac)
    n2=np.einsum("ni,ni->n",n,n)
    valid=n2>1e-20
    den=np.where(valid,n2,1.)
    ab2=np.einsum("ni,ni->n",ab,ab)
    ac2=np.einsum("ni,ni->n",ac,ac)
    d=np.einsum("ni,ni->n",ab,ac)
    output=[]
    for start in range(0,len(points),block):
        p=points[start:start+block,None,:]
        v=p-a
        u1=np.einsum("mni,ni->mn",v,ab)
        u2=np.einsum("mni,ni->mn",v,ac)
        beta=(ac2*u1-d*u2)/den
        gamma=(ab2*u2-d*u1)/den
        interior=(beta>=0)&(gamma>=0)&(beta+gamma<=1)&valid
        d2=np.where(interior,np.einsum("mni,ni->mn",v,n)**2/den,np.inf)
        for x,y in ((a,b),(b,c),(c,a)):
            e=y-x
            offset=p-x
            fraction=np.clip(np.einsum("mni,ni->mn",offset,e)/np.maximum(np.einsum("ni,ni->n",e,e),1e-20),0,1)
            diff=offset-fraction[...,None]*e
            d2=np.minimum(d2,np.einsum("mni,mni->mn",diff,diff))
        output.extend(np.sqrt(d2.min(axis=1)))
    return np.asarray(output)


def score(d):
    return {"median_pct_fit_diagonal":float(np.median(d)*100),
            "p90_pct_fit_diagonal":float(np.quantile(d,.9)*100),
            "within_2pct_fit_diagonal":float(np.mean(d<=.02))}


def sceaux(directory, out):
    names=sorted(p.name for p in directory.glob("*.JPG"))
    sealed=transfer.SEALED
    fitted=[n for n in names if n not in sealed]
    if len(fitted)!=9 or not set(sealed)<=set(names):
        raise ValueError("Expected 11 Sceaux views")
    k=np.diag((.5,.5,1.))@np.loadtxt(directory/"K.txt")
    fit=transfer.extract(directory,fitted,k,out/"fit")
    hold=transfer.extract(directory,sealed,k,out/"hold")
    pc.match_exhaustive(fit,device=pc.Device.cpu,matching_options=pc.FeatureMatchingOptions(num_threads=2))
    rec,summary=transfer.rebuild(fit,out/"fit",out/"reconstruction")
    if rec is None or rec.num_reg_images()!=9:
        raise ValueError(f"Sceaux calibration incomplete: {summary!r}")
    with pc.Database.open(hold) as h,pc.Database.open(fit) as f:
        local,fresh_frames=transfer.localize(h,f,rec,sealed,k)
    if len(fresh_frames)!=2:
        raise ValueError("Could not independently localize two sealed Sceaux views")
    fresh,errors=mass.triangulate(*fresh_frames)
    images={i:rec.image(i) for i in rec.reg_image_ids()}
    group_a=set(fitted[:5]);group_b=set(fitted[4:])
    points=[[],[]]
    for q in rec.points3D.values():
        members={images[e.image_id].name for e in q.track.elements if e.image_id in images}
        for group,cloud in zip((group_a,group_b),points,strict=True):
            if len(group&members)>=2:
                cloud.append(q.xyz)
    frames=[{"p":k@im.cam_from_world().matrix(),"eye":im.projection_center(),
             "up":-im.cam_from_world().matrix()[1,:3],"right":im.cam_from_world().matrix()[0,:3],
             "size":(1416,1064)} for im in sorted(images.values(),key=lambda im:im.name)]
    return [np.asarray(c) for c in points],frames,fresh,errors,{
        "data":transfer.SOURCE,"source_commit":transfer.SOURCE_COMMIT,
        "photographer":"Pierre Moulon (2012)",
        "sha256":{n:transfer.digest(directory/n) for n in names+["K.txt"]},
        "groups":[sorted(group_a),sorted(group_b)],"sealed":list(sealed),
        "coordinates":"Shared poses from fit-only PyCOLMAP. Published intrinsics only.",
        "sealed_localization":local}


def herzjesu(directory):
    frames=mass.load_views(directory)
    sealed=(1,5)
    groups=((0,2,3,4),(3,4,6,7))
    if len(frames)!=8:
        raise ValueError("Expected Herz-Jesu-P8 with P-matrices")
    clusters=[]
    for group in groups:
        p=[mass.triangulate(frames[a],frames[b])[0] for a,b in combinations(group,2)]
        clusters.append(np.concatenate(p))
    fresh,errors=mass.triangulate(*(frames[i] for i in sealed))
    return clusters,[f for i,f in enumerate(frames) if i not in sealed],fresh,errors,{
        "data":mass.SOURCE,
        "photographer":"C. Strecha et al. CVPR 2008",
        "sha256":{f["file"]:f["sha256"] for f in frames}|{f["file"]+".P":f["camera_sha256"] for f in frames},
        "groups":[[frames[i]["file"] for i in g] for g in groups],
        "sealed":[frames[i]["file"] for i in sealed],
        "coordinates":"Published projections, no pose inference and no reference surface."}


def benchmark(groups, frames, rejected, errs, source):
    merged=np.concatenate(groups)
    center=np.median(merged,axis=0)
    # Identical fit-only crop for every comparator. Keep the reject counts
    # because foreground/background separation is not certified.
    rd=np.linalg.norm(merged-center,axis=1)
    cutoff=np.quantile(rd,.89)*1.25
    groups=[g[np.linalg.norm(g-center,axis=1)<=cutoff] for g in groups]
    merged=np.concatenate(groups)
    up=unit(np.mean([f["up"] for f in frames],axis=0))
    right=frames[len(frames)//2]["right"]
    fit,_,scale=mass.fit_closed(merged,up,right,np.stack([f["eye"] for f in frames]))
    keep=np.linalg.norm(rejected-center,axis=1)<1.25*scale
    hold=(rejected[keep]-center)/scale
    if len(hold)<20 or min(map(len,groups))<40:
        raise ValueError("Insufficient independent views, fit groups or holdout geometry")
    a,b=[unique_points((g-center)/scale,.004) for g in groups]
    keys=np.floor(np.concatenate((a,b))/.004).astype(int)
    _,indices,inv=np.unique(keys,axis=0,return_index=True,return_inverse=True)
    points=np.concatenate((a,b))[indices]
    membership=np.zeros((len(points),2),bool)
    membership[inv[:len(a)],0]=True
    membership[inv[len(a):],1]=True
    patches=fit_patches(points,membership,up)
    if not patches:
        raise ValueError("No architectural surface patch")
    planar=np.concatenate([p.triangles for p in patches])
    box_v,box_h=fit["box"]; box=((box_v-center)/scale)[box_h.simplices]
    selected=[frames[i] for i in np.linspace(0,len(frames)-1,3,dtype=int)]
    world=points*scale+center
    faces=mass.observed_surface(world,selected,scale)
    free=points[faces]
    if not len(free):
        raise ValueError("No local freeform comparison surface")
    # Keep local stereo facets specifically where finite architectural planes
    # do not provide evidence. Mask entire triangles at vertices and centroid:
    # conservatively omit only when all four probes are near the plane mesh.
    probes=np.concatenate((free,free.mean(axis=1)[:,None,:]),axis=1)
    on_planes=(point_triangle_distance(probes.reshape(-1,3),planar).reshape(-1,4)<.010).all(axis=1)
    remainder=free[~on_planes]
    hybrid=np.concatenate((planar,remainder))
    render={"box":[("envelope",box)],"freeform":[("unresolved",free)],
            "hybrid":[*( (p.role,p.triangles) for p in patches),("unresolved",remainder)]}
    result=dict(source, fit_points=len(points),fit_group_points=[len(a),len(b)],
                points_shared_in_common_grid=int(membership.all(axis=1).sum()),
                novel_sealed_stereo_points=len(hold),sealed_outside_fit_radius=int((~keep).sum()),
                sealed_median_stereo_reprojection_px=float(np.median(errs[keep])),
                scale="relative fit diagonal; no metre or owner dimensions",
                patch_count=len(patches),patches=[{"role_hint":p.role,"group_support":list(p.support),
                                                  "triangles":len(p.triangles),
                                                  "fit_median_pct_diagonal":100*p.residual} for p in patches],
                replaced_freeform_faces=int(on_planes.sum()),
                scores={n:dict(triangles=len(t),**score(point_triangle_distance(hold,t))) for n,t in
                        (("box",box),("freeform",free),("planar_only",planar),("hybrid",hybrid))},
                closure="unknown; neither planar nor hybrid mesh fills unobserved parts",
                includes_environmental_structures=True, semantic_validation=False)
    return result,render,up,right


COLORS={"envelope":(160,170,182),"vertical":(187,157,117),"level":(141,173,149),
        "inclined":(130,152,196),"unresolved":(100,127,148)}


def board(path,rendered):
    width,height=650,475
    im=Image.new("RGB",(width*3,2*(height+100)*len(rendered)),"#f5f6f8")
    dr=ImageDraw.Draw(im)
    try: font=ImageFont.truetype("DejaVuSans.ttf",25)
    except OSError: font=ImageFont.load_default()
    labels={"box":"Boîte fermée","freeform":"Stéréo locale ouverte","hybrid":"Plans bornés + stéréo restante"}
    y=0
    for name,rows,up,right in rendered:
        h=unit(right-right.dot(up)*up); facing=np.cross(up,h)
        cameras=tuple(Camera(str(i),tuple(d*3),(0.,0.,0.),1.56,tuple(up)) for i,d in
                      enumerate((facing+.52*h+.41*up,-facing+.75*h+.6*up)))
        for j,(key,parts) in enumerate(rows.items()):
            # Deterministic lightweight rendering only. Evaluation is on the
            # complete mesh, not display sampling.
            objects=tuple(MeshObject(str(i),tuple(map(tuple,t)),COLORS[k])
                          for i,(k,t) in enumerate(parts) if len(t))
            dr.text((18+j*width,y+18),f"{name} · {labels[key]}",font=font,fill="#283747")
            for n,view in enumerate(render_views(objects,cameras,width=width,height=height)):
                im.paste(Image.open(BytesIO(view.image_png)).convert("RGB"),(j*width,y+62+n*height))
        y+=2*(height+100)
    im.save(path,quality=84)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sceaux",type=Path,required=True)
    parser.add_argument("--herzjesu",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    cv.setNumThreads(2)
    result={}; render=[]
    with TemporaryDirectory(prefix="boldungo-public-") as tmp:
        for name,fn in (("Sceaux",lambda:sceaux(args.sceaux,Path(tmp))),
                        ("Herz-Jesu-P8",lambda:herzjesu(args.herzjesu))):
            print(f"Benchmark {name}",flush=True)
            result[name],*visual=benchmark(*fn())
            render.append((name,*visual))
            print(name,result[name]["scores"],flush=True)
    board(args.output/"public-hybrid-comparatif.webp",render)
    (args.output/"public-hybrid-results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
