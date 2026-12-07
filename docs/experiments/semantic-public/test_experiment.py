import numpy as np
from experiment import planes,write_obj

def test_observed_levels_and_wall_export_are_distinct(tmp_path):
    r=np.random.default_rng(42)
    ground=np.c_[r.uniform(-5,5,(350,2)),np.zeros(350)]
    terrace=np.c_[r.uniform(-2,2,(160,2)),np.full(160,2.)]
    wall=np.c_[r.uniform(-3,3,200),np.full(200,2.),r.uniform(0,4,200)]
    objs,_=planes(np.r_[ground,terrace,wall],np.array([[2,2,6]]),camera_up=[0,0,1.])
    assert {'ground_candidate','raised_horizontal_candidate','wall_candidate'} <= {o['role'] for o in objs}
    path=tmp_path/'editable.obj'
    write_obj(path,objs)
    content=path.read_text().splitlines()
    assert sum(line.startswith('o ') for line in content)==len(objs)
    assert sum(line.startswith('f ') for line in content)==len(objs)
    assert all(o['support']>=45 and o['rms_relative']<.02 for o in objs)

def test_vertical_plane_alone_is_not_labeled_ground():
    r=np.random.default_rng(7)
    wall=np.c_[r.uniform(-3,3,180),np.ones(180),r.uniform(0,4,180)]
    objs,_=planes(wall,np.array([[2,2,6]]),camera_up=[0,0,1.])
    assert all(o['role']!='ground_candidate' for o in objs)
