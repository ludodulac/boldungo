"""Small geometry checks for pairs_run.py (no weights or photographs)."""
import unittest
from pairs_run import calibrated, pose_error, point_matches
import numpy as np


class ReconstructionProbeTests(unittest.TestCase):
    def test_exact_epipolar_geometry(self):
        k=np.array([[400.,0.,200.],[0.,400.,150.],[0.,0.,1.]])
        P=k@np.c_[np.eye(3),np.zeros(3)]
        Q=k@np.c_[np.eye(3),np.array([-2.,0.,0.])]
        world=np.array([[1.,0.,20.,1.],[2.,4.,5.,1.]])
        a=world@P.T;b=world@Q.T
        a/=a[:,2:];b/=b[:,2:]
        F=calibrated(P,Q)
        np.testing.assert_allclose(np.einsum('ij,jk,ik->i',b,F,a),0,atol=1e-8)
        self.assertEqual(pose_error(np.eye(3),np.zeros(3),np.eye(3),np.array([2.,0.,0.]),P,Q),
                         {'rotation_deg':0.,'baseline_direction_deg':0.})
        self.assertEqual(pose_error(np.eye(3),np.zeros(3),np.eye(3),np.array([-2.,0.,0.]),P,Q)
                         ['baseline_direction_deg'],180.)

    def test_reciprocal_matches_keep_grid_coordinates(self):
        x=np.array([[[0.,0.,1.],[1.,0.,2.]],[[0.,1.,3.],[1.,1.,4.]]])
        y=x[:,::-1]
        conf=np.ones((2,2))*3
        np.testing.assert_equal(point_matches(x,conf,y,conf),[[0,0,1,0],[1,0,0,0],[0,1,1,1],[1,1,0,1]])


if __name__=='__main__':unittest.main()
