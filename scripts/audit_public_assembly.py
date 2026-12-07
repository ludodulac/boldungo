"""Small public transfer control for evidence-gated architectural assemblies.

Regions are read manually from the credited source photographs and do not
train a detector. Runs offline; no image files are added to the repository.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

SOURCES = {
    'passage': ('https://www.geograph.org.uk/photo/1594755', 'Lairich Rig, CC BY-SA 2.0'),
    'kilmahew-overview': ('https://www.geograph.org.uk/photo/1594750', 'Lairich Rig, CC BY-SA 2.0'),
    'fleckenstein': (
        'https://commons.wikimedia.org/wiki/File:Outside_staircase_of_Château_du_Fleckenstein_01.jpg',
        'Nemracc, CC BY-SA 4.0'),
}
SIZE = {'passage': (640, 480), 'fleckenstein': (450, 600), 'kilmahew-overview': (480, 640)}
REGIONS = {
    'passage': {
        'foreground_masonry': (484, 245, 551, 313),
        'mouth_shadow': (393, 147, 452, 169),
        'receding_side': (400, 252, 441, 299),
        'background_visible': (346, 174, 362, 213),
        'architectural_witness': (383, 186, 407, 274),
    },
    'fleckenstein': {
        'foreground_masonry': (154, 96, 220, 147),
        'mouth_shadow': (221, 193, 244, 225),
        'receding_side': (182, 288, 228, 338),
        'background_visible': (248, 324, 274, 365),
        'architectural_witness': (218, 443, 290, 495),
        'dark_side_unknown': (51, 72, 75, 110),
    },
}
# Top edge of the visible opening. Values are the same fixed normalisation
# at every scale. Every second sample is reserved, not used to fit profiles.
TRACES = {
    'passage': [(339,145),(355,137),(373,126),(390,123),(407,123),(422,124),(439,129),(453,136),(468,145)],
    'fleckenstein': [(162,164),(172,159),(183,155),(195,153),(206,152),(217,153),(227,156),(238,162),(249,168)],
}


def _image(path, name):
    with Image.open(path) as raw:
        return ImageOps.exif_transpose(raw).convert('RGB').resize(SIZE[name], Image.Resampling.LANCZOS)


def classify(*, near_envelope: bool, side_recedes: bool, background_distinct: bool,
             separate_scene_witness: bool):
    """Distinguish inner face, a deeper view and a supported exit assertion."""
    if not near_envelope:
        return 'unresolved'
    if not side_recedes:
        return 'front_face_or_opening_unresolved'
    if background_distinct and separate_scene_witness:
        return 'continued_void_supported_size_unknown'
    return 'near_void_supported_far_end_unknown'


def fit_arch(points):
    """A local image-space profile check, not an arch radius/3D geometry."""
    x,y = np.asarray(points, dtype=float).T
    if len(x) < 7 or len(np.unique(x))!=len(x) or not np.isfinite(x+y).all():
        raise ValueError('Need seven distinct finite horizontal witness coordinates')
    x = (x - np.mean(x)) / np.ptp(x)
    fit = np.arange(len(x)) % 2 == 0
    return {f'{label}_held_median_px': float(np.median(np.abs(
        np.polyval(np.polyfit(x[fit],y[fit],degree),x[~fit]) - y[~fit])))
            for label, degree in [('horizontal',0),('straight',1),('arch',2)]}


def audit(directory):
    report={'scope':'public photograph controls; no metric dimensions or safety claims', 'cases':{}}
    for name in ('passage','fleckenstein'):
        path=directory / f'{name}.jpg'
        frame=_image(path,name)
        lum=np.asarray(frame.convert('L'))
        median={k:float(np.median(lum[y0:y1,x0:x1])) for k,(x0,y0,x1,y1) in REGIONS[name].items()}
        # Category judgments by visual read; brightness numbers only illustrate
        # why a darkness/brightness-alone test cannot separate the hypotheses.
        second_view = name=='passage'
        witnesses=dict(near_envelope=True,side_recedes=True,background_distinct=True,
                       separate_scene_witness=second_view)
        row={'source':SOURCES[name][0], 'credit':SOURCES[name][1],
             'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
             'intensity_medians_not_depth':median,'profile':fit_arch(TRACES[name]),
             'witnesses':witnesses, 'hypothesis':classify(**witnesses),
             'with_far_witness_hidden':classify(**dict(witnesses,background_distinct=False)),
             'dark_patch_alone':classify(near_envelope=False,side_recedes=False,
                 background_distinct=False,separate_scene_witness=False),
             'metric_depth_known':False, 'access_or_safety_confirmed':False}
        if second_view:
            overview=(directory/'kilmahew-overview.jpg')
            _image(overview,'kilmahew-overview')
            row['context_view']={'source':SOURCES['kilmahew-overview'][0],
                'sha256':hashlib.sha256(overview.read_bytes()).hexdigest(),
                'role':'exterior stair and enclosing masonry; does not show both ends of the passage',
                'independent_source_description':'photographer identifies western entrance beyond the passage roof'}
        else:
            row['scope_note']='Stair approaches dark covered zone; distant light and railing do not establish exit geometry. Dark zone to the left remains unclassified.'
        report['cases'][name]=row
    return report


def render(directory, path):
    board=Image.new('RGB',(1260,610),'#162032')
    d=ImageDraw.Draw(board)
    large=ImageFont.truetype('DejaVuSans-Bold.ttf',23)
    small=ImageFont.truetype('DejaVuSans.ttf',14)
    d.text((24,12),'Contrôles publics : une ombre ne suffit pas à reconnaître un passage',font=large,fill='white')
    for name,x in (('passage',20),('fleckenstein',680)):
        im=_image(directory/f'{name}.jpg',name)
        zones=ImageDraw.Draw(im)
        for key,b in REGIONS[name].items():
            color={'background_visible':'#7ae995','architectural_witness':'#55e4f0','dark_side_unknown':'#d6a5ff'}.get(key,'#ffe05c')
            zones.rectangle(b,outline=color,width=3)
        for j,(tx,ty) in enumerate(TRACES[name]):
            color='#ff706d' if j%2 else '#60adff'
            zones.ellipse((tx-3,ty-3,tx+3,ty+3),fill=color)
        im.thumbnail((620,497),Image.Resampling.LANCZOS)
        board.paste(im,(x,52))
        title='Kilmahew : vide continu étayé, profondeur inconnue' if name=='passage' else 'Fleckenstein : sous-face visible, sortie non validée'
        d.text((x,552),title,fill='white',font=small)
        d.text((x,576),SOURCES[name][1],fill='#d4daf4',font=small)
    board.save(path,quality=89)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-dir',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--board',type=Path)
    p=parser.parse_args()
    p.out.write_text(json.dumps(audit(p.public_dir),indent=2,ensure_ascii=False)+'\n')
    if p.board is not None:
        render(p.public_dir,p.board)


if __name__=='__main__':
    main()
