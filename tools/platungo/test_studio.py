import numpy as np
from PIL import Image,ImageDraw

# CLI modules accept direct imports for standalone execution.
from tools.platungo import platungo
import sys
sys.modules.setdefault('platungo',platungo)
from tools.platungo.studio import trace_accents,infer,make_style
from tools.platungo.platungo import SHAPES,Placement,audit,load_catalogue,rotate_cell,ROOT


def synthetic_portrait():
    a=Image.new('RGB',(520,360),(55,135,205))
    d=ImageDraw.Draw(a);d.ellipse((125,51,415,325),fill=(234,187,147))
    for x,z in [(222,136),(315,133)]:
        d.ellipse((x-13,z-11,x+13,z+11),fill=(245,244,238))
        d.ellipse((x-4,z-4,x+4,z+4),fill=(38,33,40))
    d.ellipse((235,193,308,242),fill=(241,239,231))
    return np.asarray(a,dtype=float),a


def test_trace_accent_has_no_fixed_coordinates():
    rgb,_=synthetic_portrait()
    for data,target in ((rgb,[(222,136),(315,133)]),(rgb[:,::-1],[(519-315,133),(519-222,136)])):
        q=trace_accents(data)
        assert len(q)==2
        p=sorted((round(r['x']*520),round(r['z']*360)) for r in q)
        assert p==target


def test_plain_image_does_not_invent_accent():
    rgb=np.broadcast_to(np.array([72,137,231],dtype=float),(360,520,3)).copy()
    assert trace_accents(rgb)==[]


def test_angular_mating_uses_three_certified_socket_locations_and_translates():
    p=Placement('14719',0,2,2,3,1,'forme-diagonale')
    q=Placement('35787',0,2,2,3,1,'forme-diagonale')
    assert SHAPES['14719'].extent(1)==(2,2)
    assert len(set(SHAPES['14719'].contacts(1)))==3
    assert (1,0) not in set(SHAPES['14719'].contacts(1))
    assert p.center()==(q.center()[0]-10,q.center()[1],q.center()[2]+10)


def test_same_image_three_geometries_without_manual_annotation(tmp_path):
    _,im=synthetic_portrait()
    image=tmp_path/'test.png';im.save(image)
    C,A,_=load_catalogue(ROOT/'data'/'raw')
    c,roles,eye,accents,fg,edge,*_=infer(image,28,20,C,A)
    assert len(accents)==2
    results=[]
    for style in ('lisse','texture','sculpture'):
        parts,depth=make_style(c,roles,eye,accents,fg,edge,A,style)
        proof=audit(parts,A,(32,24))
        assert proof['passed']
        assert sum(p.role=='incrustation' for p in parts)==2
        results.append((depth,proof))
    assert len({x.tobytes() for x,_ in results})==3
    assert results[2][1]['art_above_backing_mm'] > results[0][1]['art_above_backing_mm']
