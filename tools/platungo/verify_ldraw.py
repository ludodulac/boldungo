"""Audit exported instances using shared BOLDÜNGO LDraw geometry, without rendering."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

from platungo import Placement, SHAPES, ROT, audit, load_catalogue, ROOT
sys.path.insert(0,str(ROOT/'lego_geometry_engine'/'src'))
from lego_geometry_engine.library import LDrawLibrary
from lego_geometry_engine.core import _ray_triangle_distance


def audit_part(defn, shape):
    """Check all nominal socket centres, surrounding axis probes and body bounds.

    Casting at radius 3 LDU verifies sampled void and normal LEGO 4-LDU stud
    depth, not the full clutch circumference, mechanical tolerance or load.
    """
    mn,mx=defn.bbox.minimum,defn.bbox.maximum
    tol=.001
    if (abs(mx[1]-shape.bottom_y)>tol or max(abs(mn[0]),abs(mx[0]))>10*shape.x+tol
        or max(abs(mn[2]),abs(mx[2]))>10*shape.z+tol or
        mn[1]<shape.bottom_y-8*shape.layers-4*shape.upper_studs-tol):
        raise ValueError(f'{defn.part_id} titre ou enveloppe inattendue : {defn.bbox}')
    def first(origin,direction):
        distances=(_ray_triangle_distance(origin,direction,t) for t in defn.triangles)
        return min((v for v in distances if v is not None),default=float('inf'))
    for z in range(shape.z):
        for x in range(shape.x):
            xx=20*x-10*(shape.x-1)+.0001; zz=20*z-10*(shape.z-1)+.0001
            for dx,dz in ((0,0),(3,0),(0,3),(-3,0),(0,-3)):
                if first((xx+dx,shape.bottom_y+.05,zz+dz),(0.,-1.,0.))<4.05-tol:
                    raise ValueError(f'{defn.part_id}: pas de place pour le tenon en {(x,z)}')
            if shape.upper_studs:
                top=shape.bottom_y-8*shape.layers
                crown=min(first((xx+dx,top-5.,zz+dz),(0.,1.,0.)) for dx,dz in ((5,0),(0,5),(-5,0),(0,-5)))
                if not 1.-tol<=crown<=1.+tol:
                    raise ValueError(f'{defn.part_id}: tenon supérieur non observé en {(x,z)}')
    return {'part':defn.part_id,'name':defn.description,'bbox':[mn,mx],
            'sampled_sockets':shape.x*shape.z,'sampled_stud_planes':shape.x*shape.z if shape.upper_studs else 0}


def verify(directory,library):
    colors,combos,_=load_catalogue(ROOT/'data'/'raw')
    lib=LDrawLibrary(library)
    recipe_checks={}
    reports={}
    for method in ('flat','stepped','sculpted')+(('sculpted-guided',) if (directory/'sculpted-guided.ldr').exists() else ()):
        scene=json.loads((directory/f'{method}.json').read_text())
        parts=[Placement(**p) for p in scene['parts']]
        proof=audit(parts,combos,scene['dims'])
        if not proof['passed']:
            raise ValueError(proof)
        def signature(p):
            return (p.color,*p.center(),*ROT[p.q],p.part+'.dat')
        from_file=[]
        for ln in (directory/f'{method}.ldr').read_text().splitlines():
            p=ln.split()
            if p and p[0]=='1':
                from_file.append((*map(int,p[1:14]),p[14]))
        if Counter(from_file)!=Counter(map(signature,parts)):
            raise ValueError(f'export diff for {method}')
        with (directory/f'{method}-inventaire.csv').open(encoding='utf-8-sig') as f:
            inv=Counter({(r['ldraw'],int(r['couleur_id'])):int(r['quantite']) for r in csv.DictReader(f)})
        if inv!=Counter((p.part,p.color) for p in parts):
            raise ValueError(f'inventory diff for {method}')
        for p in parts:
            if p.part not in recipe_checks:
                recipe_checks[p.part]=audit_part(lib.load_part(p.part+'.dat'),SHAPES[p.part])
        reports[method]=proof|{'ldr_verified':True,'inventory_verified':True,
                              'mesh_types_verified':len({p.part for p in parts})}
    return {'models':reports,'unique_certificates':recipe_checks,
            'limit':'Measuring a bounded subset of LDraw mesh socket/stud samples plus conservative no-overlap grid; not a physical test.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('model_dir',type=Path)
    p.add_argument('ldraw_path',type=Path)
    a=p.parse_args()
    res=verify(a.model_dir,a.ldraw_path)
    (a.model_dir/'audit-geometries.json').write_text(json.dumps(res,ensure_ascii=False,indent=2))
    print(json.dumps({k:{'pieces':v['pieces'],'formes':v['mesh_types_verified'],'connexes':v['connected'],'sans_collision':v['passed']} for k,v in res['models'].items()},ensure_ascii=False))
