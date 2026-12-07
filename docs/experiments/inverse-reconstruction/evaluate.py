"""Reproducible cue fusion and projection check on the three local render logs.
Run with PYTHONPATH=backend python .../evaluate.py REF OUT_A OUT_B.
"""
from dataclasses import asdict
import json
from pathlib import Path
import sys
from brickhouse.vision.inverse_evidence import Cue, assess_feature
from brickhouse.vision.solid_void import corner_order_residual

here = Path(__file__).parent
cue_fixture = json.loads((here / 'photo-cues.json').read_text())
w = cue_fixture['p3_relative_x_px']
observed_fraction = ((w['post_axis_high'] - w['start_fascia']) /
                     (w['front_end_fascia'] - w['start_fascia']))
tol = w['mark_tolerance']
obs_window = [(w['post_axis_high'] - w['start_fascia'] - 2*tol) /
              (w['front_end_fascia'] - w['start_fascia'] + 2*tol),
              (w['post_axis_high'] - w['start_fascia'] + 2*tol) /
              (w['front_end_fascia'] - w['start_fascia'] - 2*tol)]
answer = {
    'notes': ['Hand labels, same views cannot serve as new independent holdout.',
              'Relative image x fractions, not 3D measures or lens-calibrated.'],
    'features': {
        key: {k: asdict(v) for k, v in assess_feature(Cue(*cue) for cue in cues).items()}
        for key, cues in cue_fixture['evidence'].items()
    },
    'observed_post_p3_fascia_fraction': round(observed_fraction,3),
    'conservative_image_fraction_window': [round(x,3) for x in obs_window],
    'rendered': {}
}
for model, folder in zip(('owner_reference', 'photo_a', 'photo_b'), sys.argv[1:], strict=True):
    points = json.loads((Path(folder) / 'projection.json').read_text())
    p = points['p3']
    x0, x1 = p['deck_start'][0], p['deck_corner'][0]
    fraction = (p['post'][0] - x0) / (x1 - x0)
    answer['rendered'][model] = {
        'p3_post_fascia_fraction': round(fraction,3),
        'p3_edge_return_x_sign': 1 if p['deck_host'][0] > x1 else -1,
        'in_coarse_observed_fraction_window': obs_window[0] <= fraction <= obs_window[1],
        'p4p5_order': {
            view: corner_order_residual(cue_fixture['ordered_jamb_minus_corner_in_image_width'][view],
                points[view.lower()]['jamb'][0] - points[view.lower()]['corner'][0], uncertainty=.02)
            for view in ('P4', 'P5')
        },
    }
print(json.dumps(answer,indent=2,ensure_ascii=False))
