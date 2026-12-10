"""Small independent SNOT witness: exact side stud to tile, never a portrait exporter."""
from dataclasses import replace
import argparse
import json
from pathlib import Path
import sys

from platungo import ROOT,load_catalogue,allowed
from verify_ldraw import audit_part
from platungo import SHAPES
sys.path.insert(0,str(ROOT/'lego_geometry_engine'/'src'))
from lego_geometry_engine.library import LDrawLibrary
from lego_geometry_engine.core import Connector,PartInstance,Transform,find_connections,_ray_triangle_distance


def prove(library):
    # The official 87087 geometry has side stud2a.dat centred on
    # (0,10,-10), pointing along -Z. Confirm selected annular surface
    # samples and a seat on the front plane outside the stud rim.
    l=LDrawLibrary(library); b=l.load_part('87087.dat'); t=l.load_part('3070b.dat'); p=l.load_part('3022.dat')
    audit_part(t,SHAPES['3070b'])
    def first(x,y):
        ds=(_ray_triangle_distance((x+.001,y+.001,-15.),(0,0,1),q) for q in b.triangles)
        return min((d for d in ds if d is not None),default=float('inf'))
    if not all(abs(first(x,y)-1.)<.003 for x,y in [(5,10),(-5,10),(0,5),(0,15)]):
        raise ValueError('side stud crown not found in LDraw file')
    if not all(abs(first(x,y)-5.)<.003 for x,y in [(8,10),(-8,10),(0,2),(0,18)]):
        raise ValueError('seat not found in LDraw file')
    studs=tuple(x for x in b.connectors if x.type=='anti_stud')
    b=replace(b,connectors=(*studs,Connector('stud',(0,10,-10),(0,0,-1),('anti_stud',),.1)))
    t=replace(t,connectors=(Connector('anti_stud',(0,8,0),(0,1,0),('stud',),.1),))
    base=PartInstance('base',p,Transform.translation(10,-8,10),0)
    host=PartInstance('side-stud brick',b,Transform.translation(0,-32,0),15)
    tile=PartInstance('tile',t,Transform(((1,0,0,0),(0,0,-1,-22),(0,1,0,-18),(0,0,0,1))),4)
    bad=replace(tile,transform=Transform.translation(2,0,0).compose(tile.transform))
    if not find_connections(base,host) or len(find_connections(host,tile))!=1 or find_connections(host,bad):
        raise ValueError('SNOT connector negative/positive control failed')
    # Before seating, neither tile body nor backing lies in the volume
    # behind the mating plane; only the stud enters the probed cavity.
    if abs(tile.bbox.maximum[2]+10.)>.001 or tile.bbox.minimum[1]<host.bbox.minimum[1] or tile.bbox.maximum[1]>base.bbox.minimum[1]+.001:
        raise ValueError('unplanned protrusion touches backing')
    C,A,_=load_catalogue(ROOT/'data'/'raw')
    if any((part,col) not in A for part,col in [('3022',0),('3070b',4)]):
        raise ValueError('no base or tile production colour')
    # Independent host color evidence: this shape deliberately excluded from
    # portrait packing; check the same local dataset without mutating SHAPES.
    import csv
    with (ROOT/'data'/'raw'/'elements.csv').open(encoding='utf-8-sig',newline='') as f:
        if not any(row['part_num']=='87087' and row['color_id']=='15' for row in csv.DictReader(f)):
            raise ValueError('no documented host colour')
    return '0 PLATUNGO - SNOT witness; not part of portraits\n' + '\n'.join([
        '1 0 10 -8 10 1 0 0 0 1 0 0 0 1 3022.dat',
        '1 15 0 -32 0 1 0 0 0 1 0 0 0 1 87087.dat',
        '1 4 0 -22 -18 1 0 0 0 0 -1 0 1 0 3070b.dat',
    ])+'\n',dict(seating='87087 stud at 0,10,-10 receives rotated 3070b',
                  connections=2,negative_2_ldu_misalignment=True,wall_load_verified=False,
                  scope='one offset-free socket; no sideways placement in the artwork')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('library',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();ldr,results=prove(a.library)
    a.out.with_suffix('.ldr').write_text(ldr)
    a.out.with_suffix('.json').write_text(json.dumps(results,indent=2))
    print(results)
