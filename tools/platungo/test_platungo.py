import numpy as np
from tools.platungo.platungo import Placement, SHAPES, audit, build, ldraw, load_catalogue, ROOT, allowed


def catalogue():
    return load_catalogue(ROOT/'data'/'raw')[1]


def test_three_methods_and_frame_bridge_all_root_plate_seams():
    combo=catalogue()
    colour=np.full((12,12),78,dtype=int)
    colour[:,6:]=1
    zone=np.full_like(colour,'sujet',dtype='<U8')
    zone[:,6:]='fond'
    edge=np.full_like(colour,True,dtype=bool)
    results={}
    for method in ('flat','stepped','sculpted'):
        model=build(colour,zone,edge,combo,method)
        result=audit(model,combo,(16,16))
        assert result['passed']
        assert result['pieces']==result['connected']
        assert result['seam_bridges']>=3
        assert sum(l.startswith('1 ') for l in ldraw(model,'test').splitlines())==result['pieces']
        results[method]=result
    assert results['stepped']['art_above_backing_mm']>results['flat']['art_above_backing_mm']
    assert 'pente courbe' in results['sculpted']['families']


def test_negative_reject_overlaps_and_disconnected_floating_stud():
    combo=catalogue()
    base=Placement('41539',0,0,0,0,0,'fond-8x8')
    tile=Placement('3070b',15,1,1,1,0,'surface')
    overlap=Placement('3070b',15,1,1,1,0,'duplicate')
    floating=Placement('3070b',15,1,1,3,0,'floating')
    assert audit([base,tile],combo,(8,8))['passed']
    q=audit([base,tile,overlap,floating],combo,(8,8))
    assert not q['passed']
    assert any('chevauche' in e for e in q['errors'])
    assert any('sans tenon' in e for e in q['errors'])


def test_negative_caps_do_not_provide_studs():
    combo=catalogue()
    parts=[Placement('41539',0,0,0,0,0,'fond-8x8'),
           Placement('3070b',15,1,1,1,0,'surface'),
           Placement('3070b',15,1,1,2,0,'illegal tile on tile')]
    assert not audit(parts,combo,(8,8))['passed']


def test_render_and_inventory_share_part_color_whitelist():
    combo=catalogue()
    assert allowed(combo,'3023b',0)  # LDraw alias to Rebrickable 3023
    assert not allowed(combo,'41539',92)
    assert SHAPES['11477'].extent(0)==(1,2)
    assert SHAPES['11477'].extent(1)==(2,1)
