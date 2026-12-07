"""Reproject frozen manual semantic models on independent public photos."""
from pathlib import Path
import argparse,json,importlib.util,sys
import cv2,numpy as np
from PIL import Image,ImageDraw
from house import draw,envelope,make,topology,write_obj

HERE=Path(__file__).parent
def solve(row,w,h):
    m=np.array(row,float)
    result=[]
    for factor in (.73,.88,1.03,1.18,1.38):  # Fixed common prior, no lens IDs used.
        k=np.array([[w*factor,0,w/2],[0,w*factor,h/2],[0,0,1.]])
        try:
            ok,rv,t=cv2.solvePnP(m[:,:3].copy(),m[:,3:].copy(),k,None,flags=cv2.SOLVEPNP_SQPNP)
        except cv2.error:continue
        if not ok:continue
        vv=cv2.Rodrigues(rv)[0]
        if (m[:,:3]@vv.T+t.ravel())[:,2].min()<=0:continue
        uv=cv2.projectPoints(m[:,:3].copy(),rv,t,k,None)[0][:,0,:]
        err=np.linalg.norm(uv-m[:,3:],axis=1)
        result.append((float(np.sqrt(np.mean(err**2))),k,vv,t.ravel(),factor))
    if not result:raise RuntimeError('No physically valid perspective candidate')
    return min(result,key=lambda x:x[0]),result

def bitmap(polys,size):
    im=Image.new('1',size);d=ImageDraw.Draw(im)
    for pll in polys:d.polygon([tuple(p) for p in pll],fill=1)
    return np.asarray(im)

def iou(a,b):return float((a&b).sum()/(a|b).sum())

def novel(parts):
    v=np.concatenate([p.v for p in parts if p.role!='ground'])
    lo,hi=v.min(0),v.max(0);c=.5*(lo+hi);diag=np.linalg.norm(hi-lo)
    eye=c+diag*np.array([.48,-1.16,.65]);z=(c-eye)/np.linalg.norm(c-eye)
    x=np.cross(z,[0,0,1.]);x/=np.linalg.norm(x);R=np.stack([x,np.cross(z,x),z])
    K=np.array([[615,0,360],[0,615,270],[0,0,1.]])
    return draw(parts,K,R,-R@eye,(720,540))

def compar(scene,args,cfg):
    dest=args.out/scene;dest.mkdir(parents=True,exist_ok=True)
    name=f"{cfg['held']:03d}.jpg"
    file=args.images/cfg['directory']/name
    photo=Image.open(file).convert('RGB').resize(tuple(cfg['canvas']),Image.Resampling.LANCZOS)
    rs=[]
    (e,k,r,t,fac),all_poses=solve(cfg['camera_fit'],*photo.size)
    actual=bitmap(cfg['hold_mask'],photo.size)
    for form in ('baseline','semantic'):
        parts=make(scene,form=='semantic')
        visible=[p for p in parts if not cfg['hold_ids'] or p.id in cfg['hold_ids']]
        masked=envelope(visible,set(cfg['hold_roles']),k,r,t,photo.size)
        poses=[]
        for err,km,rm,tm,f in all_poses:
            q=envelope(visible,set(cfg['hold_roles']),km,rm,tm,photo.size)
            poses.append({'focal_over_width':f,'fit_rms_px':err,'held_iou':iou(actual,q)})
        test=cfg.get('clear_pixels',[])
        clear_count=sum(not bool(masked[y,x]) for x,y in test)
        rs.append({'form':form,'held_iou':iou(actual,masked),'poses':poses,'components':topology(parts),
                   **({'held_clear_pixels_correct':clear_count,'held_clear_pixels_total':len(test)} if test else {})})
        img=draw(parts,k,r,t,photo.size,photo,90,select={p.role for p in parts if p.role!='ground'})
        img.save(dest/(form+'-held.jpg'),quality=92)
        if form=='semantic':
            novel(parts).save(dest/'semantic-novel.jpg',quality=92)
            write_obj(parts,dest/'editable.obj')
    photo.save(dest/'held.jpg',quality=93)
    return {'experiment':cfg['name'],'held_image':name,'capture':cfg['camera_fit'],'roof_or_facade_control':cfg['target'],
            'interpretation_limit':cfg['abstain'],'selected_camera_focal_over_width':fac,'camera_fit_rms_px':e,'comparison':rs}

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('images',type=Path);a.add_argument('out',type=Path)
    a.add_argument('--complete-source',type=Path,default=HERE.parent/'complete-public'/'envelope.py')
    p=a.parse_args();p.out.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('boldungo_complete_public_envelope',p.complete_source)
    shared=importlib.util.module_from_spec(spec);sys.modules[spec.name]=shared
    spec.loader.exec_module(shared)

    C=json.loads((HERE/'trials.json').read_text())
    out={name:compar(name,p,row) for name,row in C.items()}
    for name in C:
        reports=[]
        for part in make(name):
            audit=shared.topology(part.v,[(part.role,f) for f in part.f])
            assert audit['components']==1 and audit['positive_signed_volume']
            assert not any(audit[k] for k in ('border_edges','other_nonmanifold_edges','wrong_orientation_edges'))
            reports.append({'id':part.id,**audit})
        out[name]['shared_envelope_topology_verified_parts']=len(reports)
    path=p.out/'results.json';path.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    for s,record in out.items():print(s,'anchor RMS',round(record['camera_fit_rms_px'],1),
            [(x['form'],round(x['held_iou'],3),sum(x['watertight_component'] for x in x['components']),len(x['components'])) for x in record['comparison']])
if __name__=='__main__':main()
