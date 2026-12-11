"""Evaluate the frozen, photo-only model against drawing witnesses before repair."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build import make
from brickhouse.vision.section_witness import LevelWitness,top_at,compare_level_differences

# Eye-read section landmarks in the published 150dpi preview; not an as-built survey.
# No PDF images are copied into this repository.
DOCS = {
 'C1':{'roof_span':810,'reference':dict(street=-928,upper=-963,lower=-998,deck=-998,grade=-1030)},
 'C3':{'roof_span':606,'reference':dict(street=-955,upper=-963,lower=None,deck=-963,grade=-1040)},
}
W={
 'C1':{'street':(8.,4.7,('street-pavement','road-top')),
       'upper':(8.,2.8,('street-side-interior-entry-floor','upper-floor')),
       'lower':(8.,-1.6,('east-floor','living-floor')),
       'deck':(8.,-3.52,('lower-terrace',)),
       'grade':(8.,-4.1,('ground-grade','garden-grade'))},
 'C3':{'street':(-3.,4.7,('street-pavement','road-top')),
       'upper':(-3.,1.,('main-floor','upper-floor')),
       'lower':(-3.,-1.6,('east-floor','living-floor')),
       'deck':(-3.,-3.24,('raised-gallery',)),
       'grade':(-3.,-4.1,('ground-grade','garden-grade'))},
}
PAIRS=[('upper','lower'),('lower','deck'),('upper','deck'),('street','upper'),('deck','grade')]
def control(model, variant):
    result={}
    for sid,doc in DOCS.items():
        w=W[sid].copy()
        if variant=='assisted':
            w['street']=(w['street'][0],7.5,('street-lane',))
            # Probes correspond to the same named functional part, not necessarily
            # the same XY when a roof/deck profile is rebuilt.
            w['deck']=(8.,-5.3,('lower-terrace',)) if sid=='C1' else (-3.,-2.95,('raised-gallery',))
            w['grade']=(8.,-4.82,('garden-grade',)) if sid=='C1' else (-3.,-3.66,('garden-grade',))
        meshes=model['meshes']
        z={k:top_at(meshes,LevelWitness(k,*vals)) for k,vals in w.items()}
        span=(10.20 if sid=='C1' else 7.68) if variant=='assisted' else 8.01
        result[sid]={'heights_in_model_units':z,'normalized':compare_level_differences(z,doc['reference'],PAIRS,
            measured_span=span,reference_span=doc['roof_span'])}
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('frozen_report',type=Path);args=p.parse_args()
    args.frozen_report.write_text(json.dumps(control(make(6,2),'frozen'),indent=2,ensure_ascii=False)+'\n')

if __name__=='__main__':main()
