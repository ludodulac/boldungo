import numpy as np
from terrain_project import projection,run
from proportions import scale_envelope
from facade_height_check import report

def test_direction_depends_on_grade_not_picture_horizontal():
    K=np.eye(3);h=np.array([1.,0.,1.]);u=np.array([0.,-1.,0.]);a=[0.,.5]
    assert np.abs(projection(a,h,u,0.,K)@np.array([.5,.25,1.]))<1e-8
    assert np.abs(projection(a,h,u,.25,K)@np.array([.5,.125,1.]))<1e-8

def test_photo_reports_sensitive_and_keeps_flat_candidate():
    r=run()
    assert sum(r['winning_slopes'].values())==45
    assert len(r['winning_slopes'])>1 and '0.0' in r['winning_slopes']
    assert r['nominal_angle_not_certified']

def test_scene_only_stairs_cannot_narrow_estimate():
    out=scale_envelope([('width',1,5,8,True),('window',1,6,9,True),('stairs',1,100,200,False)])
    assert out['common_scale_band']==(6,8) and not out['calibrated']

def test_right_window_validation_survives_corner_alternatives():
    r=report()
    assert all(b<a for a,b in r['right_sill_and_head']['before_after_pp'])
    assert all(b==a for a,b in r['middle_row_not_modified']['before_after_pp'])
