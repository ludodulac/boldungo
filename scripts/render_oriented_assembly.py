"""Private 3D surface study. No old house/owner mesh is imported.

Observed patches and three mutually exclusive fills are drawn in a shared VGGT
frame. This is not a stair flight with known treads or a functional passage.
"""
from argparse import ArgumentParser
from pathlib import Path


import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
from PIL import Image,ImageDraw

from brickhouse.vision.oriented_surfaces import intersect_pixels, project
from scripts.audit_oriented_surface_relations import audit, k_rt
from scripts.benchmark_oriented_surfaces import COLORS, ZONES, transform_uv

# Finite hypothesized portal boundary, surrounding surface context and holes.
# P5 only: forward parapet hides the left foot. Never fit a plane to these outlines.
CUTS = {
    "wall_context": (4,"house",[(83,98),(304,275),(308,369),(259,351),(160,368),(93,415)]),
    "wall_context_return": (5,"house_return",[(114,209),(173,200),(173,344),(107,350)]),
    "lintel": (5,"portal_front",[(249,440),(343,419),(343,499),(249,502)]),
    "jamb": (5,"portal_front",[(333,499),(344,499),(345,652),(333,643)]),
    "return": (5,"portal_return",[(344,422),(382,442),(385,641),(343,658)]),
    "upper_face": (5,"upper_cheek",[(166,515),(233,455),(244,465),(241,542),(218,557)]),
    "lower_visible_masonry": (5,"lower_outer",[(44,518),(109,516),(249,638),(250,721),(68,697),(44,685)]),
    "lower_other_face": (5,"lower_inner",[(160,511),(300,631),(301,700),(264,712),(249,640)]),
    "local_ground": (5,"ground",[(48,724),(234,715),(399,706),(401,830),(88,853)]),
}
PALETTE = {"wall_context":"#a8b7c5","wall_context_return":"#92a2a3","lintel":COLORS["v-b"],
           "jamb":COLORS["v-b"],"return":COLORS["v-a"],"upper_face":COLORS["v-a"],
           "lower_visible_masonry":COLORS["v-b"],"lower_other_face":"#f2c887","local_ground":COLORS["h"]}
VARIANTS = ("open_unresolved","provisional_recess","filled_at_mouth")


def make_patches(arrays,order,fits,scale,report):
    items = []
    for label,(v,name,outline) in CUTS.items():
        key = (v,name)
        if key not in fits:
            continue
        plane,quality,*_ = fits[key]
        if quality["held_fraction"] < .4:
            continue
        i = order.index(v)
        xy = transform_uv(np.asarray(outline),arrays["masks"][i])
        xyz,depth = intersect_pixels(xy,plane,*k_rt(arrays,i))
        if np.isfinite(xyz).all() and np.ptp(depth)<scale[v]*.7:
            items.append((label,xyz,PALETTE[label]))
    i = order.index(5)
    mouth = fits[5,"portal_front"][0]
    xy = transform_uv(np.asarray([(259,501),(334,498),(335,647),(258,647)]),arrays["masks"][i])
    face,z = intersect_pixels(xy,mouth,*k_rt(arrays,i))
    hd = report["openings"]["P5"].get("hypotheses",{}).get("data_recess",{}).get("camera_depth_offset_fraction",.08)
    dc = arrays["rt"][i,2,:3]
    far = face + dc * max(.025,hd)*scale[5]
    return items, face, far


def local_axes(arrays,order,fits,face):
    """Use portal-normal direction and a photo-vertical mullion; no world compass."""
    i = order.index(5)
    window = transform_uv(np.asarray([(207,247),(206,319)]),arrays["masks"][i])
    points,_ = intersect_pixels(window,fits[5,"house"][0],*k_rt(arrays,i))
    up = points[0]-points[1]
    if not np.isfinite(up).all() or np.linalg.norm(up)<1e-8:
        up = -arrays["rt"][i,1,:3]
    up /= np.linalg.norm(up)
    forward = fits[5,"portal_front"][0].normal.copy()
    forward -= (forward @ up)*up
    forward /= np.linalg.norm(forward)
    camera_forward = arrays["rt"][i,2,:3]
    if forward @ camera_forward < 0:
        forward = -forward
    side = np.cross(forward,up)
    return (np.mean(face[:2],axis=0),np.stack([side,forward,up],axis=1),
            max(float(np.linalg.norm(face[1]-face[0])),1e-8))


def make_views(arrays,order,out,image_dir):
    report,fits,scale = audit(arrays,order)
    root,face,far = make_patches(arrays,order,fits,scale,report)
    org,basis,norm = local_axes(arrays,order,fits,face)
    layers = []
    for s in VARIANTS:
        extra = []
        if s=="filled_at_mouth":
            extra = [("mouth_fill",face,"#e7627a")]
        if s=="provisional_recess":
            extra = [("return_in_recess",np.array([face[1],face[2],far[2],far[1]]),"#cc799a"),
                     ("rear_in_recess",far,"#8d698b")]
        layers.append(root+extra)
    views = [(23,-58),(88,-90),(8,3)]
    title = ["Perspective","Vue de dessus","Élévation latérale"]
    fig = plt.figure(figsize=(15,10.5),facecolor="white",layout="constrained")
    fr_titles = ["Baie laissée ouverte (fond inconnu)","Renfoncement avec fond hypothétique","Contre-test : façade fermée"]
    local = lambda p: (p-org) @ basis / norm
    limits = np.concatenate([local(points) for _,points,_ in root]+[local(face),local(far)])
    lo,hi = np.quantile(limits,[0,1],axis=0)
    pad = (hi-lo)*.05
    for i,ls in enumerate(layers):
        for j,(elev,azim) in enumerate(views):
            ax=fig.add_subplot(3,3,i*3+j+1,projection="3d",proj_type="ortho")
            for key,points,col in ls:
                poly=Poly3DCollection([local(points)],facecolors=[col],edgecolors=["#344353"],
                                      linewidth=.9,alpha=.52 if key.startswith("wall_context") else .83)
                ax.add_collection3d(poly)
            ring = local(np.r_[face,face[:1]])
            ax.plot(*ring.T,color="#d13467",ls="--",lw=1.5)
            ax.set(xlim=(lo[0]-pad[0],hi[0]+pad[0]),ylim=(lo[1]-pad[1],hi[1]+pad[1]),
                   zlim=(lo[2]-pad[2],hi[2]+pad[2]))
            ax.set_box_aspect(np.maximum(.15,hi-lo),zoom=1.38); ax.set_axis_off()
            ax.view_init(elev=elev,azim=azim)
            ax.set_title((fr_titles[i]+" · " if j==0 else "")+title[j],size=11)
    fig.suptitle("Surfaces de l'ouvrage, avec les murs voisins · géométrie relative, sans marches inventées",size=14)
    out.mkdir(parents=True,exist_ok=True)
    fig.savefig(out/"study-3d.jpg",dpi=145); plt.close(fig)
    # Exact vertical section through the estimated mouth centre. Intersect
    # finite polygon edges; do not draw invisible completion as measured.
    from brickhouse.spatial_sections import section_edges
    from brickhouse.render_inspection import MeshObject
    sf, axes = plt.subplots(1,3,figsize=(14,4),layout="constrained")
    for s,ls,ax,caption in zip(VARIANTS,layers,axes,fr_titles,strict=True):
        for name,points,col in ls:
            ps=local(points)
            faces=tuple(tuple(tuple(p) for p in (ps[0],ps[t],ps[t+1])) for t in range(1,len(ps)-1))
            obj=MeshObject(name,faces,(0,0,0))
            for ed in section_edges((obj,),axis=0,level=0.):
                seg=np.asarray((ed.a,ed.b))
                ax.plot(seg[:,1],seg[:,2],color=col,lw=3)
        portal=local(face)
        ax.plot(portal[[0,3],1],portal[[0,3],2],color="#d13467",ls="--",lw=1)
        ax.set_title(caption,size=9); ax.set_aspect("equal",adjustable="box")
        ax.set(xlim=(lo[1],hi[1]),ylim=(lo[2],hi[2]),xlabel="Profondeur relative")
    axes[0].set_ylabel("Hauteur relative")
    sf.suptitle("Coupe verticale au milieu de l'ouverture présumée")
    sf.savefig(out/"study-section.jpg",dpi=145); plt.close(sf)

    rendered = Image.new("RGB",(405*6,900),"white")
    for k,v in enumerate((4,5)):
        i=order.index(v)
        src = Image.open(image_dir/f"{v:02d}-original.jpg").convert("RGB").resize((405,900))
        for l,ls in enumerate(layers):
            overlay=Image.new("RGBA",src.size); d=ImageDraw.Draw(overlay)
            entries=[]
            for tag,poly,col in ls:
                uv,z=project(poly,*k_rt(arrays,i)); uv=transform_uv(uv,arrays["masks"][i],inverse=True)
                if np.isfinite(uv).all() and (z>0).all():
                    entries.append((float(z.mean()),[tuple(p) for p in uv],col))
            for _,uv,col in sorted(entries,reverse=True):
                tint=tuple(bytes.fromhex(col[1:])); d.polygon(uv,fill=tint+(68,),outline=tint+(215,),width=2)
            d.text((12,12),f"P{v} - {fr_titles[l]}",fill="white",stroke_width=2,stroke_fill="#1d2534")
            rendered.paste(Image.alpha_composite(src.convert("RGBA"),overlay).convert("RGB"),(405*(k*3+l),0))
    rendered.save(out/"study-reprojection.jpg",quality=92)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--arrays",required=True,type=Path)
    p.add_argument("--photos",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    opts=p.parse_args()
    from scripts.benchmark_independent_house import validate_photos
    validate_photos(opts.photos)
    with np.load(opts.arrays,allow_pickle=False) as arrays:
        make_views(arrays,(4,5),opts.out,opts.photos)


if __name__=="__main__":
    main()
