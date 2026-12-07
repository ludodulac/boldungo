"""Re-run the same photo anchor perturbations, without opening any owner file."""
import json
from facade_scale import estimate, rectified_deltas

# P1 corners: eave/wall, then plinth/paving at base; shrubby right foot is uncertain.
# P3 bottom left is occluded; these counterfactual corners bound the assumed ground continuation.
P1 = [
    [(29,384),(455,352),(454,752),(7,733)],
    [(31,378),(452,353),(460,765),(10,745)],
    [(24,389),(460,346),(446,740),(5,719)],
]
P3 = [
    [(495,75),(967,57),(971,565),(467,561)],
    [(485,77),(967,53),(973,590),(449,581)],
    [(503,72),(966,65),(966,546),(467,544)],
]
P1_SEG = {
    'window_left_width': (0,(101,431),(165,428)),
    'window_right_width': (0,(305,417),(375,413)),
    'door_width': (0,(289,655),(386,655)),
    'window_left_height': (1,(134,395),(129,472)),
    'door_height': (1,(337,654),(335,761)),
    'upper_to_middle_window_head': (1,(338,377),(336,518)),
}
P2 = [
  [(73,11),(431,311),(433,743),(70,869)],
  [(74,-8),(433,317),(429,754),(69,892)],
  [(72,25),(427,305),(436,736),(72,845)],
]
P2_SEG = {'upper_window_height': (1,(356,279),(357,400)),
          'upper_window_width': (0,(337,280),(367,309))}
P2_PRIOR={'upper_window_height':('fenêtre verticale',1.05,1.70),
          'upper_window_width':('fenêtre verticale',.65,1.20)}
P3_SEG = {'upper_window_width': (0,(523,163),(580,158)),
          'upper_window_height': (1,(553,114),(550,201))}
# Broad modeling priors in metres, not regulatory minima or measurements.
P1_PRIOR = {
    'window_left_width': ('fenêtres',.85,1.45),
    'window_right_width': ('fenêtres',.85,1.45),
    'door_width': ('porte double vitrée',1.25,1.85),
    'window_left_height': ('fenêtres',1.05,1.60),
    'door_height': ('porte double vitrée',1.85,2.25),
    'upper_to_middle_window_head': ('écart entre niveaux',2.30,3.10),
}
P3_PRIOR={'upper_window_width':('fenêtre verticale',.75,1.20),
          'upper_window_height':('fenêtre verticale',1.20,1.80)}
if __name__ == '__main__':
    print(json.dumps({tag:{'scale_estimates':estimate(c,s,p),
                           'nominal_rectified_fractions':rectified_deltas(c[0],s)}
                      for tag,c,s,p in [('P1',P1,P1_SEG,P1_PRIOR),('P2',P2,P2_SEG,P2_PRIOR),('P3',P3,P3_SEG,P3_PRIOR)]},
                     ensure_ascii=False,indent=2))
