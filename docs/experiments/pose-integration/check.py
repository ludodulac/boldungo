"""Check integration reports generated from Blender's actual scene and two poses."""
import json
from pathlib import Path
import math
import sys

east,seams=map(lambda p:json.loads(Path(p).read_text()),sys.argv[1:])
assert east['input_sha256']==seams['input_sha256']
assert math.isclose(east['similarity']['scale'],seams['similarity']['scale'],abs_tol=1e-10)
assert east['module_mesh_count']==seams['module_mesh_count']
for model in (east,seams):
    assert model['stairs']=={'Marche basse':7,'Marche haute':9}
    assert model['east_corner_gap']==0
    assert model['mouth_center_ray']['object']=='Porte en retrait'
    assert model['southern_face_ray']['object']=='Jambage extérieur'
    assert all(v['axis_aligned_clearance']<=.001 for v in model['drawings_contacts'].values())
assert abs(seams['upper_access_center_x_residual'])<.001 < abs(east['upper_access_center_x_residual'])
assert abs(seams['upper_threshold_height_residual'])<=.025
print('Même module, deux montages, 4 contacts, 2 rayons et raccords de seuil vérifiés.')
