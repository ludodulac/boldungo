"""Audit and render finite surfaces from independently reconstructed local view groups."""
from __future__ import annotations

import argparse
from io import BytesIO
from itertools import combinations
from pathlib import Path
import json
import subprocess

import cv2 as cv
import numpy as np
from PIL import Image,ImageDraw,ImageFont

from brickhouse.render_inspection import Camera, MeshObject, render_views
from brickhouse.vision.hybrid_registration import challenge_similarity
from brickhouse.vision.hybrid_planar_link import plane_coordinates, single_plane_link
from brickhouse.vision.hybrid_plane_assembly import assemble_patches
from brickhouse.vision.hybrid_subject import estimate_subject
from brickhouse.vision.hybrid_surfaces import extract_surfaces
from scripts.benchmark_hybrid_groups import (
    native_image, project, read_private_mast, read_run, transfer, world_points,
)


def raster_classes(frame, proposal):
    """Map all four coarse visibility classes into the model raster."""
    l,t,r,b=frame.letterbox
    x,y,x1,y1=frame.crop
    native=np.zeros(proposal.subject_mask.shape,dtype=np.uint8)
    native[proposal.context_mask]=1
    native[proposal.ground_context_mask]=2
    native[proposal.subject_mask]=3
    return cv.resize(native[y:y1,x:x1],(r-l,b-t),interpolation=cv.INTER_NEAREST_EXACT)


def pixel_points(a, i, q):
    ix=np.round(q).astype(int)
    z=a["depth"][i,ix[:,1],ix[:,0]]
    return world_points(q,z,a["k"][i],a["rt"][i]),z


def checked_points(a,frames,proposals, *, stride=4):
    """Keep two-view-consistent depth and context; don't fill missing backs."""
    arrays=[[],[],[],[]]
    counts=[]
    for i,frame in enumerate(frames):
        classes=raster_classes(frame,proposals[int(a["views"][i])])
        l,t,r,b=frame.letterbox
        uu,vv=np.meshgrid(np.arange(l+2,r-2,stride),np.arange(t+2,b-2,stride))
        q=np.c_[uu.ravel(),vv.ravel()]
        labels=classes[q[:,1]-t,q[:,0]-l]
        xyz,z=pixel_points(a,i,q)
        conf=a["confidence"][i,q[:,1],q[:,0]]
        base=(labels!=0)&(z>0)&np.isfinite(xyz).all(axis=1)&(conf>=max(1.,np.quantile(conf,.20)))
        consistent=np.zeros(len(q),dtype=bool)
        for j,g in enumerate(frames):
            if i==j:
                continue
            qp,zp,good=project(xyz,a["k"][j],a["rt"][j])
            ix=np.flatnonzero(base&good&g.contains(qp,margin=2))
            if not len(ix):
                continue
            uu2,vv2=np.round(qp[ix]).astype(int).T
            other_z=a["depth"][j,vv2,uu2]
            # Inlier must survive reprojected depth (not just both positive).
            with np.errstate(divide="ignore",invalid="ignore"):
                diff=np.abs(other_z-zp[ix])/np.maximum(other_z,zp[ix])
            passing=(other_z>0)&(diff<=.08)
            if np.any(passing):
                gi=ix[passing]
                target_classes=raster_classes(g,proposals[int(a["views"][j])])
                tl,tt,_,_=g.letterbox
                target_labels=target_classes[vv2[passing]-tt,uu2[passing]-tl]
                # Subject seen as context is tolerated only for the context
                # bank; it cannot anchor a building surface.
                consistent[gi]|=((labels[gi]==3)==(target_labels==3))&(target_labels>0)
        use=base&consistent
        wh=np.array(frame.native_wh)
        uv=np.clip((frame.pixel_to_native(q[use])+.5)/wh,0.,1.)
        for acc,v in zip(arrays,(xyz[use],uv,labels[use],np.full(use.sum(),int(a["views"][i])+1))):
            acc.append(v)
        counts.append({"view":int(a["views"][i])+1,"positive_and_in_frame":int(base.sum()),
                       "two_view_consistent":int(use.sum()),
                       "building":int(np.sum(use&(labels==3))),"ground_context":int(np.sum(use&(labels==2))),
                       "other_context":int(np.sum(use&(labels==1)))})
    return tuple(np.concatenate(a,axis=0) for a in arrays),counts


def link_samples(left,lframes,right,rframes,proposals):
    """Sample fixed disjoint image cells in both geometry models, not scene priors."""
    links={}
    coverage={}
    for view in sorted(set(left["views"])&set(right["views"])):
        i,j=(list(s["views"]).index(view) for s in (left,right))
        f,g=lframes[i],rframes[j]
        w,h=f.native_wh
        x,y=np.meshgrid(np.linspace(.04,.96,27),np.linspace(.04,.96,35))
        native=np.c_[x.ravel()*w,y.ravel()*h]
        pi,pj=f.native_to_pixel(native),g.native_to_pixel(native)
        mask=proposals[int(view)].subject_mask
        up=np.round(native).astype(int)
        use=mask[up[:,1],up[:,0]]&f.contains(pi,margin=2)&g.contains(pj,margin=2)
        pts_a,z_a=pixel_points(left,i,pi[use])
        pts_b,z_b=pixel_points(right,j,pj[use])
        ok=(z_a>0)&(z_b>0)
        links[f"P{view+1}"]=(pts_a[ok],pts_b[ok])
        coverage[f"P{view+1}"]=int(np.sum(ok))
    return links,coverage


def visual_up(a):
    ups=-a["rt"][:,1,:3]
    mean=ups.mean(axis=0)
    if np.linalg.norm(mean)<1.e-6:
        return None,None
    mean/=np.linalg.norm(mean)
    divergence=float(np.degrees(np.arccos(np.clip(ups@mean,-1,1))).max())
    return (mean if divergence<18 else None), divergence


PALETTE={"wall_candidate":(130,152,159),"ground_candidate":(166,153,117),
         "elevated_plane_candidate":(193,145,100),"sloped_plane_candidate":(154,142,163),
         "upright_plane_unclassified":(200,179,128),"other":(182,185,173)}


def plane_display_reference(report, up, a):
    """Fixed plotting frame derived from one witness, not physical scale."""
    u=np.array(up if up is not None else -a["rt"][0,1,:3])
    x=a["rt"][0,0,:3]
    x=x-x.dot(u)*u
    x/=np.linalg.norm(x)
    y=np.cross(u,x)
    axes=np.stack((x,y,u),axis=1)
    all_points=np.concatenate([np.asarray(s["vertices"])@axes for s in report["surfaces"]])
    lo,hi=np.quantile(all_points,[.05,.95],axis=0)
    return axes,(lo+hi)/2,float(max(hi-lo))


def plane_mesh(report, up, a, *, display_reference=None):
    """Render a bank in camera-level axes, with shared cameras if requested."""
    axes,anchor,span=display_reference if display_reference is not None else plane_display_reference(report,up,a)
    meshes=[]
    for s in report["surfaces"]:
        rgb=PALETTE.get(s["role"],PALETTE["other"])
        if s["status"]!="supported_relative_plane":
            rgb=tuple((v+230)//2 for v in rgb)
        p=(np.asarray(s["vertices"])@axes-anchor)/span
        tris=tuple(tuple(tuple(v) for v in (p[0],p[n],p[n+1])) for n in range(1,len(p)-1))
        meshes.append(MeshObject(s["id"],tris,rgb))
    studio=(Camera("local-face",(.05,-2.25,.78),(0.,0.,0.),1.8,focal_px=820),
            Camera("local-corner",(1.6,-1.7,.98),(0.,0.,0.),1.8,focal_px=880))
    return tuple(meshes),studio


def sanitized_surface(report):
    """No private pixel points, source poses, scene positions or camera bearings in Git."""
    return dict(metric_validated=False,input_points=report["input_points"],
                up_hint_scope="camera-up proxy only; not gravity or an elevation datum",
                surfaces=[{k:v for k,v in row.items()
                           if k not in {"normal","offset","center","vertices","fit_median_distance","reserve_median_inlier_distance"}}
                          |{"polygon_vertices":len(row["vertices"])} for row in report["surfaces"]],
                relations=[{k:v for k,v in row.items() if k not in {"sampled_boundary_gap"}}
                           for row in report["relations"]],
                unknown=report["unknown"])


def layout_preview(records, path, *, shared_frame=False):
    if not records:
        return
    width=max(1600,800*len(records))
    tile=width//len(records)
    canvas=Image.new("RGB",(width,1300),"#eef1f4")
    draw=ImageDraw.Draw(canvas)
    l=ImageFont.truetype("DejaVuSans.ttf",34)
    s=ImageFont.truetype("DejaVuSans.ttf",23)
    draw.text((30,20),"BOLDÜNGO : surfaces 3D locales, sans fermeture inventée",fill="#243241",font=l)
    note = ("Même repère local, mêmes caméras. Les couleurs décrivent des rôles architecturaux possibles."
            if shared_frame else
            "Les fragments sont dans des repères locaux différents. Les couleurs décrivent des rôles possibles.")
    draw.text((30,78),note,fill="#243241",font=s)
    for i,(tag,mesh,cameras) in enumerate(records):
        draw.text((25+i*tile,135),tag,fill="#243241",font=s)
        for j,frame in enumerate(render_views(mesh,cameras,width=tile-36,height=520)):
            canvas.paste(Image.open(BytesIO(frame.image_png)).convert("RGB"),(18+i*tile,180+j*550))
    canvas.save(path,quality=86)


def poly_overlays(rgb,a,frames,report,out,tag):
    for i,f in enumerate(frames):
        photo=rgb[int(a["views"][i])]
        target=Image.fromarray(photo).convert("RGBA")
        layer=Image.new("RGBA",target.size,(0,0,0,0))
        draw=ImageDraw.Draw(layer)
        for row in sorted(report["surfaces"],key=lambda r:r["role"]=="wall_candidate"):
            pts=np.asarray(row["vertices"],float)
            q,_,visible=project(pts,a["k"][i],a["rt"][i])
            if not visible.all() or not f.contains(q,margin=0).any():
                continue
            q=f.pixel_to_native(q)
            rgb_color=PALETTE.get(row["role"],PALETTE["other"])
            key=list(map(tuple,q))
            draw.polygon(key,fill=(*rgb_color,56),outline=(*rgb_color,232),width=4)
        composite=Image.alpha_composite(target,layer).convert("RGB")
        composite.thumbnail((1024,1024),Image.Resampling.LANCZOS)
        composite.save(out/f"{tag}-P{int(a['views'][i])+1}-overlay.webp",quality=89)


def cross_view_plane_links(a,frames,report,mast,rgb,args,tag):
    """Challenge P3 separately per P4/P5 surface; not a whole-scene warp."""
    views=a["views"].tolist()
    if views!=[3,4] or any(pair not in mast for pair in ((2,3),(2,4))):
        return []
    p3w,p3h=rgb[2].shape[1::-1]
    tap=[]
    for j,key in enumerate(((2,3),(2,4))):
        m=mast[key]
        x=(m[:,:2]+.5)/[p3w,p3h]
        pix=frames[j].native_to_pixel(m[:,2:])
        seen=frames[j].contains(pix,margin=2)
        q=pix[seen]
        xyz,z=pixel_points(a,j,q)
        tap.append((x[seen][z>0],xyz[z>0]))
    summaries=[]
    for surface in report["surfaces"]:
        if surface["region"]!="subject" or surface["status"]!="supported_relative_plane":
            continue
        origin,basis,normal,poly=plane_coordinates(surface["vertices"],surface["normal"])
        tracks={}
        for j,(xy,pts) in enumerate(tap):
            centered=pts-origin
            flat=centered@basis
            inside=np.array([cv.pointPolygonTest(poly.astype(np.float32),tuple(p),True)>=-.01*report["local_span_units"]
                             for p in flat],dtype=bool)
            on=inside&(np.abs(centered@normal)<=report["tolerance_local_units"])
            tracks[f"P{4+j}"]=(xy[on],flat[on])
        tests=[]
        passed=[]
        for first,second in (("P4","P5"),("P5","P4")):
            checked,H=single_plane_link(tracks,poly,fit_view=first,hold_view=second)
            tests.append(checked)
            if H is not None:
                passed.append(H)
        row={"surface_id":surface["id"],"possible_role":surface["role"],"P3_links":[len(v[0]) for v in tracks.values()],
             "checks":tests,"status":"provisional_single_plane_only" if len(passed)==2 else "not_safe_to_link",
             "whole_scene_or_other_surfaces_transferred":False}
        summaries.append(row)
        if len(passed)==2:
            # Show only the overlap supported by both maps. Suppress spans
            # extending beyond the P3 field and never extrapolate a hidden wall.
            qs=[cv.perspectiveTransform(poly[None],np.linalg.inv(H))[0] for H in passed]
            if any(not np.isfinite(q).all() or np.any((q<-.06)|(q>1.06)) for q in qs):
                row["status"]="not_safe_to_link"
                row["extrapolation_guard_triggered"]=True
                continue
            if float(np.median(np.linalg.norm(qs[0]-qs[1],axis=1)))>.08:
                row["status"]="not_safe_to_link"
                row["two_maps_disagree_at_outline"]=True
                continue
            img=Image.fromarray(rgb[2]).convert("RGBA")
            layer=Image.new("RGBA",img.size,(0,0,0,0))
            draw=ImageDraw.Draw(layer)
            draw.polygon([tuple(p) for p in qs[0]*[p3w,p3h]],fill=(41,190,154,62),outline=(19,150,108,255),width=4)
            img=Image.alpha_composite(img,layer).convert("RGB")
            img.thumbnail((1300,1300),Image.Resampling.LANCZOS)
            img.save(args.out/f"{tag}-{surface['id']}-P3-plane-link.webp",quality=88)
    return summaries


def first_patch_depth(mesh, a, i, uv):
    """Intersect camera lines with finite convex planes; no unbounded fill."""
    rt=a["rt"][i]
    origin=-rt[:,:3].T@rt[:,3]
    rays=np.c_[uv,np.ones(len(uv))]@np.linalg.inv(a["k"][i]).T@rt[:,:3]
    depths=np.full(len(uv),np.inf)
    for s in mesh["surfaces"]:
        if s["region"]!="subject":
            continue
        base,basis,normal,poly=plane_coordinates(s["vertices"],s["normal"])
        d=rays@normal
        with np.errstate(divide="ignore",invalid="ignore"):
            dist=((base-origin)@normal)/d
        ids=np.flatnonzero(np.isfinite(dist)&(dist>0)&(dist<depths))
        if not len(ids):
            continue
        xy=((origin+rays[ids]*dist[ids,None])-base)@basis
        inside=np.array([cv.pointPolygonTest(poly.astype(np.float32),tuple(x),False)>=0 for x in xy],bool)
        ids=ids[inside]
        depths[ids]=dist[ids]
    return depths


def challenge_patch_reprojection(a,frames,base,compound,mast):
    """Compare shape representation on the same independent MASt3R test rays."""
    rows={}
    views=a["views"].tolist()
    for pair,matches in mast.items():
        if not set(pair)<=set(views):
            continue
        checks=[]
        for invert in (False,True):
            source,target=pair[::-1] if invert else pair
            i,j=views.index(source),views.index(target)
            x,y=(matches[:,2:],matches[:,:2]) if invert else (matches[:,:2],matches[:,2:])
            lo=frames[i].native_to_pixel(x)
            support=frames[i].contains(lo)
            xy=lo[support]
            first=first_patch_depth(base,a,i,xy)
            hybrid=first_patch_depth(compound,a,i,xy)
            common=np.isfinite(first)&np.isfinite(hybrid)
            challenge={"target":f"P{target+1}","tested":len(xy),
                       "primary_covered":int(np.isfinite(first).sum()),
                       "hybrid_covered":int(np.isfinite(hybrid).sum()),
                       "compared":int(common.sum())}
            for label,z in (("primary",first),("hybrid",hybrid)):
                xyz=world_points(xy[common],z[common],a["k"][i],a["rt"][i])
                q,_,valid=project(xyz,a["k"][j],a["rt"][j])
                err=np.linalg.norm(frames[j].pixel_to_native(q)-y[support][common],axis=1)
                err=100*err/max(frames[j].native_wh)
                values=err[valid&np.isfinite(err)]
                challenge[label+"_median_percent_native_long_edge"]=(float(np.median(values)) if len(values) else None)
            checks.append(challenge)
        rows[f"P{pair[0]+1}-P{pair[1]+1}"]=checks
    return rows


def method_inquiries(report):
    decisions={}
    surfaces=report["surfaces"]
    for role,detail in {
        "murs et angles":"verified oriented plane support does not name a particular facade",
        "terrain":"separate context planes; road level must not be extrapolated to garden",
        "palier et platelage":"near-horizontal elevated plane alone cannot distinguish deck, landing, another surface",
        "marches et parapets":"do not infer count, orientation or guard dimensions from a convex hull",
        "ouvertures et supports":"occlusion is not a closed wall or proof of a structural support",
    }.items():
        decisions[role]={"status":"provisional","reason":detail,
                         "observed_surface_groups":len(surfaces)}
    return decisions


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos",type=Path,required=True)
    parser.add_argument("--run",type=Path,action="append",required=True)
    parser.add_argument("--labels",type=Path)
    parser.add_argument("--mast-local-npz",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if subprocess.run(["git","-C",str(args.out),"rev-parse","--is-inside-work-tree"],
                      capture_output=True,text=True).stdout.strip()=="true":
        parser.error("Use a scratch directory outside Git for private overlays")
    rgb=[native_image(p) for p in sorted(args.photos.glob("0[1-5]-original.jpg"))]
    if len(rgb)!=5:
        raise ValueError("Expected five ordered photos")
    proposals=[estimate_subject(im,**({"semantic_labels":np.load(args.labels/f"house-p{i+1}-labels.npy",
                   allow_pickle=False)} if args.labels else {})) for i,im in enumerate(rgb)]
    records=[]
    run_data=[]
    rows={}
    mast=read_private_mast(args.mast_local_npz)
    for path in args.run:
        print("Extract",path.stem,flush=True)
        a,f=read_run(path)
        fields,counts=checked_points(a,f,proposals)
        cloud,uv,classes,viewid=fields
        up,tilt=visual_up(a)
        # Never fit foreground walls with sky or surrounding context points.
        bank=extract_surfaces(cloud,uv=uv,up=up,subject_mask=classes==3,view_ids=viewid,max_planes=8)
        row=rows[path.stem]={"depth_consistency":counts,"up_proxy_radial_spread_deg":tilt,
                             "planes":sanitized_surface(bank),"architectural_inquiries":method_inquiries(bank),
                             "single_plane_links_to_P3":cross_view_plane_links(a,f,bank,mast,rgb,args,path.stem)}
        if bank["surfaces"]:
            poly_overlays(rgb,a,f,bank,args.out,path.stem)
            records.append((path.stem,*plane_mesh(bank,up,a)))
        run_data.append((path.stem,a,f,bank))
    joins={}
    for (n,a,f,ba),(m,b,g,bb) in combinations(run_data,2):
        links,support=link_samples(a,f,b,g,proposals)
        evidence,transform=challenge_similarity(links)
        evidence["shared_building_samples"]=support
        # An admissible join transfers localized surfaces only. It does not
        # assign physical dimensions or identify a component.
        active=set(a["views"])|set(b["views"])
        evidence["photo_views_supported_for_join"]=[f"P{i+1}" for i in sorted(active)]
        evidence["independent_third_view_feature_checks"]={}
        for pair,matches in mast.items():
            parent=next(((cfg,ff) for cfg,ff in ((b,g),(a,f)) if set(pair)<=set(cfg["views"])),None)
            if parent is None:
                continue
            cfg,ff=parent
            i,j=(list(cfg["views"]).index(v) for v in pair)
            hits,err=transfer(cfg,ff,i,j,matches)
            finite=err[np.isfinite(err)]
            evidence["independent_third_view_feature_checks"][f"P{pair[0]+1}-P{pair[1]+1}"]={
                "matches":len(matches),"retained":len(hits),"within_1pct":int(np.sum(err<=1)),
                "median_relative_native_error":float(np.median(finite)) if len(finite) else None}
        evidence["architecture_scene_promoted"]=False
        # The primary view-group solution already contains the more oblique
        # reference. Registered pair patches may supplement it, but only
        # after both independent-view alignment checks remain acceptable.
        if transform is not None and len(b["views"])>len(a["views"]):
            extra_checks=[row for key,row in evidence["independent_third_view_feature_checks"].items()
                          if key.startswith("P3-") and row["median_relative_native_error"] is not None]
            if len(extra_checks)>=2 and all(r["retained"]>=16 and r["median_relative_native_error"]<=3 for r in extra_checks):
                compound=assemble_patches(bb,ba,transform,primary_id=m,secondary_id=n)
                checks=challenge_patch_reprojection(b,g,bb,compound,mast)
                # Coverage-only gains may not compensate degraded controls
                # on shared rays. Keep the staged representation if not safe.
                directional=[r for group in checks.values() for r in group
                             if r["compared"]>=12 and r["primary_median_percent_native_long_edge"] is not None
                             and r["hybrid_median_percent_native_long_edge"] is not None]
                loss=max((r["hybrid_median_percent_native_long_edge"]-r["primary_median_percent_native_long_edge"]
                          for r in directional),default=None)
                gain=sum(r["hybrid_covered"]-r["primary_covered"] for r in directional)
                safe=loss is not None and loss<=.05 and gain>0
                evidence["assembly"]={"patches":len(compound["surfaces"]),"canonical_scene_replaced":False,
                                      "status":"provisional_surface_gain" if safe else "keep_as_challenged_variant",
                                      "maximum_median_regression_percentage_points":loss,
                                      "aggregate_ray_coverage_gain":gain,
                                      "decisions":compound["assembly_decisions"],"matched_frontage_checks":checks}
                if compound["surfaces"]:
                    up,_=visual_up(b)
                    display_ref=plane_display_reference(bb,up,b)
                    layout_preview([("Groupe P3/P4/P5",*plane_mesh(bb,up,b,display_reference=display_ref)),
                                    ("Assemblage testé, non promu" if not safe else "Assemblage provisoire",
                                     *plane_mesh(compound,up,b,display_reference=display_ref))],
                                   args.out/"surfaces-assembled.webp",shared_frame=True)
                    poly_overlays(rgb,b,g,compound,args.out,"hybride-local")

        # Keep conflicting branches even if one robust relative transform fits.
        joins[n+" / "+m]=evidence
    result={"method":"multiview depth intersection, context bank, robust patches and view-disjoint comparison",
            "metric_validated":False,"owner_dimensions_used":0,"canonical_or_lego_changed":False,
            "runs":rows,"pairwise_joins":joins}
    (args.out/"surfaces-aggregate.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    layout_preview(records,args.out/"surfaces-local.webp")


if __name__=="__main__":
    main()
