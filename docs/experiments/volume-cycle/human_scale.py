"""Use broad human-scale priors as a plausibility screen, never as survey anchors."""
import json
from alternatives import PROFILES,move


def check(profile,entries):
    bounds={}
    for role,lo_z,hi_z,lo_known,hi_known in entries:
        dz=move((0.,0.,hi_z),profile)[2]-move((0.,0.,lo_z),profile)[2]
        if not (dz>0 and 0<lo_known<hi_known):
            raise ValueError('Expected positive height interval')
        bounds[role]=(lo_known/dz,hi_known/dz)
    low=max(a for a,b in bounds.values()); high=min(b for a,b in bounds.values())
    return {'example_unit_bands':bounds,'agreement':[low,high] if low<=high else None,
            'assign_metric_scale':False}


if __name__=='__main__':
    entries=[('low opening as glazed double door',.035,1.94,1.70,2.50),
             ('upper double window in old wall',5.04,6.57,.96,1.86),
             ('rise between visible reconstructed step tops',1.336,1.516,.12,.23),
             ('deck rail, top estimate',2.78,3.83,.78,1.26)]
    print(json.dumps({'scenarios':{k:check(p,entries) for k,p in PROFILES.items()},
          'scope':'family-level model check on inherited components; intervals illustrative not standards; not independent photo evidence'},indent=2))
