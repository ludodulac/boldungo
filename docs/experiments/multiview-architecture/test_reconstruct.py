from pathlib import Path
import tempfile
import unittest

import numpy as np
from reconstruct import HOLD, K, epi, extend_outer_foot, export_portal, portal, project, skew, triangulate


class PortalTest(unittest.TestCase):
    def setUp(self):
        self.k=K(900)
        self.r=np.eye(3)
        self.t=np.array([.15,0.,0.])
        self.obj=portal([.9,1.9,.18,.7,.8])+[.2,-1.,4.]

    def test_exact_triangulation(self):
        qa=project(self.k,self.obj)
        qb=project(self.k,self.obj,self.r,self.t)
        np.testing.assert_allclose(triangulate(self.k,self.r,self.t,qa,qb),self.obj,atol=1e-8)
        f=np.linalg.inv(self.k).T@skew(self.t)@self.r@np.linalg.inv(self.k)
        np.testing.assert_allclose(epi(f,qa,qb),0.,atol=1e-8)

    def test_one_view_support_height_correction_preserves_other_vertices(self):
        truth=self.obj.copy()
        truth[HOLD]+=.075*(self.obj[2]-self.obj[0])
        origin=project(self.k,truth)[HOLD]
        new,delta=extend_outer_foot(self.obj,self.k,origin)
        self.assertAlmostEqual(delta,.075,places=5)
        np.testing.assert_allclose(np.delete(new,HOLD,axis=0),np.delete(self.obj,HOLD,axis=0))
        np.testing.assert_allclose(project(self.k,new,self.r,self.t)[HOLD],
                                   project(self.k,truth,self.r,self.t)[HOLD],atol=.001)

    def test_export_is_editable_shell_not_an_invented_room(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'portal.obj'
            export_portal([.9,1.9,.18,.7,.8],-1,p,.05)
            out=p.read_text()
        self.assertEqual(out.count('\no '),3)
        self.assertEqual(out.count('\nf '),3)
        self.assertNotIn('porte',out)
        self.assertIn('base_provisoire',out)


if __name__ == '__main__':
    unittest.main()
