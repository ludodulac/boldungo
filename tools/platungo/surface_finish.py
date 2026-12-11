"""Re-cover newly exposed rear seats without moving any sculptural section."""
import json
from pathlib import Path
import sys
import numpy as np
from platungo import ROOT, Placement, SHAPES, ROT, allowed, load_catalogue
from sculpt_search import LDrawLibrary, Piece, bbox_mesh, export, overlap, EPS
from verify_ldraw import audit_part


def read_ldr(path):
    parts=[]
    for row in path.read_text().splitlines():
        p=row.split()
        if not p or p[0]!='1':continue
        parts.append(Piece(p[14][:-4],int(p[1]),tuple(map(float,p[2:5])),tuple(map(float,p[5:14]))))
    return parts


def finish(lib, base_model, composed, target):
    base=[Placement(**p) for p in json.loads(base_model.read_text())['parts']]
    pieces=read_ldr(composed)
    if len(pieces)<len(base):raise ValueError('not the same assembly')
    growing=[]
    _,combos,_=load_catalogue(ROOT/'data/raw')
    fixed=np.asarray([bbox_mesh(lib,p) for p in pieces])
    low,high=fixed[:,0,:],fixed[:,1,:]
    stats={'original_parts':len(pieces),'new_caps':0,'closed_studs':0,'captured_seat_sets':0}
    seen=set()
    for i,old in enumerate(base):
        actual=pieces[i]
        if (actual.colour,actual.position,actual.rotation)!=(old.color,old.center(),tuple(ROT[old.q])):
            raise ValueError(f'not a same-geometric-seat substitution at {i}')
        if actual.part==old.part:continue
        sh=SHAPES[actual.part]
        px,pz=sh.extent(old.q)
        if not sh.upper_studs or (px,pz)!=old.size() or sh.layers!=SHAPES[old.part].layers:
            raise ValueError(f'not a valid exposed base at {i}')
        stats['captured_seat_sets']+=1
        zone={(old.x+j,old.z+k) for j in range(px) for k in range(pz)}
        layer=old.layer+sh.layers
        for x,z in sorted(zone):
            if (x,z) not in zone:continue
            for part,q in [('3068b',0),('2431',0),('2431',1),('3069b',0),('3069b',1),('3070b',0)]:
                if not allowed(combos,part,actual.colour):continue
                spec=SHAPES[part]
                a,b=spec.extent(q)
                cells={(x+j,z+k) for j in range(a) for k in range(b)}
                if not cells<=zone:continue
                place=Placement(part,actual.colour,x,z,layer,q,'finition')
                cap=Piece(part,place.color,place.center(),tuple(ROT[q]))
                lo,hi=bbox_mesh(lib,cap)
                bad=np.minimum(high,hi)-np.maximum(low,lo)
                hits=np.all(bad>EPS,axis=1)
                # Own intentional vertical stud contact only. All other
                # areas, including angled assemblies, reserve their boxes.
                if bad[i,1]<=4+EPS:hits[i]=False
                if hits.any() or any(overlap((lo,hi),b) for b in growing):continue
                if part not in seen:
                    audit_part(lib.load_part(part+'.dat'),spec)
                    seen.add(part)
                pieces.append(cap)
                growing.append((lo,hi))
                zone-=cells
                stats['new_caps']+=1
                stats['closed_studs']+=len(cells)
                break
    export(target,pieces)
    stats['total_parts']=len(pieces)
    (target.with_name('finition.json')).write_text(json.dumps(stats,indent=2))
    print(stats)


if __name__=='__main__':
    lib,base,model,out=map(Path,sys.argv[1:])
    finish(LDrawLibrary(lib),base,model,out)
