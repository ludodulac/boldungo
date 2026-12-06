"""Non-LEGO diagnostic mesh adapter into the existing render review pipeline.

Draw only metric primitives whose parameters are present. This is a geometric
proxy for inspection, not the richer ArchitecturalScene v0.2 photo viewer.
"""
from __future__ import annotations

from dataclasses import asdict
from itertools import product
from math import radians, tan
from pathlib import Path
import json

from .photo_scene_v2_inspection import Finding, _bounds, _safe_shape, _values, _wall_xy
from .render_inspection import Camera, MeshObject, inspect_views, render_views


def _quad(a,b,c,d):
    return ((a,b,c),(a,c,d))


def _box(x0,x1,y0,y1,z0,z1):
    a,b,c,d,e,f,g,h = product((x0,x1),(y0,y1),(z0,z1))
    return sum((_quad(*face) for face in ((a,c,g,e),(b,f,h,d),(a,e,f,b),
                                            (c,d,h,g),(a,b,d,c),(e,g,h,f))), ())


def diagnostic_mesh(scene):
    objects, omitted = [], set()
    if not _safe_shape(scene,{}):
        return (),("invalid_structure",)
    b = scene.get("building", {})
    fp = _values(b.get("footprint",{}),"width_m","depth_m")
    levels = {x.get("level_id"): _values(x,"floor_z_m","height_m") for x in b.get("levels",[])}
    if not fp or min(fp)<=0 or not levels or not all(v and v[1]>0 for v in levels.values()):
        return (), ("building: footprint or absolute level geometry unavailable",)
    w,d = fp
    bottom = min(z for z,_ in levels.values())
    top = max(z+h for z,h in levels.values())
    facades = {}
    for f in scene.get("facades",[]):
        side = f.get("side")
        if side in ("FRONT","BACK","LEFT","RIGHT") and side not in facades:
            facades[side]=f
        else:
            omitted.add("facade: unknown or duplicate side")
    for side in ("FRONT","BACK","LEFT","RIGHT"):
        if side not in facades:
            omitted.add(f"{side}: no facade observation (not rendered)")
            continue
        span = w if side in ("FRONT","BACK") else d
        holes = []
        for op in facades[side].get("openings",[]):
            dims = _values(op,"x_m","width_m","sill_above_floor_m","height_m")
            level = levels.get(op.get("level_id"))
            if dims and level:
                x,dx,dz,h = dims
                z=level[0]+dz
                if dx>0 and h>0 and 0<=x<x+dx<=span and bottom<=z<z+h<=top:
                    holes.append((x,x+dx,z,z+h))
                    continue
            omitted.add(f"opening:{op.get('opening_id')}: unsolved opening (not cut)")
        # Partition the exact wall face at opening edges; do not paint over cuts.
        xs=sorted({0.0,span}|{v for a,c,_,_ in holes for v in (a,c)})
        zs=sorted({bottom,top}|{v for _,_,a,c in holes for v in (a,c)})
        if len(xs)*len(zs)>5000:
            omitted.add(f"{side}: wall exceeds mesh budget")
            continue
        tris=[]
        for a,c in zip(xs,xs[1:]):
            for lo,hi in zip(zs,zs[1:]):
                # Equivalent opening edges can differ by one floating-point
                # increment (e.g. 2.15 + 1.25 vs 2.20 + 1.20).
                if c-a<1e-8 or hi-lo<1e-8:
                    continue
                xm,zm=(a+c)/2,(lo+hi)/2
                if any(x<xm<y and b<zm<t for x,y,b,t in holes):
                    continue
                A,B=_wall_xy(side,a,fp),_wall_xy(side,c,fp)
                tris+=_quad((*A,lo),(*B,lo),(*B,hi),(*A,hi))
        if tris:
            objects.append(MeshObject("facade:"+side,tuple(tris),(187,176,154)))
    roof=b.get("roof")
    if isinstance(roof,dict):
        kind=str(roof.get("type") or "").upper()
        ridge=roof.get("ridge_direction")
        pitch = _values(roof,"pitch_deg")
        if kind=="GABLE" and ridge in ("X","Y") and pitch and 0<pitch[0]<90:
            overhang = _values(roof,"overhang_m")
            h = max(0,overhang[0]) if overhang else 0
            if not overhang:
                omitted.add("roof: overhang unknown (support planes only)")
            # Coords along the ridge and across the slope, then rotate via mapping.
            half,span=(d/2,w) if ridge=="X" else (w/2,d)
            slope=tan(radians(pitch[0]))
            def p(u,v,z):
                return (u,v,z) if ridge=="X" else (v,u,z)
            apex=top+half*slope
            for i,(l,r) in enumerate(((-h,half),(half,2*half+h))):
                def z(t):
                    return apex-abs(t-half)*slope
                tris=_quad(p(-h,l,z(l)),p(span+h,l,z(l)),p(span+h,r,z(r)),p(-h,r,z(r)))
                objects.append(MeshObject(f"roof:{i+1}",tris,(126,82,61)))
            for side,u in (("LEFT",0),("RIGHT",span)) if ridge=="X" else (("FRONT",0),("BACK",span)):
                if side in facades:
                    objects.append(MeshObject(f"gable:{side}",((p(u,0,top),p(u,2*half,top),p(u,half,apex)),),(187,176,154)))
        elif kind=="FLAT":
            objects.append(MeshObject("roof:flat",_quad((0,0,top),(w,0,top),(w,d,top),(0,d,top)),(126,82,61)))
        else:
            omitted.add("roof: unresolved or unsupported roof profile")
        if roof.get("chimneys") or roof.get("dormers"):
            omitted.add("roof details: outside this proxy")
    else:
        omitted.add("roof: absent geometry")
    ids=set()
    for slab in scene.get("platforms",[]):
        ident=slab.get("platform_id")
        if not ident or ident in ids:
            omitted.add("platform: invalid identifier")
            continue
        ids.add(ident)
        bb,elev=_bounds(slab.get("footprint",{})),_values(slab,"top_z_m","thickness_m")
        if bb and elev and elev[1]>0:
            objects.append(MeshObject("platform:"+ident,_box(*bb,elev[0]-elev[1],elev[0]),(142,108,81)))
        else:
            omitted.add(f"platform:{ident}: unresolved slab")
        if slab.get("supports") or slab.get("railings"):
            omitted.add(f"platform:{ident}: support/railing elements outside this proxy")
    for key in ("stairs","site_elements","context_objects"):
        if scene.get(key):
            omitted.add(key+": outside this proxy")
    return tuple(objects),tuple(sorted(omitted))


def standard_cameras(mesh):
    points=[p for o in mesh for t in o.triangles for p in t]
    axis=list(zip(*points))
    lo,hi=tuple(map(min,axis)),tuple(map(max,axis))
    center=tuple((a+b)/2 for a,b in zip(lo,hi))
    span=max(max(hi[i]-lo[i] for i in range(3))*1.6,0.1)
    return tuple(Camera(label,tuple(center[i]+offset[i]*span for i in range(3)),center,span)
                 for label,offset in (("front",(0,-3,0)),("right",(3,0,0)),("back",(0,3,0)),
                                      ("left",(-3,0,0)),("overview",(2,-3,2))))


class ModelRenderCheck:
    """Lock cameras and baseline mesh before evaluating any proposed change."""
    def __init__(self, initial):
        first,_=diagnostic_mesh(initial)
        self.cameras=standard_cameras(first) if first else ()
        self.baseline_mesh=None
        self.last_views=()
        self.last_report={}
        self.last_omitted=()

    def __call__(self,scene):
        mesh,self.last_omitted=diagnostic_mesh(scene)
        if not mesh or not self.cameras:
            self.last_views=()
            self.last_report={}
            return [Finding("VISUAL_MESH_UNKNOWN","scene","unknown","No usable diagnostic mesh.")]
        self.last_views=render_views(mesh,self.cameras,width=240,height=200)
        report=inspect_views(mesh,self.cameras,self.last_views,width=240,height=200)
        self.last_report=report
        if self.baseline_mesh is None:
            self.baseline_mesh=report["scene_sha256"]
        findings=[Finding(i["code"],i.get("view_id","scene"),"error","Image/geometry audit failed.")
                  for i in report["issues"]]
        if report["scene_sha256"]!=self.baseline_mesh:
            findings.append(Finding("VISUAL_GEOMETRY_CHANGED","scene","error",
                "An arithmetic-only patch changed the reference diagnostic mesh."))
        findings.extend(Finding("VISUAL_SCOPE_GAP","scene","unknown",reason)
                        for reason in self.last_omitted)
        findings.extend(Finding("VISUAL_NOT_VISIBLE",obj,"unknown","Object unseen in all five test views.")
                        for obj in report["not_visible_in_any_view"])
        return findings

    def write(self,path):
        output=Path(path)
        output.mkdir(parents=True,exist_ok=False)
        views=[]
        for v in self.last_views:
            name=v.camera.view_id+".png"
            (output/name).write_bytes(v.image_png)
            views.append({"file":name,"camera":asdict(v.camera),"image_sha256":v.image_sha256,
                          "objects":[asdict(x) for x in v.object_pixels]})
        (output/"visual-inspection.json").write_text(json.dumps({
            **self.last_report,"mesh_scope":"diagnostic proxy; not photographic comparison",
            "omitted_features":self.last_omitted,"views":views,
        },indent=2)+"\n",encoding="utf-8")
