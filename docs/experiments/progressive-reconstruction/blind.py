"""Five RGB photographs -> progressive exterior hypotheses without a prepared inventory.

Detector boxes and optional local multiview predictions are precomputed from
the five inputs. The apparent frontal elevation is NOT a calibrated camera.
The model is deliberately tentative and preserves unregistered observations.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from math import cos, sin, pi
from pathlib import Path
import sys
from statistics import median

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from brickhouse.vision.building_mass import build_model, write_obj
from brickhouse.vision.progressive_architecture import reconstruct

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'functional-generalization'))
from public_geometry import components, image_array, tracks


def _iou(a,b):
    num=np.prod(np.maximum(0,np.minimum(a[2:],b[2:])-np.maximum(a[:2],b[:2])))
    return float(num/max(1e-8,np.prod(a[2:]-a[:2])+np.prod(b[2:]-b[:2])-num))


def load_sequences(base, extra):
    result=[]
    extra = {r['view']:r for r in extra.get('views', [])}
    for r in base['views']:
        blocks=[]
        for c in r['candidates']+extra.get(r['view'],{}).get('candidates',[]):
            score=float(c['score'])
            if score<.25:
                continue
            b=np.clip(np.array(c['box_xyxy'],float)/[r['width'],r['height'],r['width'],r['height']],0,1)
            if np.min(b[2:]-b[:2])<=.004:
                continue
            blocks.append(dict(role=c['role'],b=b,score=score,confirm=c['agreement']['count']))
        result.append(blocks)
    if len(result)!=5:
        raise ValueError('five complete detector frames required')
    return result


def detect_outline(rgb, witnesses):
    """Report one building region; do not identify a neighbour by position alone."""
    boxes=[x for x in witnesses if x['role']=='building' and x['score']>=.37]
    if not boxes:
        return None
    h,w=rgb.shape[:2]
    return max(boxes,key=lambda x:x['score']+.04*x['confirm'])['b']


def crop_within(a, b):
    return float(np.prod(np.maximum(0,np.minimum(a[2:],b[2:])-np.maximum(a[:2],b[:2])))/np.prod(a[2:]-a[:2]))


def support_slopes(rgb,b):
    """Two competing roof signals: opposed long diagonals near the top envelope."""
    h,w=rgb.shape[:2]
    x,y,a,c=np.int32(b*[w,h,w,h]);c=min(c,y+round((c-y)*.36))
    if min(a-x,c-y)<40:
        return dict(pos=0,neg=0,form=None)
    patch=cv.cvtColor(rgb[y:c,x:a],cv.COLOR_RGB2GRAY)
    lines=cv.createLineSegmentDetector().detect(patch)[0]
    out=[0.,0.]
    if lines is not None:
        for i,j,u,v in lines[:,0,:]:
            if abs(u-i)<.11*(a-x): continue
            angle=np.degrees(np.arctan2(v-j,u-i))%180
            angle=angle if angle<90 else angle-180
            if 14<abs(angle)<57:
                idx=int(angle>0);out[idx]=max(out[idx],float(np.hypot(u-i,v-j)/(a-x)))
    return dict(pos=out[1],neg=out[0],form='gable' if min(out)>.155 else None)


def local_facade(rgb,b,ds):
    h,w=rgb.shape[:2]
    aperture=sorted([d for d in ds if d['role'] in ('window','door') and d['confirm']>=2 and d['score']>=.31
        and crop_within(d['b'],b)>.93 and .00055<np.prod(d['b'][2:]-d['b'][:2])<.11*np.prod(b[2:]-b[:2])],
        key=lambda d:-d['score'])
    kept=[]
    for d in aperture:
        if not any(_iou(d['b'],c['b'])>=.25 for c in kept):
            kept.append(d)
    top=float(b[1]+.31*(b[3]-b[1]))
    # Robustly separate levels from the repeated row centres; turrets/dormers
    # are not allowed to promote an otherwise unsupported extra storey.
    vertical=[]
    for d in sorted(kept,key=lambda c:(c['b'][1]+c['b'][3])):
        r=d['b']; mid=(r[1]+r[3])/2
        if mid<top or d['role']!='window':continue
        row=next((xs for xs in vertical if abs(np.mean(xs)-mid)<.095*(b[3]-b[1])),None)
        if row is None:vertical.append([mid])
        else:row.append(mid)
    levels=[float(np.mean(z)) for z in vertical if len(z)>=2]
    if levels:
        heights=[d['b'][3]-d['b'][1] for d in kept if d['role']=='window']
        top=max(float(b[1]+.18*(b[3]-b[1])),levels[0]-max(.035,.72*float(median(heights))))
    region=np.array([b[0]+.018*(b[2]-b[0]),top,b[2]-.018*(b[2]-b[0]), b[3]])
    stability=len(kept)+min(3,len(levels))*2
    coverage=np.prod(b[2:]-b[:2])
    crop_edges=sum((b[0]<.012,b[1]<.011,b[2]>.988,b[3]>.989))
    whole_scores=[c['score'] for c in ds if c['role']=='building' and _iou(c['b'],b)>.8]
    whole=max(whole_scores,default=0.)
    return dict(region=region, roof=support_slopes(rgb,b), aperture=kept,
                level_rows=levels, stability=stability, coverage=float(coverage), mask=b, crop_edges=crop_edges, whole=whole)


def _plate(id,kind,state,bounds,stage=4):
    x,X,y,Y,z,Z=bounds
    return dict(id=id,role=kind,status=state,stage=stage,
      vertices=[(a,b,c) for c in (z,Z) for (a,b) in ((x,y),(X,y),(X,Y),(x,Y))],
      faces=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])


def _turret(cx,cy,r,z,z2,top):
    ring=[(cx+r*cos((i+.5)*pi/4),cy+r*sin((i+.5)*pi/4)) for i in range(8)]
    return dict(id='turret-candidate',role='tower',status='assumed',stage=4,
      vertices=[(x,y,v) for v in (z,z2) for x,y in ring]+[(cx,cy,top)],
      faces=[tuple(range(7,-1,-1))]+[(i,(i+1)%8,(i+1)%8+8,i+8) for i in range(8)]
          +[(i+8,(i+1)%8+8,16) for i in range(8)])


def _feature(x,i):
    roles=dict(column='support',guardrail='guardrail',porch='porch',steps='steps',
               door='door',window='window')
    return dict(id=f'box-{i+1}',kind=roles.get(x['role'],x['role']),
                region=x['b'].tolist(),state='deduced' if x['confirm']>=2 else 'assumed',
                score_uncalibrated=x['score'])


def synthesize(images, ds, paths, learned=None):
    if learned is None:
        votes=[]
    else:
        cv.setRNGSeed(1208);cv.setNumThreads(1)
        votes=tracks(images,learned['masks'],learned['depth'],learned['k'],learned['rt'],.025)
    groups=components(5,{(t['a'],t['b']) for t in votes if t['passes']})
    group={f'P{i}':f'RGB island {n+1}' for n,g in enumerate(groups) for i in g}
    facades=[local_facade(im,b,d) if (b:=detect_outline(im,d)) is not None else None for im,d in zip(images,ds)]
    if not any(facades):
        raise ValueError('no adequately detected building; abstain')
    rank=[(-999,) if f is None else (f['whole']*24-8*f['crop_edges']+min(5,f['stability'])*.5+3*f['coverage'],f['coverage']) for f in facades]
    primary=max(range(5),key=rank.__getitem__)
    views=[]; matched={}
    major=('tower','porch','steps','dormer','chimney','bay')
    for k,(obs,p) in enumerate(zip(ds,paths)):
        f=facades[k]; view=f'P{k+1}'
        rows=[_feature(x,i) for i,x in enumerate(obs)]
        if f:
            if k==primary:
                for t in ('wall',):
                    rows.append(dict(id='frontal-pilot',kind=t,side='south',rectified=False,
                                     region=f['region'].tolist(),state='deduced'))
                fh,fw=images[k].shape[:2]
                z=(f['region'][3]-f['region'][1])*fh/((f['region'][2]-f['region'][0])*fw)
                rows.append(dict(id='apparent-proportion',kind='proportion',property='height/width',
                    value=[max(.19,float(z*.72)),min(2.8,float(z*1.32))],state='deduced'))
            if f['roof']['form']:
                rows.append(dict(id='roof-opposing-slopes',kind='roof',form='gable',state='deduced'))
            if f['level_rows']:
                rows.append(dict(id='repeated-window-rows',kind='levels',
                                 count=min(4,len(f['level_rows'])),state='deduced'))
            for role in major:
                candidates=[x for x in obs if x['role']==role and crop_within(x['b'],f['mask'])>.55 and
                        np.prod(x['b'][2:]-x['b'][:2])<.70*np.prod(f['mask'][2:]-f['mask'][:2]) and
                        x['score']>=.29]
                if not candidates: continue
                q=max(candidates,key=lambda x:(x['score']+.06*x['confirm']))
                known_role='steps' if role=='steps' else role
                rows.append(dict(id=f'component-{role}',kind=known_role,region=q['b'].tolist(),
                                 state='deduced' if q['confirm']>=2 else 'assumed'))
                matched.setdefault(role,[]).append((k,q))
        views.append(dict(id=view,group=group[view],sha256=hashlib.sha256(p.read_bytes()).hexdigest(),features=rows))
    return dict(views=views), facades,primary,matched,votes,groups


def top_intersection(x,y,meshes, roles):
    """Vertical roof-surface probe, triangulating the simple convex roof faces."""
    peaks=[]
    p=np.asarray([x,y])
    for m in meshes:
        if m["role"] not in roles:
            continue
        v=np.asarray(m["vertices"])
        for f in m["faces"]:
            for i in range(1,len(f)-1):
                a,b,c=v[[f[0],f[i],f[i+1]]]
                basis=np.asarray([b[:2]-a[:2],c[:2]-a[:2]]).T
                if abs(np.linalg.det(basis))<1e-10:continue
                q,r=np.linalg.solve(basis,p-a[:2])
                if min(q,r)>=-1e-8 and q+r<=1+1e-8:
                    peaks.append(float((1-q-r)*a[2]+q*b[2]+r*c[2]))
    return max(peaks,default=None)


def proposals(manifest,facades,primary,matched):
    # First pass constructs whole building alternatives, without any house-specific
    # topology. Detail variation is derived from detector cues on the nominal front.
    skeleton=reconstruct(manifest)['proposals']
    facade=facades[primary]
    L,T,R,B=facade['region']
    dx,dy=R-L,B-T
    def wu(x,w):return (x-L)/dx*w
    def hz(y,h):return (B-y)/dy*h
    def pilot(key):
        return next((q['b'] for k,q in matched.get(key,[]) if k==primary),None)
    tower=pilot('tower'); porch=pilot('porch'); bay=pilot('bay'); chimney=pilot('chimney')
    def witnesses(kind):
        return [f"{v['id']}/{f.get('id', n)}" for v in manifest["views"]
                for n,f in enumerate(v.get("features",()),1)
                if f["kind"]==kind and f.get("state")=="deduced"]
    refined=[]
    for spec in skeleton:
        h,w,d=spec['height'],spec['width'],spec['depth']
        apertures=[]
        for i,o in enumerate(facade['aperture']):
            a,b,c,e=o['b']
            if not (L+.012*dx<a<c<R-.012*dx and T+.007*dy<b<e<=B):continue
            u0,u1=wu(a,w),wu(c,w);z0,z1=hz(e,h),hz(b,h)
            role=o['role']
            apertures.append(dict(id=f'candidate-opening-{i+1}',side='south',u=(u0+u1)/2,
              z=z0,width=u1-u0,height=z1-z0,role=role,status='deduced',
              condition='placed on approximate frontal box, not rectified'))
        spec['openings']=apertures
        parts=[]
        works=[]
        if porch is not None:
            a,b,c,e=porch; xl=max(-.49*w,wu(a,w)-w/2);xr=min(w*.49,wu(c,w)-w/2)
            if xr-xl>.11*w:
                y=-d/2; dep=.15*d
                z=min(.61*h,max(.34*h,hz(b,h)))
                parts.extend((_plate('porch-canopy-candidate','roof','assumed',[xl,xr,y-dep,y,z,z+.034*h]),
                              _plate('porch-platform-candidate','platform','assumed',[xl,xr,y-dep,y,0,.045*h])))
                for i,x in enumerate((xl+(.08*(xr-xl)),xr-.08*(xr-xl))):
                    parts.append(_plate(f'porch-post-{i+1}','support','assumed',[x-.014*w,x+.014*w,y-.94*dep,y-.84*dep,.04*h,z]))
                # The detected roofed approach proposes an assembly; its
                # geometrical void in this model is NOT a photographic fact.
                works.append(dict(id="porch-assembly-hypothesis",kind="porch",stage=4,
                    form="canopy on two provisional posts",status="assumed",
                    orientation=[0,-1,0],evidence=witnesses("porch"),
                    components=[
                      dict(id="canopy",role="canopy",mesh_ids=["porch-canopy-candidate"],occupied="solid"),
                      dict(id="deck",role="platform",mesh_ids=["porch-platform-candidate"],occupied="solid"),
                      *[dict(id=f"post-{i}",role="support",mesh_ids=[f"porch-post-{i}"],occupied="solid") for i in (1,2)],
                      dict(id="walkway",role="clear_space",occupied="unknown",stage=5,
                           zone_bounds=[[float(xl+.11*(xr-xl)),float(xr-.11*(xr-xl))],[y-dep,y],[.046*h,float(z)]])],
                    links=[
                      *[dict(source=f"post-{i}",target="canopy",relation="supports") for i in (1,2)],
                      dict(source="canopy",target="walkway",relation="covers")]))
        if tower is not None:
            a,b,c,e=tower
            cx=min(.40*w,max(-.40*w,wu((a+c)/2,w)-w/2)); r=min(.16*w,max(.085*w,wu(c,w)/2-wu(a,w)/2))
            here=max(h,hz(b,h))
            ztop=max(h+.32*spec['roof']['rise'],here)
            zrent=min(h*.55,max(.14*h,hz(e,h)))
            parts.append(_turret(cx,-d/2+r*.45,r,zrent,ztop,ztop+.19*h))
            works.append(dict(id="turret-assembly-hypothesis",kind="turret",stage=4,
                form="projecting polygonal shaft with cap",status="assumed",evidence=witnesses("tower"),
                components=[
                    dict(id="body-and-cap",role="projecting_shell",mesh_ids=["turret-candidate"],occupied="surface"),
                    dict(id="window-layout",role="opening_group",occupied="unknown",stage=6),
                    dict(id="internal-occupancy",role="tower_interior",occupied="unknown"),
                    dict(id="base-connection",role="support",occupied="unknown")],
                links=[dict(source="body-and-cap",target="window-layout",relation="hosts")]))
        if bay is not None:
            a,b,c,e=bay
            xl,xr=wu(a,w)-w/2,wu(c,w)-w/2;z,Z=hz(e,h),hz(b,h)
            if -w/2<xl<xr<w/2 and .03*h<z<Z<h*.97 and xr-xl<.27*w:
                parts.append(_plate('projecting-bay-candidate','window','assumed',
                            [xl,xr,-d/2-.048*d,-d/2-.0001,z,Z],6))
        if chimney is not None:
            a,b,c,e=chimney
            cx=max(-.46*w,min(.46*w,wu((a+c)/2,w)-w/2))
            W=max(.025*w,min(.09*w,wu(c,w)-wu(a,w)))
            anchor=top_intersection(cx,-.02*d,build_model(spec)['meshes'],{'roof'})
            if anchor is not None:
                # The support fixes only the candidate object; other bounds
                # (notably the main roof) are untouched.
                z=anchor-.020*h
                parts.append(_plate('chimney-candidate','chimney','assumed',
                                    [cx-W/2,cx+W/2,-.08*d,.04*d,z,anchor+.18*h],6))
        spec['components']=parts
        spec['works']=works
        refined.append(spec)
    return refined


def automatic_visual_rows(level,model,memory):
    """Front-elevation image-space diagnostics; never certify an unregistered pose."""
    spec=model['spec']; cid=model['id']
    names={x['id'] for x in model['meshes']}
    features=[f for f in memory['features'] if f['state']=='deduced']
    rows=[]
    def add(verdict, source, **kw):
        rows.append(dict(stage=level,candidate_id=cid,source=source,verdict=verdict,
                         verified=False,**kw))
    if level==1:
        shapes={f['group'] for f in features if f.get('form')=='gable'}
        add("uncertain", "opposed line segments in roof zone; roof topology not uniquely explained",
            distinct_source_groups=len(shapes))
    if level==2:
        expected=[f['count'] for f in features if f.get('kind')=='levels']
        add('supports' if expected and len(spec.get('levels',[]))+1 in expected else 'uncertain',
            'alignment of repeated window centres; not an interior floor measurement',
            apparent_counts=expected)
    if level==3:
        add('uncertain','openings in approximate pilot façade; no proof of full positioning',
            placed=len(model["openings"]),rejected=model["rejected_openings"])
    if level==4:
        towers={f['group'] for f in features if f['kind']=='tower'}
        credible=[f for f in features if f['kind']=='tower' and f.get('score_uncalibrated',0)>.43]
        independent_cues=len({f['group'] for f in credible})
        if 'turret-candidate' in names and towers:
            add('supports','tower proposal recurring in detector; form, size and contact assumed',
                distinct_source_groups=len(towers))
        elif cid=='mass-only-control' and independent_cues>=2:
            # One measured detector-backed property: the elevation has a discrete
            # roof projection. The negative control fails a coarse component-
            # silhouette comparison, not a geometric proof of its exact shape.
            rows.append(dict(stage=4,target_stage=1,candidate_id=cid,
              source='negative control lacks projection evidenced by recurrent high-confidence tower boxes',
              verdict='contradicts',verified=True,source_groups=independent_cues,
              verified_scope='detector-confirmed feature, not geometric registration'))
        else:
            add('uncertain','tower or annex insufficiently corroborated')
    if level==5:
        free={'porch-canopy-candidate','porch-platform-candidate','porch-post-1','porch-post-2'}
        add('supports' if free<=names else 'uncertain','open frame keeps region under canopy unfilled; not proof of hidden depth')
    if level==6:
        add('uncertain','no material or moulding attribution from uncalibrated appearance')
        ch=next((m for m in model['meshes'] if m['id']=='chimney-candidate'),None)
        if ch:
            v=np.asarray(ch['vertices']);centre=(v.max(axis=0)+v.min(axis=0))/2
            top=top_intersection(*centre[:2],model['meshes'],{'roof'})
            if top is not None:
                gap=float(v[:,2].min()-top)
                add('supports' if gap<=1e-8 else 'contradicts',
                    'vertical roof probe under the chimney centre',
                    cavity_in_model_units=max(0.,gap),solid_contact_not_calibrated=True)

    return rows


def infer_detail(paths, checkpoint):
    """Reuse the pinned existing offline detector with a generic extra vocabulary."""
    import importlib.util
    import os
    tool=Path(__file__).resolve().parents[3]/'scripts'/'audit_architectural_objects.py'
    module=importlib.util.spec_from_file_location('offline_architecture_detection',tool)
    audit=importlib.util.module_from_spec(module)
    module.loader.exec_module(audit)
    with (checkpoint/'model.safetensors').open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=audit.WEIGHT_SHA:
            raise ValueError('unrecognized model weights')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    sys.addaudithook(audit.block_network)
    import torch
    from transformers import GroundingDinoForObjectDetection, GroundingDinoProcessor
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    audit.ROLES={"porch":("covered porch","roofed veranda"),"tower":("house turret","round corner tower"),
        "dormer":("dormer","small gabled window on roof"),"chimney":("chimney","roof chimney"),
        "column":("porch column","porch support post"),"steps":("front steps","exterior stairway"),
        "eave":("eaves","roof edge"),"bay":("bay window","projecting bay window")}
    processor=GroundingDinoProcessor.from_pretrained(checkpoint,local_files_only=True,use_fast=False)
    detector=GroundingDinoForObjectDetection.from_pretrained(
        checkpoint,local_files_only=True,use_safetensors=True).eval()
    rows=[]
    for i,path in enumerate(paths,1):
        with Image.open(path) as raw:
            im=ImageOps.exif_transpose(raw).convert('RGB')
        runs={tag+'0':audit.detect(detector,processor,im,j,(480,700),.26) for j,tag in enumerate('AB')}
        rows.append(dict(view=i,width=im.width,height=im.height,candidates=audit.merge_runs(runs)))
    return dict(views=rows,complete=True)


def save_cli(args):
    imgs=[image_array(x) for x in args.images]
    extra=(json.loads(args.extra.read_text()) if args.extra else
           infer_detail(args.images,args.detail_model) if args.detail_model else {})
    ds=load_sequences(json.loads(args.detections.read_text()),extra)
    if args.depth:
        with np.load(args.depth) as z:
            depths={k:z[k] for k in ('masks','depth','k','rt')}
    else:depths=None
    manifest,fs,primary,matched,dchecks,groups=synthesize(imgs,ds,args.images,depths)
    manifest['proposals']=proposals(manifest,fs,primary,matched)
    # Test the flat-pure-envelope starting point only when explicitly requested.
    if args.compare_flat:
        control=deepcopy(next(p for p in manifest['proposals'] if p['roof']['kind']=='flat'))
        control.update(id='mass-only-control',components=[],works=[])
        manifest['proposals'].append(control)
        manifest['baseline_id']=control['id']
    result=reconstruct(manifest,review=automatic_visual_rows)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
    diag=dict(primary=f'P{primary+1}',metric_registration=False,groups=groups,
              accepted_pairs=[t for t in dchecks if t['passes']],
              rgb_checks=dchecks, aperture_counts=[len(f['aperture']) if f else 0 for f in fs],
              apparent_rows=[len(f['level_rows']) if f else None for f in fs],
              component_views={k:[i+1 for i,_ in os] for k,os in matched.items()})
    result['input_diagnostics']=diag
    (args.output/'reconstruction.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    for stage in result['stages']:
        dest=args.output/f"phase-{stage['level']}"
        dest.mkdir(exist_ok=True)
        for suffix in ('.json','.obj'):
            path=dest/f"model{suffix}"
            if suffix=='.json':
                path.write_text(json.dumps(stage['model'],indent=2,ensure_ascii=False)+'\n')
            else:write_obj(stage['model'],path)
    if result["questions"]:
        option_ids={x["id"] for q in result["questions"] for x in q["options"]}
        for spec in manifest["proposals"]:
            if spec["id"] not in option_ids:
                continue
            variant=reconstruct({**manifest,"proposals":[spec],"baseline_id":spec["id"]})
            model=variant["stages"][-1]["model"]
            dest=args.output/"alternatives"/spec["id"]
            dest.mkdir(parents=True,exist_ok=True)
            (dest/"model.json").write_text(json.dumps(model,indent=2,ensure_ascii=False)+"\n")
            write_obj(model,dest/"model.obj")
    print(json.dumps({**diag,'state':result['state'],'events':result['events'],
      'active':result['active_candidate'],'final_meshes':len(result['stages'][-1]['model']['meshes']),
      'questions':result['questions'],'scale':result['scale']},ensure_ascii=False,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--detections',type=Path,required=True)
    detail=p.add_mutually_exclusive_group()
    detail.add_argument('--extra',type=Path)
    detail.add_argument('--detail-model',type=Path,help='Pinned offline GroundingDINO directory')
    p.add_argument('--depth',type=Path)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--compare-flat',action='store_true',help='Start at the deliberately weaker mass-only control')
    p.add_argument('images',nargs=5,type=Path)
    save_cli(p.parse_args())


if __name__=='__main__':
    main()
