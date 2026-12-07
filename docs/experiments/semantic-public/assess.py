"""Independent held-image plane-silhouette audit and neutral 3D rendering."""
import argparse, json, sqlite3, sys
from pathlib import Path
import cv2,numpy as np,pycolmap as pc
from PIL import Image,ImageDraw
from experiment import data

def held_pose(result_path):
    result=json.loads(result_path.read_text())
    out=result_path.parent
    r=max([pc.Reconstruction(str(p)) for p in (out/'sfm').glob('*') if p.is_dir()],key=lambda m:m.num_reg_images())
    f,cx,cy=next(iter(r.cameras.values())).params
    K=np.array([[f,0,cx],[0,f,cy],[0,0,1.]])
    with sqlite3.connect(out/'matches.db') as con:
        hid=con.execute('SELECT image_id FROM images WHERE name=?',(result['held'],)).fetchone()[0]
        hold_xy=data(con,'keypoints',hid)[:,:2]
        t={}
        for iid,im in r.images.items():
            M=data(con,'two_view_geometries',min(iid,hid)*2147483647+max(iid,hid))
            if M is None:continue
            for j,h in (M if iid<hid else M[:,::-1]):
                pt=im.points2D[j]
                if not pt.has_point3D():continue
                if h in t and t[h]!=pt.point3D_id:t[h]=-1
                elif h not in t:t[h]=pt.point3D_id
    valid=[(i,p) for i,p in t.items() if p in r.points3D]
    train=np.arange(len(valid))%3!=0
    im=np.array([hold_xy[i] for i,_ in valid],float)
    xyz=np.array([r.points3D[p].xyz for _,p in valid],float)
    ok,rot,tt,_=cv2.solvePnPRansac(xyz[train],im[train],K,None,iterationsCount=2000,reprojectionError=5)
    if not ok: raise RuntimeError('No held pose')
    return result,K,cv2.Rodrigues(rot)[0],tt.ravel()

def assess_one(images, result_path, capture, stereo_module, wall_outline):
    sys.path.insert(0,str(stereo_module.parent))
    from reconstruct import render
    result,K,R,t=held_pose(result_path)
    photo=Image.open(images/result['held']).convert('RGB')
    w0,h0=photo.size; W,H=760,round(h0*760/w0)
    K=np.diag([W/w0,H/h0,1.])@K
    photo=photo.resize((W,H),Image.Resampling.LANCZOS)
    pos=np.array(wall_outline)*[W,H]
    def mask(poly):
        im=Image.new('1',(W,H))
        ImageDraw.Draw(im).polygon([tuple(x) for x in poly],fill=1)
        return np.array(im)
    tmask=mask(pos)
    candidate=np.zeros((H,W),dtype=bool)
    verts=[];f=[];c=[]
    cc={'ground_candidate':[180,153,102],'wall_candidate':[97,180,216],
        'raised_horizontal_candidate':[251,181,101],'plane_unclassified':[165,165,165],
        'roof_slope_candidate':[196,85,80]}
    for o in result['objects']:
        xyz=np.array(o['fits_vertices'])
        if o['role']=='wall_candidate':
            v=xyz@R.T+t
            if (v[:,2]>0).all():
                p=v@K.T;candidate |= mask(np.clip(p[:,:2]/p[:,2,None],-10000,10000))
        offset=len(verts)
        verts.extend(xyz);c.extend([cc[o['role']]]*len(xyz))
        f.extend((offset,offset+i,offset+i+1) for i in range(1,len(xyz)-1))
    seen=(candidate&tmask).sum()
    outcome={'wall_size_comparison_only_not_metric':True,'silhouette_iou':float(seen/(candidate|tmask).sum()),
        'mask_precision':float(seen/candidate.sum()) if candidate.any() else 0.,
        'mask_recall':float(seen/tmask.sum())}
    xyz=np.array(verts);c=np.array(c);f=np.array(f)
    # Reframe from the objects, not from the source camera's image center.
    look=np.mean([xyz.min(0),xyz.max(0)],axis=0)
    diag=np.linalg.norm(xyz.max(0)-xyz.min(0))
    K_view=np.array([[.80*W,0,W/2],[0,.80*W,H/2],[0,0,1.]])
    offset=-R[2]+.45*R[0]-.30*R[1]
    Cn=look+1.35*diag*offset/np.linalg.norm(offset)
    rz=(look-Cn)/np.linalg.norm(look-Cn)
    rx=np.cross(R[1],rz); rx/=np.linalg.norm(rx)
    Q=np.array([rx,np.cross(rz,rx),rz])
    # Prior rasterizer discards giant screen-space triangle boxes. Recursively
    # tessellate the drawn faces (OBJ editable polygons are not changed).
    triangles=np.concatenate([xyz[f]],axis=0)
    colours=c[f[:,0]]
    for _ in range(4):
        A,B,D=triangles.transpose(1,0,2)
        ab=(A+B)*.5; ad=(A+D)*.5; bd=(B+D)*.5
        triangles=np.concatenate([np.stack(group,axis=1) for group in
            ((A,ab,ad),(ab,B,bd),(ad,bd,D),(ab,bd,ad))])
        colours=np.tile(colours,(4,1))
    v_draw=triangles.reshape((-1,3))
    c_draw=np.repeat(colours,3,axis=0)
    f_draw=np.arange(len(v_draw)).reshape((-1,3))
    shape,_=render(('novel',np.asarray(photo),K_view,Q,Cn,K_view@np.c_[Q,-Q@Cn]),v_draw,c_draw,f_draw,False)
    Image.fromarray(shape).save(result_path.parent/'objects-oblique.jpg',quality=92)
    return outcome

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('images',type=Path);a.add_argument('result',type=Path);a.add_argument('stereo_module',type=Path)
    opt=a.parse_args()
    annotations=json.loads(Path(__file__).with_name('manual-held-walls.json').read_text())
    key=opt.images.name
    outcome=assess_one(opt.images,opt.result,key,opt.stereo_module,annotations[key]['normalized_image_polygon'])
    (opt.result.parent/'mask-audit.json').write_text(json.dumps(outcome,indent=2)+'\n')
    print(outcome)
if __name__=='__main__':main()
