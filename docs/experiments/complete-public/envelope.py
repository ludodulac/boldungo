"""Close a public semantic facade into explicitly provisional solids (no private inputs)."""
from dataclasses import dataclass
from collections import Counter, defaultdict
from pathlib import Path
import argparse, json, sqlite3, sys
import numpy as np
from PIL import Image,ImageDraw

ROOT=Path(__file__).parent

@dataclass(frozen=True)
class Opening:
    x0:float
    x1:float
    z0:float
    z1:float
    role:str

def mesh(width,depth,height,openings,roof):
    """Outward normals, connected watertight exterior; glazing removes as insert."""
    vertices=[]; keys={}; faces=[]
    def f(role,*points):
        ix=[]
        for p in points:
            key=tuple(round(float(a),9) for a in p)
            if key not in keys:
                keys[key]=len(vertices);vertices.append(key)
            ix.append(keys[key])
        if len(set(ix))>=3:faces.append((role,tuple(ix)))
    d=depth; h=height; w=width
    xs=sorted({0.,w, *(x for q in openings for x in (q.x0,q.x1))})
    zs=sorted({0.,h, *(z for q in openings for z in (q.z0,q.z1))})
    recess=.045*h
    def cell_hit(a,b,c,e):
        return next((i for i,q in enumerate(openings) if q.x0<=a<b<=q.x1 and q.z0<=c<e<=q.z1),None)
    for a,b in zip(xs,xs[1:]):
        for c,e in zip(zs,zs[1:]):
            n=cell_hit(a,b,c,e)
            if n is None:
                f('wall_front',(a,0,c),(b,0,c),(b,0,e),(a,0,e))
            else:
                q=openings[n]
                f(f'{q.role}_{n+1:02}',(a,recess,c),(b,recess,c),(b,recess,e),(a,recess,e))
                if a==q.x0:f('wall_front',(a,0,c),(a,recess,c),(a,recess,e),(a,0,e))
                if b==q.x1:f('wall_front',(b,0,c),(b,0,e),(b,recess,e),(b,recess,c))
                if c==q.z0:f('wall_front',(a,0,c),(b,0,c),(b,recess,c),(a,recess,c))
                if e==q.z1:f('wall_front',(a,0,e),(a,recess,e),(b,recess,e),(b,0,e))
            f('wall_back_assumed',(b,d,c),(a,d,c),(a,d,e),(b,d,e))
        f('base_assumed',(a,d,0),(b,d,0),(b,0,0),(a,0,0))
    for c,e in zip(zs,zs[1:]):
        f('wall_left_assumed',(0,d,c),(0,0,c),(0,0,e),(0,d,e))
        f('wall_right_assumed',(w,0,c),(w,d,c),(w,d,e),(w,0,e))
    if roof[0]=='flat':
        for a,b in zip(xs,xs[1:]):
            f('flat_roof_deduced',(a,0,h),(b,0,h),(b,d,h),(a,d,h))
    elif roof[0]=='hip_step':
        rise=max(.06*h,float(roof[1])); zz=h+.68*rise; top=h+rise
        def coord(x,a,b,z,side):
            return a+(b-a)*x/w,side,z
        i1,i2=.115*w,.19*w; j1,j2=.22*d,.30*d
        for a,b in zip(xs,xs[1:]):
            lowf=(coord(a,0,w,h,0),coord(b,0,w,h,0))
            lowb=(coord(a,0,w,h,d),coord(b,0,w,h,d))
            midf=(coord(a,i1,w-i1,zz,j1),coord(b,i1,w-i1,zz,j1))
            midb=(coord(a,i1,w-i1,zz,d-j1),coord(b,i1,w-i1,zz,d-j1))
            highf=(coord(a,i2,w-i2,top,j2),coord(b,i2,w-i2,top,j2))
            highb=(coord(a,i2,w-i2,top,d-j2),coord(b,i2,w-i2,top,d-j2))
            f('hip_lower_front',*lowf,midf[1],midf[0])
            f('hip_lower_back_assumed',*midb,lowb[1],lowb[0])
            f('raised_cap_front',*midf,highf[1],highf[0])
            f('raised_cap_back_assumed',*highb,midb[1],midb[0])
            f('raised_cap_top_assumed',*highf,highb[1],highb[0])
        f('hip_lower_left',(0,d,h),(0,0,h),(i1,j1,zz),(i1,d-j1,zz))
        f('hip_lower_right_assumed',(w,0,h),(w,d,h),(w-i1,d-j1,zz),(w-i1,j1,zz))
        f('raised_cap_left',(i1,d-j1,zz),(i1,j1,zz),(i2,j2,top),(i2,d-j2,top))
        f('raised_cap_right_assumed',(w-i1,j1,zz),(w-i1,d-j1,zz),(w-i2,d-j2,top),(w-i2,j2,top))
    else: raise ValueError(roof[0])
    return np.array(vertices),faces

def topology(verts,faces):
    edges=Counter(); orient=Counter(); adj=defaultdict(set); volume=0.
    for _,q in faces:
        for i,j in zip(q,(*q[1:],q[0])):
            edges[tuple(sorted((i,j)))]+=1
            orient[(i,j)]+=1
            adj[i].add(j);adj[j].add(i)
        a=verts[q[0]]
        for j,k in zip(q[1:],q[2:]):
            volume+=float(a@np.cross(verts[j],verts[k]))/6.
    pending=set(adj); components=0
    while pending:
        components+=1;todo=[pending.pop()]
        while todo:
            for n in adj[todo.pop()]&pending:
                pending.remove(n);todo.append(n)
    return {'vertices':len(verts),'faces':len(faces),'border_edges':sum(x==1 for x in edges.values()),
            'other_nonmanifold_edges':sum(x>2 for x in edges.values()),
            'wrong_orientation_edges':sum(orient[i,j]!=orient[j,i] for i,j in edges),
            'components':components,'euler':len(verts)-len(edges)+len(faces),
            'positive_signed_volume':bool(volume>0)}

def write_obj(path,vertices,faces):
    palette={'wall_front':(.76,.80,.80),'flat_roof_deduced':(.45,.55,.63),'base_assumed':(.45,.40,.4)}
    with path.open('w') as f:
        f.write('# Closed public hypothesis. Non-observed areas and depths explicitly assumed.\nmtllib materials.mtl\n')
        for v in vertices:f.write('v %.8g %.8g %.8g\n'%tuple(v))
        for role in sorted({a for a,_ in faces}):
            f.write(f'o {role}\nusemtl {role}\n')
            for n,q in faces:
                if n==role:f.write('f '+' '.join(str(i+1) for i in q)+'\n')
    with path.with_name('materials.mtl').open('w') as f:
        for role in sorted({a for a,_ in faces}):
            color=palette.get(role,(.23,.43,.55) if role.startswith(('window','door')) else (.68,.51,.36) if role.startswith(('hip','raised')) else (.59,.57,.53))
            f.write(f'newmtl {role}\nKd {color[0]} {color[1]} {color[2]}\n\n')

def plane(obj):
    xyz=np.asarray(obj['fits_vertices'])
    m=xyz.mean(0)
    n=np.linalg.svd(xyz-m,full_matrices=False)[2][-1]
    return n,m

def ray(im,p,K,canvas):
    c=im.projection_center()
    R=im.cam_from_world().rotation.matrix()
    sz=np.array([2*K[0,2],2*K[1,2]])
    return c, R.T @ np.linalg.inv(K) @ np.r_[np.array(p)*sz/canvas,1.]

def intersects(ray,n,m):
    c,r=ray
    den=r@n
    if abs(den)<1e-8:raise ValueError('Photo ray parallel to wall')
    s=(m-c)@n/den
    if s<=0:raise ValueError('Intersection behind camera')
    return c+s*r

def ray_pair(a,b):
    ca,va=a;cb,vb=b
    t=np.linalg.lstsq(np.c_[va,-vb],cb-ca,rcond=None)[0]
    aa=ca+t[0]*va;bb=cb+t[1]*vb
    return .5*(aa+bb),np.linalg.norm(aa-bb)

def geometry(record,rc,K,anno):
    wall=max((v for v in record['objects'] if v['role']=='wall_candidate'),key=lambda v:v['support'])
    ground=next(v for v in record['objects'] if v['role']=='ground_candidate')
    n,a=plane(wall);up,g=plane(ground)
    up*=np.sign((np.median([i.projection_center() for i in rc.images.values()],0)-g)@up)
    n-= (n@up)*up;n/=np.linalg.norm(n)
    images={i.name:i for i in rc.images.values()}
    cam=images[anno['train_photo']]
    r=lambda p,img=cam:ray(img,p,K,anno['label_canvas'])
    snap=lambda p:intersects(r(p),n,a)
    xl,xr,br=map(snap, (anno['top_left'],anno['top_right'],anno['bottom_right']))
    x=xr-xl;x-=np.dot(x,up)*up;x/=np.linalg.norm(x)
    y=np.cross(up,x)
    if (cam.projection_center()-a)@y>0:
        raise ValueError('View would put exterior behind the wall')
    o=xl-((xl-g)@up)*up
    h1=(xl-o)@up;h2=(xr-o)@up
    w=(xr-o)@x; h=.5*(h1+h2)
    if min(w,h)<=0:raise ValueError('Nonpositive measure')
    openings=[]
    for role,boxes in [('window',anno.get('windows',[])),('door',[anno['door']] if 'door' in anno else [])]:
        for x0,y0,x1,y1 in boxes:
            m,p=snap([x0,y0])-o,snap([x1,y1])-o
            L,R=sorted([m@x,p@x]); B,T=sorted([m@up,p@up])
            L,R=np.clip([L,R],.004*w,.996*w);B,T=np.clip([B,T],.006*h,.994*h)
            if R-L>.006*w and T-B>.02*h:openings.append(Opening(L,R,B,T,role))
    data={'basis_origin':o.tolist(),'basis':[x.tolist(),y.tolist(),up.tolist()],
          'extent_width_relative':w,'extent_height_relative':h,
          'ground_anchor_residual_over_height':float(abs((br-o)@up/h)),
          'eave_level_disagreement_over_height':float(abs(h1-h2)/h),
          'main_plane':wall['id'],'ground_plane':ground['id'],
          'openings':[{**v.__dict__,'status':'observed rectangle on training photo; depth inset assumed'} for v in openings]}
    if 'visible_near_foot' in anno:
        near_foot=snap(anno['visible_near_foot'])
        data['near_foot_residual_over_height']=float(abs((near_foot-o)@up/h))
    data['ground_status']='mixed_or_wrong_anchor' if data['ground_anchor_residual_over_height']>.15 else 'one_compatible_contact_not_full_grade'
    u,v=anno['orientation_crosscheck']['pixel'],anno['orientation_crosscheck']['image']
    cross=intersects(r(u,images[v]),n,a)
    owner_ref=xl if anno['roof']=='hip_step' else xr
    data['same_eave_second_training_view_residual_over_width']=float(np.linalg.norm(cross-owner_ref)/w)
    rise=0.
    if anno['roof_corner_pair']:
        a1,a2=anno['roof_corner_pair']
        roof,err=ray_pair(*(r(a['pixel'],images[a['image']]) for a in (a1,a2)))
        suggested=(roof-o)@up-h
        data['roof_corner_pair']={'relative_ray_miss_over_height':float(err/h),
                                  'apparent_height_gain_over_height':float(suggested/h)}
        rise=float(suggested) if err<.1*h and .08*h<suggested<.95*h else .36*h
        data['roof_corner_pair']['used_for_rise']=bool(rise==suggested)
    return o,np.stack([x,y,up]),w,h,openings,(anno['roof'],rise),data

def color(role):
    if role.startswith(('window','door')):return (89,134,157,255)
    if role=='wall_front':return (211,220,218,255)
    if 'roof' in role:return (122,139,145,255)
    if role=='raised_cap_top_assumed':return (138,102,77,255)
    if role.startswith('raised'):return (149,111,85,255)
    if role.startswith('hip'):return (172,132,100,255)
    return (152,149,140,255)

def render(V,F,K,R,t,size,base=None,outline=False):
    im=Image.new('RGB',size,'#1d2b37') if base is None else base.copy()
    d=ImageDraw.Draw(im,'RGBA')
    world=V@R.T+t
    idx=np.argsort([np.mean(world[np.array(q),2]) for _,q in F])[::-1]
    good=world[:,2]>.01
    wh=np.array(size)
    for i in idx:
        name,q=F[i];q=np.asarray(q)
        if not good[q].all():continue
        P=world[q]@K.T
        pts=[tuple(x) for x in np.clip(P[:,:2]/P[:,2,None],-12*wh,12*wh)]
        c=color(name);opacity=70 if outline else 255
        d.polygon(pts,fill=(*c[:3],opacity),outline=None)
    if outline:
        # Keep the overlay focused on observable transitions, not every tile.
        im=Image.blend(base,im,.58)
        d=ImageDraw.Draw(im,'RGBA')
        E=defaultdict(set)
        for name,cycle in F:
            for i,j in zip(cycle,(*cycle[1:],cycle[0])):
                E[tuple(sorted((i,j)))].add(name)
        for (i,j),roles in E.items():
            if len(roles)<2 or not (good[i] and good[j]):continue
            if all('assumed' in role for role in roles):continue
            P=world[[i,j]]@K.T
            px=[tuple(q) for q in np.clip(P[:,:2]/P[:,2,None],-12*wh,12*wh)]
            d.line(px,fill=(245,249,245,200),width=2)
    return im

def raster_front(K,R,t,quad,size):
    cam=quad@R.T+t
    p=cam@K.T
    z=p[:,:2]/p[:,2,None]
    if (cam[:,2]<=0).any():raise ValueError('Facade behind camera')
    im=Image.new('1',size)
    ImageDraw.Draw(im).polygon([tuple(x) for x in np.clip(z,-10000,10000)],fill=1)
    return np.asarray(im)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('images',type=Path);ap.add_argument('earlier_result',type=Path)
    ap.add_argument('semantic_source',type=Path);ap.add_argument('out',type=Path)
    p=ap.parse_args();p.out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(p.semantic_source.resolve()))
    import pycolmap as pc
    from assess import held_pose
    rec, K,R,t=held_pose(p.earlier_result)
    model=max((pc.Reconstruction(str(x)) for x in (p.earlier_result.parent/'sfm').glob('*') if x.is_dir()),key=lambda x:x.num_reg_images())
    key=p.images.name
    anno=json.loads((ROOT/'annotations.json').read_text())[key]
    anno.setdefault('roof_corner_pair',[])
    o,b,w,h,opening,roof,notes=geometry(rec,model,K,anno)
    photo=Image.open(p.images/rec['held']).convert('RGB');width=760
    shape=(width,round(photo.height*width/photo.width))
    held_K=np.diag([shape[0]/photo.width,shape[1]/photo.height,1.])@K
    photo=photo.resize(shape,Image.Resampling.LANCZOS)
    truth0=json.loads((p.semantic_source/'manual-held-walls.json').read_text())[key]['normalized_image_polygon']
    truth=Image.new('1',shape);ImageDraw.Draw(truth).polygon([tuple(np.array(q)*shape) for q in truth0],fill=1)
    face=np.array([[0,0,0],[w,0,0],[w,0,h],[0,0,h]])@b+o
    pred=raster_front(held_K,R,t,face,shape)
    iou=(pred&truth).sum()/(pred|truth).sum()
    prior=json.loads((p.earlier_result.parent/'mask-audit.json').read_text())
    out={'training_trace':anno,'held_photo':rec['held'],'held_pose_reused_without_refitting_geometry':True,
         'before_wall_iou':prior['silhouette_iou'],'closed_main_wall_iou':float(iou),'fit':notes,
         'variants':[],'scope_warning':'Observed finite facade, not verified overall dimensions or topology of real rear; geometry complete by assumptions.'}
    role={'wall_front':'observed visible outline on traced input; refined under camera/ground assumptions',
          'ground_contact':'deduced from previously estimated visible ground plane',
          'openings':'observed rectangles on traced input; depth inset and infill materials assumed',
          'roof_family':'deduced from training photos silhouette; flat rear, upper hidden top and slope extents assumed',
          'depth_back_left_right_base':'hypotheses; three depth alternatives held fixed before photo comparison'}
    out['provenance']=role
    for i,dw in enumerate(anno['depth_over_width']):
        local,F=mesh(w,dw*w,h,opening,roof)
        audit=topology(local,F)
        if not(audit['border_edges']==0 and audit['other_nonmanifold_edges']==0 and audit['wrong_orientation_edges']==0 and
               audit['components']==1 and audit['positive_signed_volume']):raise ValueError(audit)
        out['variants'].append({'depth_over_width':dw,**audit})
        folder=p.out/f'depth-{i+1}';folder.mkdir(exist_ok=True)
        write_obj(folder/'envelope.obj',local,F)
        if i!=1:continue
        world=local@b+o
        render(world,F,held_K,R,t,shape,photo,True).save(p.out/'after-held.jpg',quality=93)
        # Full neutral 3D perspective from front-left, independent of calibration camera.
        look=np.array([w/2,dw*w/2,h*.45]);D=np.linalg.norm(np.ptp(local,axis=0))
        c=look+D*np.array([-.65,-.95,.58])
        forward=(look-c)/np.linalg.norm(look-c)
        right=np.cross(forward,[0,0,1.]);right/=np.linalg.norm(right)
        Q=np.stack([right,np.cross(forward,right),forward])
        neutral_K=np.array([[.97*width,0,width/2],[0,.97*width,shape[1]/2],[0,0,1.]])
        render(local,F,neutral_K,Q,-Q@c,shape).save(p.out/'envelope-oblique.jpg',quality=93)
        # Rear perspective intentionally shows what was hypothesized.
        c=look+D*np.array([.65,.95,.58]);forward=(look-c)/np.linalg.norm(look-c)
        right=np.cross(forward,[0,0,1.]);right/=np.linalg.norm(right)
        Q=np.stack([right,np.cross(forward,right),forward])
        render(local,F,neutral_K,Q,-Q@c,shape).save(p.out/'envelope-rear-assumed.jpg',quality=93)
    photo.save(p.out/'held.jpg',quality=92)
    (p.out/'results.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    print(key,out['before_wall_iou'],out['closed_main_wall_iou'],out['variants'][1],notes)

if __name__=='__main__':main()
