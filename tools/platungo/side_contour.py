"""One witnessed sideways 87087-to-3070b facial extension, or abstain."""
from dataclasses import replace
from collections import Counter
import csv
import json
from pathlib import Path
import sys

from platungo import Placement, SHAPES, ROT, ROOT, allowed, audit, load_catalogue
from snot_probe import prove
from verify_ldraw import LDrawLibrary
from lego_geometry_engine.core import Connector, PartInstance, Transform, find_connections

IDENTITY=(1,0,0,0,1,0,0,0,1)
SIDE=(1,0,0,0,0,-1,0,1,0)


def xf(p, m=IDENTITY):
    return Transform(tuple(tuple((*m[i*3:i*3+3],p[i])) for i in range(3))+((0,0,0,1),))


def xyz(m,p):
    return tuple(sum(m[3*i+j]*p[j] for j in range(3)) for i in range(3))


def compose(a,b):
    return tuple(sum(a[i*3+k]*b[k*3+j] for k in range(3)) for i in range(3) for j in range(3))


def overlap(a,b):
    return all(min(a.maximum[i],b.maximum[i])-max(a.minimum[i],b.minimum[i])>1e-5 for i in range(3))


def find_seat(recipe, library, candidate_xy=None):
    """Replace one existing 1x1 core brick, preserving upper/lower sockets.
    Any nearby part intersecting the conservatively reserved envelope rejects it.
    """
    _,combo,_=load_catalogue(ROOT/'data/raw')
    scene=json.loads(recipe.read_text())
    parts=[Placement(**p) for p in scene["parts"]]
    if not audit(parts,combo,scene["dims"])["passed"]:raise ValueError("base scene did not pass")
    prove(library) # Independent geometry probe of side stud/forward seat.
    lib=LDrawLibrary(library)
    b=lib.load_part('87087.dat')
    t=lib.load_part('3070b.dat')
    b=replace(b,connectors=(*b.connectors,Connector('stud',(0,10,-10),(0,0,-1),('anti_stud',),.1)))
    t=replace(t,connectors=(Connector('anti_stud',(0,8,0),(0,1,0),('stud',),.1),))
    with (ROOT/'data/raw/elements.csv').open(encoding='utf-8-sig',newline='') as f:
        shades={int(r['color_id']) for r in csv.DictReader(f) if r['part_num']=='87087'}
    placements=[]
    loaded={}
    for i,p in enumerate(parts):
        if p.part not in loaded:loaded[p.part]=lib.load_part(p.part+'.dat')
        placements.append(PartInstance(str(i),loaded[p.part],xf(p.center(),ROT[p.q]),p.color))
    tries=0
    for i,p in sorted(enumerate(parts),key=lambda a:(-a[1].layer,a[0])):
        if p.part!='3005' or p.color not in shades or not allowed(combo,'3070b',p.color):
            continue
        if candidate_xy and (p.x,p.z) not in candidate_xy:continue
        origin=p.center()
        for q in range(4):
            tries+=1
            r=ROT[q]
            side_xyz=tuple(a+c for a,c in zip(origin,xyz(r,(0,10,-18))))
            host=PartInstance('host',b,xf(origin,r),p.color)
            tile=PartInstance('tile',t,xf(side_xyz,compose(r,SIDE)),p.color)
            if len(find_connections(host,tile))!=1:continue
            bad=replace(tile,transform=Transform.translation(*xyz(r,(2,0,0))).compose(tile.transform))
            if find_connections(host,bad):raise ValueError("misalignment negative control connects")
            # Substitute leaves the centered vertical stud and socket unchanged.
            orig_hits={j for j,o in enumerate(placements) if j!=i and find_connections(placements[i],o)}
            new_hits={j for j,o in enumerate(placements) if j!=i and find_connections(host,o)}
            if not orig_hits or not orig_hits.issubset(new_hits):continue
            if any(j!=i and overlap(tile.bbox,o.bbox) for j,o in enumerate(placements)):continue
            # 87087 extends only along the verified side-stud envelope outside
            # its original brick body. That extension lies entirely in the
            # already protected tile envelope; its standard top stud is unchanged.
            old=placements[i].bbox
            if not all(min(old.minimum[k],tile.bbox.minimum[k])<=host.bbox.minimum[k]+1e-5 and
                       max(old.maximum[k],tile.bbox.maximum[k])>=host.bbox.maximum[k]-1e-5 for k in range(3)):continue
            return p,q,side_xyz,compose(r,SIDE),{"tries":tries,"vertical_connections_preserved":len(orig_hits),
                                                "tile_host_joint":1,"negative_offset_ldu":2,
                                                "overlap_with_other_mesh_envelopes":0}
    return None


def emit(recipe,library,out,candidate_xy=None):
    seat=find_seat(recipe,library,candidate_xy)
    if seat is None:
        return None
    p,q,xz,m,proof=seat
    def line(color,pos,m,part):
        return ' '.join(map(str,(1,color,*pos,*m,part+'.dat')))
    inp=recipe.with_suffix('.ldr').read_text().splitlines()
    ref=line(p.color,p.center(),ROT[p.q],p.part)
    if inp.count(ref)!=1:raise ValueError("could not uniquely identify brick to replace")
    j=inp.index(ref)
    inp[j:j+1]=[line(p.color,p.center(),ROT[q],'87087'),line(p.color,xz,m,'3070b')]
    target=Path(out)
    target.write_text('\n'.join(inp)+'\n')
    count=Counter((k[-1][:-4],int(k[1])) for row in inp if (k:=row.split()) and k[0]=='1')
    with target.with_name(target.stem+'-inventaire.csv').open('w',newline='',encoding='utf-8-sig') as file:
        w=csv.writer(file)
        w.writerow(('ldraw','couleur_id','quantite'))
        w.writerows((p,c,n) for (p,c),n in sorted(count.items()))
    proof=proof|{"cell":[p.x,p.z],"layer":p.layer,"quarter_turn":q,"body":'87087',"insert":'3070b',
                 "total_pieces":sum(count.values()),"physical_load_verified":False}
    target.with_suffix('.json').write_text(json.dumps(proof,indent=2))
    return proof


if __name__=='__main__':
    args=sys.argv[1:]
    print(emit(*map(Path,args[:3]),{tuple(map(int,t.split(','))) for t in args[3:]} or None))
