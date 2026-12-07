"""Experimental two-view triangulation and semantic portal fit in baseline units.

Files passed to this script must be local. No original, descriptors, point clouds,
or camera matrices are written to the aggregate report.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps, ImageDraw
from scipy.optimize import least_squares, minimize_scalar

# Resolution of local manual photo witnesses, not original camera calibration.
SHAPE = (495, 1100)
LABELS = ("header_right", "header_left", "foot_inner", "top_outer",
          "foot_outer", "top_return")
HOLD = 4
# Normalized to working raster (coordinates are read from private fixture).
FOCALS = (650, 850, 1050, 1250, 1450, 1700, 2000)


def image(path):
    with Image.open(path) as src:
        return np.asarray(ImageOps.exif_transpose(src).convert("RGB").resize(SHAPE))


def observations(ims):
    sift = cv.SIFT_create(nfeatures=6500, contrastThreshold=.01)
    kd = [sift.detectAndCompute(cv.cvtColor(im, cv.COLOR_RGB2GRAY), None) for im in ims]
    matcher = cv.BFMatcher()
    def ratios(da, db):
        return {a.queryIdx: a.trainIdx for a,b in matcher.knnMatch(da, db, k=2)
                if a.distance < .78*b.distance}
    ab, ba = ratios(kd[0][1], kd[1][1]), ratios(kd[1][1], kd[0][1])
    return np.array([(kd[0][0][a].pt, kd[1][0][b].pt)
                     for a,b in ab.items() if ba.get(b) == a]).transpose(1,0,2)


def skew(t):
    x,y,z=t
    return np.array([[0,-z,y],[z,0,-x],[-y,x,0]])


def epi(F, a, b):
    a,b=[np.c_[w,np.ones(len(w))] for w in (a,b)]
    f,g=a@F.T,b@F
    return np.sum(f*b,axis=1)/np.sqrt(np.maximum(1e-16,np.sum(f[:,:2]**2+g[:,:2]**2,axis=1)))


def K(f):
    return np.array([[f,0,(SHAPE[0]-1)/2],[0,f,(SHAPE[1]-1)/2],[0,0,1.]])


def rotation(r):
    return cv.Rodrigues(r)[0]


def triangulate(k,R,t,a,b):
    proj1=k @ np.c_[np.eye(3), np.zeros(3)]
    proj2=k @ np.c_[R,t]
    raw=cv.triangulatePoints(proj1,proj2,a.astype(float).T,b.astype(float).T)
    if np.any(np.abs(raw[3]) < 1e-10):
        raise ValueError('triangulation includes points at infinity')
    return (raw[:3]/raw[3]).T


def portal(l, side=1):
    """Vertex model: open rectangular throat, band, and visible return.

    The return depth differs from passage depth: the latter is not measured.
    """
    w,h,j,band,relief=l
    return np.array([[0,0,h],[-w,0,h],[0,0,0],[j,0,h+band],
                     [j,0,0],[j,side*relief,h+band]],float)


def project(k, X, R=None, t=None):
    if R is not None:
        X=X@R.T+t
    q=X@k.T
    return q[:,:2]/np.maximum(q[:,2:],1e-8)


def initial_geometry(X):
    a=X[0]-X[1]
    ex=a/np.linalg.norm(a)
    dz=X[0]-X[2]
    dz=dz-ex*np.dot(ex,dz)
    ez=dz/np.linalg.norm(dz)
    ey=np.cross(ez,ex)
    A=np.column_stack([ex,ey,ez])
    distance=np.dot(X[5]-X[3],ey)
    lengths=[np.linalg.norm(a),np.linalg.norm(dz),abs(np.dot(X[3]-X[0],ex)),
             abs(np.dot(X[3]-X[0],ez)),abs(distance)]
    return np.r_[cv.Rodrigues(A)[0].ravel(),X[2],np.log(np.maximum(lengths,.025))], int(np.sign(distance) or 1)


def model(p, side):
    return portal(np.exp(p[6:]),side)@rotation(p[:3]).T+p[3:6]


def extend_outer_foot(obj, k, source_foot):
    """Fit only vertical level from first view, freeze camera, test second."""
    down=obj[2]-obj[0]
    def trial(extension):
        return obj[HOLD]+extension*down
    def loss(extension):
        return np.linalg.norm(project(k,trial(extension)[None])[0]-source_foot)
    opt=minimize_scalar(loss,bounds=(-.15,.15),method='bounded')
    altered=obj.copy()
    altered[HOLD]=trial(opt.x)
    return altered, float(opt.x)


def fit_candidate(f,x,y,X,Y,anc,check):
    k=K(f)
    E,M=cv.findEssentialMat(X,Y,k,method=cv.RANSAC,prob=.999,threshold=1.5)
    _,R,t,_=cv.recoverPose(E[:3],X,Y,k,mask=M)
    t=t.ravel()
    inp,side=initial_geometry(triangulate(k,R,t,*anc.transpose(1,0,2)))
    init=np.r_[cv.Rodrigues(R)[0].ravel(),t,inp]
    mask=np.arange(len(anc))!=HOLD
    inv=np.linalg.inv(k)
    def unpack(v):
        nr=v[:3]
        nt=v[3:6]
        return rotation(nr),nt/max(1e-6,np.linalg.norm(nt)),model(v[6:],side)
    def residual(v):
        rot,tr,obj=unpack(v)
        F=inv.T@skew(tr)@rot@inv
        pa,pb=project(k,obj),project(k,obj,rot,tr)
        return np.r_[epi(F,X,Y),((pa-anc[:,0])[mask]/1.5).ravel(),
                     ((pb-anc[:,1])[mask]/1.5).ravel(),
                     (np.linalg.norm(v[3:6])-1.)*10]
    opt=least_squares(residual,init,loss='soft_l1',f_scale=1.5,
                      max_nfev=250)
    rot,tr,obj=unpack(opt.x)
    f0=inv.T@skew(t)@R@inv
    f1=inv.T@skew(tr)@rot@inv
    pa,pb=project(k,obj),project(k,obj,rot,tr)
    xs=triangulate(k,R,t,*anc.transpose(1,0,2))
    shifted, shift=extend_outer_foot(obj,k,anc[HOLD,0])
    shifted_p5=project(k,shifted,rot,tr)
    shifted_error=float(np.linalg.norm(shifted_p5[HOLD]-anc[HOLD,1]))
    w,h,j,band,relief=np.exp(opt.x[12:])
    raw_ratio=np.linalg.norm(xs[0]-xs[1])/np.linalg.norm(xs[0]-xs[2])
    def score(F):
        d=np.abs(epi(F,x[check],y[check]))
        return {'median_px':float(np.median(d)), 'within_2px':int((d<2).sum())}
    return ({'focal_px':f,'features_pose_only':score(f0),'joint_pose_architecture':score(f1),
             'geometry_holdout_foot_either_view_px':np.linalg.norm(np.stack([pa,pb],axis=1)[HOLD]-anc[HOLD],axis=1).tolist(),
             'geometry_training_rms_px':float(np.sqrt(np.mean((np.stack([pa,pb],axis=1)[mask]-anc[mask])**2))),
             'raw_opening_width_to_height':float(raw_ratio),
             'alternative_z_foot_in_height_units':shift,'alternative_p5_heldout_foot_px':shifted_error,
             'portal_width_to_height':float(w/h),'visible_return_to_height':float(relief/h),
             'passage_depth_known':False,
             'relative_turn_deg':float(np.rad2deg(np.linalg.norm(cv.Rodrigues(rot)[0]))),
             'valid_cheirality':bool((obj[:,2]>0).all() and ((obj@rot.T+tr)[:,2]>0).all())},
            (obj,rot,tr,k,np.exp(opt.x[12:]),side,shifted,shift))


def run(ims,anc):
    cv.setNumThreads(1)
    cv.setRNGSeed(123)
    x,y=observations(ims)
    # Exclude an entire labeled intervention zone, not just clicks, from
    # camera-only training. A checkerboard of other cells is also held out.
    zone=(x[:,0]>=150)&(x[:,0]<=397)&(x[:,1]>=425)&(x[:,1]<=860)
    check=((x//100).astype(int).sum(1)%3)==1
    train=~(check|zone)
    if train.sum()<16 or check.sum()<8:
        raise ValueError("insufficient automatic support for two-view portal audit")
    F,M=cv.findFundamentalMat(x[train],y[train],cv.USAC_MAGSAC,1.,.999,10000)
    if F is None or M is None or M.sum()<12:
        raise ValueError("cannot establish nondegenerate epipolar fit")
    valid=abs(epi(F,x[train],y[train]))<1.5
    X,Y=x[train][valid],y[train][valid]
    results=[]
    for f in FOCALS:
        results.append(fit_candidate(f,x,y,X,Y,anc,check))
    return {'working_shape_px':SHAPE,'reciprocal_matches':len(x),'camera_training_inliers':len(X),
            'heldout_cell_matches':int(check.sum()),'excluded_portal_zone_matches':int(zone.sum()),
            'passage_depth_status':'unobserved_unsupported','focal_sensitivity':[r[0] for r in results]},results


def visual(ims,anc,row,detail,path):
    obj,R,t,k,lengths,side,shifted,shift=detail
    p= [project(k,obj),project(k,obj,R,t)]
    alt=[project(k,shifted),project(k,shifted,R,t)]
    canvas=Image.new("RGB",(990,670),'#132235')
    for j in range(2):
        im=Image.fromarray(ims[j]).crop((0,260,495,890))
        canvas.paste(im,(495*j,32))
    d=ImageDraw.Draw(canvas)
    for j,xy in enumerate(p):
        d.text((10+495*j,10),f"P{4+j}: cyan = base level, magenta = relaxed foot, green = check",fill='white')
        def pt(v): return (v[0]+495*j,v[1]-228)
        for a,b in [(0,1),(0,2),(2,4),(4,3),(3,5)]:
            d.line([pt(xy[a]),pt(xy[b])],fill='#4de8ff',width=3)
        d.line([pt(xy[3]),pt(alt[j][HOLD])],fill='#fa86dd',width=2)
        for i,v in enumerate(anc[:,j]):
            xx,yy=pt(v)
            c='#79ff71' if i==HOLD else '#ffcf7e'
            d.ellipse((xx-5,yy-5,xx+5,yy+5),outline=c,width=2)
    canvas.save(path)


def export_portal(lengths,side,path,shift=0.):
    """Editable named OBJ meshes; the side-panel base is explicitly provisional."""
    w,h,j,b,d=lengths
    # Simplified open shell. No fabricated back face or interior floor.
    groups={
        'linteau_bandeau': [(-w,0,h),(j,0,h),(j,0,h+b),(-w,0,h+b)],
        'jambage_exterieur': [(0,0,0),(j,0,-shift*h),(j,0,h),(0,0,h)],
        'mur_retour_base_provisoire': [(j,0,-shift*h),(j,side*d,0),(j,side*d,h+b),(j,0,h+b)],
    }
    out=['# Units are normalized to portal height. No measured scale.']
    for i,(name,vertices) in enumerate(groups.items()):
        out.append(f'o {name}')
        out.extend(f'v {x/h:.8f} {y/h:.8f} {z/h:.8f}' for x,y,z in vertices)
        out.append('f '+' '.join(str(4*i+j+1) for j in range(4)))
    Path(path).write_text('\n'.join(out)+'\n')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('p4'); parser.add_argument('p5')
    parser.add_argument('--private-witnesses',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--visual');parser.add_argument('--obj')
    args=parser.parse_args()
    ims=[image(v) for v in (args.p4,args.p5)]
    witness=json.loads(Path(args.private_witnesses).read_text())
    anc=np.array([witness[name] for name in LABELS],dtype=float)
    if anc.shape!=(len(LABELS),2,2) or not np.isfinite(anc).all():
        parser.error('each witness must provide two finite working-raster points')
    report,results=run(ims,anc)
    # Predeclared central sweep illustration, not selected by outer-foot holdout.
    focus=1250
    sel=next(r for r in results if r[0]['focal_px']==focus)
    report['illustrative_focal_px']=focus
    Path(args.output).write_text(json.dumps(report,indent=2)+'\n')
    if args.visual: visual(ims,anc,*sel,args.visual)
    if args.obj: export_portal(sel[1][4],sel[1][5],args.obj,sel[1][7])


if __name__=='__main__': main()
