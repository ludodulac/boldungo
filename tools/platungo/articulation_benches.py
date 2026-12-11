"""Numerical joint witnesses; independent of the sculpture's fit score."""
from pathlib import Path
import json
import sys
import numpy as np
from sculpt_search import LDrawLibrary, Piece, attest_carrier, export, polar_probe, spin, transfer, triangles
from hinge_sections import evaluate

def about_z(deg):
    a=np.deg2rad(deg);c,s=np.cos(a),np.sin(a)
    return np.array([[c,-s,0],[s,c,0],[0,0,1]])


def snap(lib, angle):
    # Handle bar axis (30,2,z), clear between end guards at z=-4 and +4.
    # Opposed clip uses the same axis. Do not bend or stretch either part.
    handle=Piece('60478',19,(0,0,0))
    pivot=np.array((30,2,0),float)
    rot=about_z(angle+180)@np.array(((1,0,0),(0,0,-1),(0,1,0)))
    clip=transfer('78256',15,pivot,rot,(-30,-4,0))
    rail=triangles(lib,handle)
    jaw=triangles(lib,clip)
    bore=polar_probe(jaw,4,[-2.81,-.69,.84,2.77],point=pivot,axis=2)
    bar=polar_probe(rail,4,[-2.81,-.69,.84,2.77],point=pivot,axis=2)
    # The open side intentionally lacks a material witness. Angular witness
    # count precludes accepting a wholly separated, merely aligned clip.
    good=lambda v:isinstance(v,(float,np.floating)) and 3.90<=v<=4.05
    if not all(sum(map(good,row))>=5 for row in bore) or not all(all(map(good,row)) for row in bar):
        raise ValueError(f'not a clip on the expected bar axis: {angle}')
    wrong=polar_probe(jaw,4,[-2.81],point=pivot+np.array((0,2,0)),axis=2)
    if all(sum(map(good,row))>=5 for row in wrong):
        raise ValueError('offset clip still looks coaxial')
    # Assess full static envelope outside the 10-LDU around the mating sleeve.
    def wings(t):
        vertices=t.reshape(-1,3)
        idx=(vertices[:,0]-30)**2+(vertices[:,1]-2)**2>100
        return vertices[idx]
    curved=transfer('1126',19,np.asarray(clip.position),rot,(0,-8,0))
    f,m=wings(rail),wings(np.concatenate((jaw,triangles(lib,curved))))
    if f[:,0].max()>=m[:,0].min():
        raise ValueError('could not prove clearance outside the joint')
    pieces=(Piece('3023',19,(0,8,0)),handle,clip,curved)
    return pieces,{'angle_degrees':int(angle),'sampled_clip_contact_rays':[int(sum(map(good,z))) for z in bore],
                   'negative_offset_rejected':True,'outer_wings_axis_gap_ldu':round(float(m[:,0].min()-f[:,0].max()),2),
                   'clip_flex_and_assembly_path_tested':False}


def run(ldraw,out):
    lib=LDrawLibrary(ldraw)
    out.mkdir(parents=True,exist_ok=True)
    rep={'peg_and_sleeve':attest_carrier(lib),'hinge':evaluate(ldraw),'clip_variants':{}}
    for a in (0,30,60):
        try:
            pieces,info=snap(lib,a);export(out/f'clip-{a}.ldr',pieces)
        except ValueError as e: info={'rejected':str(e)}
        rep['clip_variants'][str(a)]=info
    # A sample of the actual hinge, with arm geometry controlled by the witness
    # above. No inference about pivot force, fatigue or an opening trajectory.
    for a in (0,30):
        if rep['hinge']['angles'][str(a)]['shared_arm_samples']!=0:continue
        origin=np.zeros(3); sp=spin(a)
        hinge=(Piece('3023',19,(-20,8,10)),Piece('2429',19,(0,0,0)),
               transfer('2430',19,origin,sp))
        export(out/f'charniere-{a}.ldr',hinge)
    (out/'controle-assemblages.json').write_text(json.dumps(rep,indent=2))
    print(rep['clip_variants'])


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
