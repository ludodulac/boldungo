"""Small reusable geometry checks independent of downloaded photographs."""
import cv2,numpy as np,pytest
from fit import fit,ray
from stereo import project
from check import project as camera_project
def test_guarded_plane_rejects_outliers():
 rng=np.random.default_rng(7)
 pts=rng.normal(size=(500,3));pts[:,2]=rng.normal(3,.003,500)
 xyz=np.vstack([pts,rng.normal(size=(175,3))*4])
 p,n,m=fit(xyz,np.zeros(3))
 assert n[2]<-.99999
 assert abs(p[2]-3)<.003
 assert np.sum(m[:500])>=490
 assert np.sum(m[500:])<4
def test_backprojection_never_fixes_incorrect_camera():
 K=np.array(((840,0,350),(0,840,250),(0,0,1.)))
 C=np.array((0,0,-1.))
 P=K@np.c_[np.eye(3),-C]
 fake=(None,None,K,np.eye(3),C,P)
 hit=ray(fake,(190,286),np.array((0,0,6.)),np.array((0,0,-1.)))
 assert hit[2]==pytest.approx(6)
 uv,_=project(P,hit.reshape(1,3))
 assert uv[0]==pytest.approx([190,286])
def test_control_expresses_depth_error_as_reprojection():
 spec={'camera':[{'id':4,'center':[.3,1,.4],'right':[1,0,0],'down':[0,0,-1],'forward':[0,-1,0],
      'K':[[900,0,380],[0,900,253],[0,0,1]]}]}
 near=camera_project(spec,4,[.5,0,.4]);far=camera_project(spec,4,[.5,-.1,.4])
 assert np.linalg.norm(near-far)>10
 assert near[1]==pytest.approx(far[1])
