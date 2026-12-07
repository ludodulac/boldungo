"""House-wide photo-only proportion challenge with frozen camera fits."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from brickhouse.render_inspection import Camera, MeshObject, render_views, scene_sha256
from scripts import benchmark_constructive_ouvrage as con
from scripts import benchmark_independent_house as ref
from scripts import benchmark_spatial_construction as old
from scripts import reconstruct_constructive_house as build


PAPER="#f5f6f8"
INK="#263239"
FONT="DejaVuSans.ttf"
# Reviewer marks on ORIGINAL PHOTO thumbnails. No owner corrections.
# Upper glazing and top corner train positions; opposite eave end is
# reserved only for the two uphill views. Dark window bounds are approximate.
PORTRAIT={4:{"eaves":((72,66),(304,265)),
              "window":((101,122),(151,153),(148,267),(100,251)),
              "mouth":((135,465),(238,463),(232,694),(129,680))},
          5:{"eaves":((191,199),(331,322)),
              "window":((198,240),(230,269),(229,333),(195,325)),
              "mouth":((258,502),(345,500),(342,647),(259,643))}}
MASKS={
  "P3-rail": ((355,204),(599,207),(650,230),(646,272),(611,265),(356,253)),
  "P3-fascia": ((360,251),(611,261),(648,272),(651,282),(611,273),(358,266)),
  "P4-mouth": PORTRAIT[4]["mouth"],
  "P5-mouth": PORTRAIT[5]["mouth"],
  "P5-stair-visible": ((54,527),(109,508),(162,545),(288,630),(293,715),(103,694),(48,681)),
}
TIMBER=("timber-deck","timber-post","timber-brace","guardrail")
LABELS={"reference":"Référence 2285437", "deck-short":"Terrasse : portée réduite",
        "deck-long":"Terrasse : portée accrue", "annex-large":"Palier maçonné plus profond",
        "annex-small":"Palier maçonné moins profond", "grade-level":"Rue : scénario à niveau",
        "tread-alternative":"Escalier : volées rééquilibrées",
        "garden-linked-low":"Terrasse, palier et accès abaissés",
        "garden-linked-high":"Terrasse, palier et accès relevés", "body-short":"Maison moins profonde"}


@dataclass(frozen=True)
class Fit:
    camera: Camera
    train_median_px: float
    hold_median_px: float
    held_count: int
    fit_count: int
    size: tuple[int,int]


def _bounds(mesh,name):
    lo,hi=old.position(mesh,name)
    return tuple(map(float,lo)),tuple(map(float,hi))


def window_witness(mesh,name,plane):
    lo,hi=_bounds(mesh,name)
    if plane=="garden":
        return [(0,hi[1],hi[2]),(0,lo[1],hi[2]),(0,lo[1],lo[2]),(0,hi[1],lo[2])]
    if plane=="street":
        return [(1,lo[1],hi[2]),(1,hi[1],hi[2]),(1,hi[1],lo[2]),(1,lo[1],lo[2])]
    return [(lo[0],0,hi[2]),(hi[0],0,hi[2]),(hi[0],0,lo[2]),(lo[0],0,lo[2])]


def anchors(mesh, i):
    if i in (1,2):
        o=build.OBSERVATIONS[i-1]
        plane="front" if i==1 else "street"
        prefix=f"{plane}-wall-opening-"
        n=4 if i==1 else 1
        w=[]; p=[]; hold=[]; hpx=[]
        for k,r in enumerate(o["openings"],1):
            dest_x,dest_y=(w,p) if k<=n else (hold,hpx)
            dest_x.extend(window_witness(mesh,prefix+str(k),plane))
            dest_y.extend(r)
        if i==1:
            roof=next(o for o in mesh if o.object_id=="front-gable")
            point=max(roof.triangles[0],key=lambda q:q[2])
            hold.append(point);hpx.append(o["ridge"])
        else:
            # One additional nominal façade point, where the far eave ends;
            # near roof is cropped and excluded.
            _,top=_bounds(mesh,"street-wall")
            w.append((1,top[1],top[2]));p.append(o["wall"][1])
        return (w,p,hold,hpx,o["size"])
    _,top=_bounds(mesh,"garden-wall")
    rear=(0,top[1],top[2]); front=(0,0,top[2])
    if i==3:
        o=build.OBSERVATIONS[2]
        w=window_witness(mesh,"garden-wall-opening-1","garden")+[rear,front]
        p=list(o["openings"][0])+list(o["wall"][:2])
        # Tops of the partly occluded lower openings are kept out of the fit.
        hold=[]; hpx=[]
        for k in (1,2):
            hold.extend(window_witness(mesh,f"garden-wall-opening-{k+1}","garden")[:2])
            hpx.extend(o["openings"][k][:2])
        return w,p,hold,hpx,o["size"]
    a=PORTRAIT[i]
    w=window_witness(mesh,"garden-wall-opening-1","garden")+[rear]
    return w,list(a["window"])+[a["eaves"][0]],[front],[a["eaves"][1]],(405,900)


def _oriented(eye, i):
    return eye[1]<-.01 if i==1 else eye[0]>1.01 if i==2 else eye[0]<-.01


def pose_variants(mesh,i):
    world,pixels,hold,hpx,size=anchors(mesh,i)
    w,h=size
    X,U,Y,V=(np.ascontiguousarray(v,dtype=np.float64) for v in (world,pixels,hold,hpx))
    out=[]
    for f in np.linspace(.60,1.64,14)*max(w,h):
        k=np.array(((f,0,w/2),(0,f,h/2),(0,0,1.)),dtype=np.float64)
        # Exact intrinsics are not available. Fit only static façade features
        # and choose a profile by fit, never by annex or withheld residual.
        try:
            ok,r,t=cv.solvePnP(X,U,k,None,flags=cv.SOLVEPNP_SQPNP)
            if not ok:
                continue
            r,t=cv.solvePnPRefineLM(X,U,k,None,r,t)
        except cv.error:
            continue
        R=cv.Rodrigues(r)[0]
        eye=(-R.T@t).ravel()
        if not _oriented(eye,i) or np.any((X@R.T+t.ravel())[:,2]<=.01):
            continue
        train=cv.projectPoints(X,r,t,k,None)[0][:,0,:]
        reserve=cv.projectPoints(Y,r,t,k,None)[0][:,0,:]
        score=lambda a,b: float(np.median(np.linalg.norm(a-b,axis=1)))
        up=R.T@np.array((0.,-1.,0.))
        forward=R.T@np.array((0.,0.,1.))
        if up[2]<.30:
            continue
        row=Fit(Camera(f"P{i}",tuple(eye),tuple(eye+forward),1.85,tuple(up),float(f)),
                score(train,U),score(reserve,V),len(Y),len(X),size)
        out.append(row)
    if not out:
        raise ValueError(f"No physically oriented camera proxy for P{i}")
    # Best-fit and another comparably trained but meaningfully different focal
    # length. Disjoint thresholds below use both, not the most favorable pose.
    seq=sorted(out,key=lambda a:a.train_median_px)
    best=seq[0]
    alternative=next((v for v in seq[1:] if abs(v.camera.focal_px/best.camera.focal_px-1)>.14
                       and v.train_median_px<=best.train_median_px+4),None)
    return (best,alternative) if alternative else (best,)


def transform_object(o, change):
    return MeshObject(o.object_id,tuple(tuple(change(*p) for p in t) for t in o.triangles),o.rgb)


def stretch_timber(mesh, ratio):
    # Deeper or shallower timber only. Keep the existing wall and material
    # transition fixed in Y and Z. Challenge retained connections separately.
    return tuple(transform_object(o,lambda x,y,z:(x*ratio,y,z)) if o.object_id.startswith(TIMBER)
                 else o for o in mesh)


def stretch_annex(mesh, ratio):
    # Move the outboard masonry edge and stair links in one scene revision.
    # Preserve the shared timber termination and the wall contact at x=0.
    roles=("landing-deck","portal-","ouvrage-","terrace-to-landing-threshold")
    return tuple(transform_object(o,lambda x,y,z:(x*ratio,y,z)) if o.object_id.startswith(roles)
                 else o for o in mesh)


def linked_garden_level(mesh,delta):
    """Move timber plus masonry and treads as a single monotone hypothesis.

    Hold the garden terrain, facade above the lower openings, and the lead-in
    at grade. No independent roof, front facade, street or window repainting.
    This is a relative-level alternative, not a measured physical floor.
    """
    deck=_bounds(mesh,"timber-deck")[1][2]
    rails=("garden-wall","decomp-garden-",*TIMBER,"landing-deck","portal-",
           "ouvrage-","terrace-to-landing-threshold")
    ground=0.
    fixed=deck+.27
    if not ground<deck+delta<fixed:
        raise ValueError("Alternative would invert the garden elevation order")
    def move(x,y,z):
        if ground<z<=deck:
            z=ground+(z-ground)*(deck+delta-ground)/(deck-ground)
        elif deck<z<fixed:
            z=deck+delta+(z-deck)*(fixed-deck-delta)/(fixed-deck)
        return x,y,z
    return tuple(transform_object(o,move) if o.object_id.startswith(rails) else o for o in mesh)


def level_street(mesh):
    o=next(o for o in mesh if o.object_id=="terrain-street")
    z=min(p[2] for t in o.triangles for p in t if abs(p[1])<1e-8)
    return tuple(transform_object(o,lambda x,y,_z:(x,y,z)) if o.object_id=="terrain-street"
                 else o for o in mesh)


def xyz_ratios(mesh):
    def size(id):
        a,b=_bounds(mesh,id)
        return np.subtract(b,a)
    w=max(size("front-wall")[:2])
    v=size("garden-wall")[1]
    wall_height=size("front-wall")[2]
    dl=size("timber-deck")
    a,b=size("ouvrage-flight-0"),size("ouvrage-flight-1")
    return {
        "side_width_over_front":float(v/w),
        "front_wall_height_over_width":float(wall_height/w),
        "deck_depth_over_front":float(dl[0]/w),
        "deck_length_over_wall":float(dl[1]/v),
        "deck_depth_over_length":float(dl[0]/dl[1]),
        "masonry_depth_over_deck":float(size("landing-deck")[0]/dl[0]),
        "stair_upper_over_lower_plan":float(b[1]/a[0]),
        "stair_upper_over_lower_height":float(b[2]/a[2]),
        "stair_palier_width_over_lower_width":float(size("ouvrage-turn")[0]/a[1]),
    }



def eave_pose(mesh,i=3):
    """Independent camera family for P3: near-side view + eave segment.

    A plane-only pinhole fit can reproduce upper windows yet show an entire
    facing wall that is absent from the source. This method bounds yaw using
    the end wall visibility, not the terrace or stair to be evaluated.
    """
    from brickhouse.render_inspection import _camera_basis
    o=build.OBSERVATIONS[2]
    w,h=o["size"]
    fp,fq=map(np.asarray,o["wall"][:2])
    _,top=_bounds(mesh,"garden-wall")
    a=np.array((0,top[1],top[2])); b=np.array((0,0,top[2]))
    values=[]
    for yaw in (.03,-.08):
        view=np.array((1.,yaw,-.04))
        view/=np.linalg.norm(view)
        _,_,_,r,u=_camera_basis(Camera("P3",tuple(-10*view),(0,0,0),1.))
        edge=np.array(((b-a)@r,-(b-a)@u))
        slide=fq-fp
        roll=np.arctan2(edge[1],edge[0])-np.arctan2(slide[1],slide[0])
        up=u*np.cos(roll)+r*np.sin(roll)
        _,_,_,r,u=_camera_basis(Camera("P3",tuple(-10*view),(0,0,0),1.,tuple(up)))
        ratio=np.linalg.norm(slide)/np.linalg.norm(edge)
        focus=(a+b)/2-r*((fp[0]+fq[0])/2-w/2)/ratio+u*((fp[1]+fq[1])/2-h/2)/ratio
        cam=Camera("P3",tuple(focus-10*view),tuple(focus),h/ratio,tuple(up))
        X=window_witness(mesh,"garden-wall-opening-1","garden")
        pix=project(X,cam,(w,h))
        res=float(np.median(np.linalg.norm(pix-np.asarray(o["openings"][0]),axis=1)))
        values.append(Fit(cam,0.,res,len(X),2,(w,h)))
    return tuple(values)

def project(points,camera,size):
    from brickhouse.render_inspection import _camera_basis
    eye,_,forward,right,up=_camera_basis(camera)
    xyz=np.asarray(points,dtype=float)-eye
    z=xyz @ forward
    if np.any(z<=.01):
        return None
    f=camera.focal_px
    if f is None:
        local=np.asarray(points)-np.asarray(camera.target)
        scale=size[1]/camera.span
        return np.c_[(local@right)*scale+size[0]/2,-(local@up)*scale+size[1]/2]
    return np.c_[(xyz@right)*f/z+size[0]/2,-(xyz@up)*f/z+size[1]/2]


def iou(a,b):
    if not (a|b).any():
        return None
    return float((a&b).sum()/(a|b).sum())


def mouth_projection(mesh,fit):
    al,bl=_bounds(mesh,"portal-side-return")
    ar,br=_bounds(mesh,"portal-wall-jamb")
    ll,lh=_bounds(mesh,"portal-lintel")
    y=lh[1]
    z=min(al[2],ar[2])
    return project(((bl[0],y,ll[2]),(ar[0],y,ll[2]),(ar[0],y,z),(bl[0],y,z)),fit.camera,fit.size)


def undirected(points):
    d=np.subtract(points[1],points[0])
    if np.linalg.norm(d)<1e-8:
        return None
    return float((np.degrees(np.arctan2(d[1],d[0]))+90)%180-90)


def wave_distance(a,b):
    return float(abs((a-b+90)%180-90))


def xys(mesh,ident):
    # Both original flights use a quad side skin as their first two triangles.
    o=next((x for x in mesh if x.object_id==ident),None)
    return o.triangles[0][:2] if o else None


def profile(mesh,fit,i):
    metrics={}
    cam=fit.camera
    w,h=fit.size
    e=ref.render_label_evidence(mesh,cam,width=w,height=h)
    if i in (1,3):
        data=ref.EVIDENCE[f"P{i}"]
        scale=np.divide((w,h),data["size"])
        poly=lambda p: ref.polygon(np.asarray(p)*scale,fit.size)
        visible=poly(data["visible"])
        ids=tuple(p.object_id for p in e[0].object_pixels if not p.object_id.startswith(("ground","terrain","grade")))
        sil=ref.mask_from_labels(e,ids)
        metrics[f"P{i}-volume"]=iou(sil&visible,poly(data["silhouette"])&visible)
    if i==2:
        road=next(x for x in mesh if x.object_id=="terrain-street")
        points=np.asarray(road.triangles,dtype=float).reshape(-1,3)
        edge=points[np.isclose(points[:,0],points[:,0].max())]
        a,b=edge[np.argmin(edge[:,1])],edge[np.argmax(edge[:,1])]
        pix=project((a,b),fit.camera,fit.size)
        angle=undirected(pix) if pix is not None else None
        if angle is not None:
            # Previously supported screen fragments, relative only. A strip
            # assumes curb/street direction parallels the current model axis.
            metrics["P2-curb-direction"]=min(wave_distance(angle,t) for t in (-32.3,-23.5))/90
    if i==3:
        for key,prefix in (("P3-rail",("guardrail-",)),("P3-fascia",("timber-deck-fascia",))):
            mask=ref.mask_from_labels(e,prefix)
            if key=="P3-rail" and mask.any():
                y,x=np.nonzero(mask)
                mask=ref.polygon(cv.convexHull(np.float32(np.c_[x,y])).reshape(-1,2),fit.size)
            target=ref.polygon(MASKS[key],fit.size)
            metrics[key]=iou(mask,target)
    if i in (4,5):
        pix=mouth_projection(mesh,fit)
        key=f"P{i}-mouth"
        metrics[key]=iou(ref.polygon(pix,fit.size),ref.polygon(MASKS[key],fit.size)) if pix is not None else None
        # The mouth measurement is the projected nominal rectangle, not a
        # claim that full clearance or light/dark segmentation is known.
    if i in (3,5):
        side0=-38.06 if i==3 else 43.21
        for num,target in ((0,side0),(1,-36.37 if i==5 else None)):
            if target is None:
                continue
            angles=[]
            for sign in (-1,1):
                line=xys(mesh,f"ouvrage-flight-{num}-parapet-{sign}")
                p=project(line,cam,fit.size) if line else None
                ang=undirected(p) if p is not None else None
                if ang is not None:
                    angles.append(wave_distance(ang,target))
            if angles:
                metrics[f"P{i}-flight-{num}"]=float(np.median(angles)/90)
    return e[0],metrics


def candidate_family(source,selection,exam):
    root=source["masonry"].mesh
    options={"reference":root,
             "deck-short":stretch_timber(root,.76),
             "deck-long":stretch_timber(root,1.31),
             "annex-large":stretch_annex(root,1.25),
             "annex-small":stretch_annex(root,.78),
             "grade-level":level_street(root),
             "body-short":tuple(transform_object(o,lambda x,y,z:(x,.90*y,z)) for o in root),
             "garden-linked-low":linked_garden_level(root,-.098),
             "garden-linked-high":linked_garden_level(root,.062)}
    candidates=[q for q in exam["joint"] if q.upper.steps>=3 and
                q.pad_corners_over_modeled_ground==4 and q!=selection]
    if candidates:
        selected=min(candidates,key=lambda q:(-sum(q.profile_collision_free),
                     abs(q.upper.steps-3),q.alteration))
        repaired=list(con._rebuild(source["prior-L"],selected))
        con._lower_masonry(repaired,selected.lower,source["prior-L"].mesh)
        con._pad_support(repaired,selected,source["prior-L"].mesh)
        options["tread-alternative"]=tuple(repaired)
    return options


def comparison_cues(first):
    from brickhouse.relative_architecture import ProportionCue
    cues=[]
    data={
      "P1-volume":("volume principal","silhouette",.92),
      "P3-volume":("volume principal","silhouette",.92),
      "P2-curb-direction":("terrain rue","terrain",.71),
      "P3-rail":("terrasse","position",.78),
      "P3-fascia":("terrasse","depth",.78),
      "P4-mouth":("passage couvert","proportion",.80),
      "P5-mouth":("passage couvert","proportion",.87),
      "P3-flight-0":("escalier","orientation",.92),
      "P5-flight-0":("escalier","orientation",.96),
      "P5-flight-1":("escalier","orientation",.91),
    }
    # Intervals gauge display mismatch, not numerical truth of real building.
    for key in sorted(first):
        comp,fam,sal=data[key]
        for j in range(len(first[key])):
            angle="flight" in key or "direction" in key
            cues.append(ProportionCue(f"{key}#{j}",comp,fam,
                0 if angle else .74,.15 if angle else 1,salience=sal,
                status="proxy", tolerance=.018,frame="frozen_photo_camera_proxy"))
    for key,component,fam in (
      ("terrace-unseen-depth","terrasse","depth"),("riser-count","escalier","count"),
      ("landing-plan-size","escalier","proportion"),("ground-datum","terrain","terrain"),
      ("uncertain-parapet-anchor","escalier","continuity")):
        cues.append(ProportionCue(key,component,fam,status="occluded"))
    return tuple(cues)


def select_display(audits,comparisons):
    # Display candidates by evidence, not by arbitrary total pixel count.
    # No selection alters the original scene. Report if none survives.
    for k in ("garden-linked-low","garden-linked-high","deck-long","deck-short","annex-small","annex-large","tread-alternative"):
        if k not in comparisons:
            continue
        r=comparisons[k]
        gains=set(r["improved"])
        if r["proxy_holds"] or not gains:
            continue
        # A deck or opening improvement must survive both camera proxies.
        names={g.split("#")[0] for g in gains}
        if any(f"{name}#0" in gains and f"{name}#1" in gains for name in names):
            return k
    picked=max(comparisons,key=lambda k:len(comparisons[k]["improved"]),
               default="reference")
    return "reference" if not comparisons.get(picked,{}).get("improved") else picked


def panel(im,frames,path,label,pose, *, private=True):
    w,h=im.size
    # Fit the exact same canvas extent in each cell. Do not pan or recrop each
    # variant independently; this would conceal height and position errors.
    cols=3 if private else 2
    W,H=690,500 if w>h else 860
    board=Image.new("RGB",(W*cols,H),PAPER)
    d=ImageDraw.Draw(board)
    d.text((24,16),f"BOLDÜNGO   ·   {pose.camera.view_id} : proportions sous le même angle",
           font=ImageFont.truetype(FONT,31),fill=INK)
    orig=[("Photo originale",im)] if private else []
    series=orig+[("Référence du cycle",frames[0]),(label,frames[1])]
    for i,(tag,img) in enumerate(series):
        d.text((i*W+24,69),tag,font=ImageFont.truetype(FONT,24),fill=INK)
        tile=ImageOps.contain(img,(W-28,H-155),Image.Resampling.LANCZOS)
        board.paste(tile,(i*W+(W-tile.width)//2,111+(H-145-tile.height)//2))
    d.text((24,H-42),f"Angle approché, repères réservés : {pose.hold_median_px:.1f} px (médiane).",
           font=ImageFont.truetype(FONT,22),fill=INK)
    if path:
        board.save(path,quality=91)
    return board


def run(photos,output):
    from brickhouse.relative_architecture import inspect_proportions, compare_inspections
    output.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="proportions-autonomes-") as tmp:
        sealed=Path(tmp)
        for i in range(1,6):
            name=f"{i:02d}-original.jpg"
            shutil.copyfile(photos/name,sealed/name)
        old._forbid_owner_data(sealed)
        paths=ref.validate_photos(sealed)
        source,selected,exam=con.build_variants(paths)
        families=candidate_family(source,selected,exam)
        poses={i:pose_variants(source["masonry"].mesh,i) for i in range(1,6)}
        # Keep failed first method as historical measurements, not as the
        # primary photo board when the visible envelope contradicts its yaw.
        first_pose=poses[3][0]
        first_metrics=profile(source["masonry"].mesh,first_pose,3)[1]
        poses[3]=eave_pose(source["masonry"].mesh)
        rendered={}
        metrics={}
        for tag,mesh in families.items():
            rendered[tag]={}
            measurements={}
            for i,profiles in poses.items():
                for j,fit in enumerate(profiles):
                    frame,results=profile(mesh,fit,i)
                    if frame.scene_sha256!=scene_sha256(mesh):
                        raise ValueError(f"{tag}: render not from the intended scene")
                    if j==0:
                        rendered[tag][i]=Image.open(BytesIO(frame.image_png)).convert("RGB")
                    for k,v in results.items():
                        measurements.setdefault(k,[]).append(v)
            metrics[tag]=measurements
        cues=comparison_cues(metrics["reference"])
        audits={k:inspect_proportions(cues,{f"{key}#{j}":v for key,rows in val.items()
                                         for j,v in enumerate(rows)}) for k,val in metrics.items()}
        comparisons={k:compare_inspections(audits["reference"],v,tolerance=.012)
                     for k,v in audits.items() if k!="reference"}
        picked=select_display(audits,comparisons)
        # A second comparand changes the method: rebalances the stair, or show
        # the concrete porch alternative even when a photographic gate fails.
        pages=[]
        for i in range(1,6):
            with Image.open(paths[i]) as im:
                native=ImageOps.exif_transpose(im).convert("RGB")
            contender="grade-level" if i==2 else ("tread-alternative" if i in (4,5) and
                "tread-alternative" in families else ("garden-linked-low" if i==3 else picked))
            frames=(rendered["reference"][i],rendered[contender][i])
            pages.append(panel(native,frames,None,LABELS[contender],poses[i][0]))
            if i in (3,5):
                panel(native,frames,output/f"render-only-P{i}.webp",LABELS[contender],poses[i][0],private=False)
        pages[0].save(output/"BOLDUNGO-proportions-photos-et-rendus.pdf",save_all=True,append_images=pages[1:],
                      resolution=150,quality=96)
        # Freeze the candidate state and visible evidence, not source pixels or
        # recovered camera coordinates. Recompute those only on device.
        out={"scene_status":"experimental_not_promoted","owner_sidecars_used":0,
             "display_challenger_not_accepted":picked,
             "camera_audits":{f"P{i}":[{"fit_median_px":v.train_median_px,
                                        "reserved_median_px":v.hold_median_px,"n_fit":v.fit_count,
                                        "n_reserved":v.held_count,"focal_px":v.camera.focal_px}
                                       for v in rows] for i,rows in poses.items()},
             "P3_failed_full_pinhole_photo_comparison":first_metrics,
             "P3_pose_replacement":"Eave-fixed near-side orthographic positions; full end wall visible in failed pinhole.",
             "scoped_ratios":{k:xyz_ratios(v) for k,v in families.items()},
             "metrics":metrics,"frozen_comparisons":comparisons,
             "priority_order":{k:v["ranked_defects"] for k,v in audits.items()},
             "unknowns":audits["reference"]["unresolved"],
             "scene_fingerprints":{k:scene_sha256(v) for k,v in families.items()},
             "frame":"dimensionless façade width and approximate image coordinates; neither validation nor calibration",
             "photo_images_embedded_in_artifact_only":True}
        ref.write_json(output/"relative-results.json",out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,default=ref.PHOTOS)
    parser.add_argument("--output",type=Path,required=True)
    arg=parser.parse_args()
    run(arg.photos,arg.output)


if __name__=="__main__":
    main()
