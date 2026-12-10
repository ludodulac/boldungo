"""LDraw two-stud bracket bench; larger footprint kept out of the face."""
from dataclasses import replace
import argparse
import csv
import json
from pathlib import Path
from platungo import ROOT, SHAPES
from verify_ldraw import LDrawLibrary, audit_part
from side_contour import xf, SIDE, overlap
from lego_geometry_engine.core import Connector, PartInstance, Transform, find_connections, _ray_triangle_distance


def run(library):
    lib=LDrawLibrary(library)
    b,t,p=(lib.load_part(v+'.dat') for v in ('99781','3069b','3023b'))
    audit_part(t,SHAPES['3069b']);audit_part(p,SHAPES['3023b'])
    def first(x,y):
        return min((d for tri in b.triangles if (d:=_ray_triangle_distance((x+.001,y+.001,-21),(0,0,1),tri)) is not None),
                   default=float('inf'))
    for x in (-10,10):
        if not all(abs(first(x+dx,10+dy)-3)<.003 for dx,dy in [(5,0),(-5,0),(0,5),(0,-5)]):
            raise ValueError('missing bracket crown')
        if not all(abs(first(x+dx,10+dy)-7)<.003 for dx,dy in [(8,0),(-8,0),(0,8),(0,-8)]):
            raise ValueError('unexpected bracket mating plane')
    host=replace(b,connectors=tuple(c for x in (-10,10) for c in (
        Connector('stud',(x,10,-14),(0,0,-1),('anti_stud',),.1),
        Connector('anti_stud',(x,4,0),(0,1,0),('stud',),.1))))
    tile=replace(t,connectors=tuple(Connector('anti_stud',(x,8,0),(0,1,0),('stud',),.1) for x in (-10,10)))
    host=PartInstance('bracket',host,xf((0,0,0)),15)
    tile=PartInstance('tile',tile,xf((0,10,-22),SIDE),19)
    base=PartInstance('base',p,xf((0,4,0)),0)
    if len(find_connections(host,tile))!=2 or len(find_connections(base,host))!=2:
        raise ValueError('wrong number of bracket connections')
    bad=replace(tile,transform=Transform.translation(2,0,0).compose(tile.transform))
    if find_connections(host,bad) or overlap(base.bbox,tile.bbox):
        raise ValueError('bracket seating negative control failed')
    with (ROOT/'data/raw/elements.csv').open(encoding='utf-8-sig',newline='') as f:
        ids={(r['part_num'],int(r['color_id'])) for r in csv.DictReader(f) if r['part_num'] in ('99781','3069b','3023')}
    if not {('99781',15),('3069b',19),('3023',0)}.issubset(ids):
        raise ValueError('bench color mismatch')
    return '''0 PLATUNGO - independent bracket contour bench
1 0 0 4 0 1 0 0 0 1 0 0 0 1 3023b.dat
1 15 0 0 0 1 0 0 0 1 0 0 0 1 99781.dat
1 19 0 10 -22 1 0 0 0 0 -1 0 1 0 3069b.dat
''',dict(side_connections=2,seating_connections=2,negative_2_ldu=True,physical_test=False,integrated=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('library',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();ldr,proof=run(a.library)
    a.out.with_suffix('.ldr').write_text(ldr);a.out.with_suffix('.json').write_text(json.dumps(proof,indent=2));print(proof)
