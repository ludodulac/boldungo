"""Small camera displacement around the public mesh; not used for fit."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from reconstruct import load, render

def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('images',type=Path); arg.add_argument('mesh',type=Path)
    arg.add_argument('--held',type=int,default=4); arg.add_argument('--width',type=int,default=760)
    a=arg.parse_args()
    vs,cs,fs=[],[],[]
    for l in a.mesh.read_text().splitlines():
        p=l.split()
        if p[0]=='v':
            vs.append(list(map(float,p[1:4])));cs.append([float(c)*255 for c in p[4:7]])
        if p[0]=='f':fs.append([int(i)-1 for i in p[1:]])
    verts=np.array(vs); colors=np.array(cs); faces=np.array(fs)
    n,img,K,R,C,_=load(a.images,a.width)[a.held]
    d0=np.median((verts-C) @ R[2])
    focus=C+R[2]*d0
    Cn=C+d0*(.18*R[0]-.09*R[1])
    rz=(focus-Cn)/np.linalg.norm(focus-Cn)
    rx=np.cross(R[1],rz);rx/=np.linalg.norm(rx)
    ry=np.cross(rz,rx);Rn=np.stack([rx,ry,rz])
    view,_=render((n,img,K,Rn,Cn,K@np.c_[Rn,-Rn@Cn]),verts,colors,faces,True)
    Image.fromarray(view).save(a.mesh.parent/'novel-side-view.jpg')
if __name__=='__main__':main()
