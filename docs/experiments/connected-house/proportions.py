"""Cross plausible scale intervals without treating repetitions or inherited shapes as new evidence."""
from math import isfinite


def scale_envelope(cues):
    """Each cue is (family, relative length, prior low, prior high, independent).
    Replicas give a conservative family envelope, not extra votes.
    Non-independent cues are reported as optional consistency checks, never fitted.
    """
    fit={}; context={}
    for family,length,lo,hi,independent in cues:
        if not (all(map(isfinite,(length,lo,hi))) and length>0 and 0<lo<hi):
            raise ValueError('Require positive finite prior and model length')
        bounds=(lo/length,hi/length)
        buckets=fit if independent else context
        buckets.setdefault(family,[]).append(bounds)
    envelope={key:(min(a for a,b in v),max(b for a,b in v)) for key,v in fit.items()}
    low=max((p[0] for p in envelope.values()), default=None)
    high=min((p[1] for p in envelope.values()), default=None)
    return dict(fitted_family_bounds=envelope, optional_model_checks=context,
        common_scale_band=(low,high) if len(fit)>=2 and low<=high else None,
        calibrated=False,
        scope='plausibility screen on inherited model, never a site measurement')


if __name__=='__main__':
    import json
    print(json.dumps(scale_envelope([
        ('P1 bays, broad facade-width band',7.15,6.03,9.22,True),
        ('P3 independent high window',1.63,1.20,1.80,True),
        ('P1 related height-to-eave band',7.06,6.65,7.52,False),
        ('model steps only (not counted from photos)',.18,.15,.22,False),
        ('model floor-to-floor only',1.99,2.30,3.10,False),
        ('model rail only',1.05,.82,1.20,False),
    ]),indent=2))
