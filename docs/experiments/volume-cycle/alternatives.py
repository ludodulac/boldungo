"""Coupled whole-building alternatives in relative units; no owner dimensions."""
from bisect import bisect_right

PROFILES={
    'base': {'x': (8.0,8.0), 'y': (7.15,7.15), 'annex': 1., 'z': [0.,1.155,2.78,6.95,7.58]},
    'wide': {'x': (8.0,8.24), 'y': (7.15,7.72), 'annex': .94, 'z': [0.,1.12,2.68,6.70,7.50]},
    'tall': {'x': (8.0,7.76), 'y': (7.15,6.86), 'annex': 1.08, 'z': [0.,1.20,2.91,7.26,7.98]},
}
Z=[0.,1.155,2.78,6.95,7.58]


def interpolate(z, src, dest):
    if len(src)<2 or len(src)!=len(dest) or any(b<=a for p in (src,dest) for a,b in zip(p,p[1:])):
        raise ValueError('Strictly increasing compatible knots required')
    idx=min(len(src)-2,max(0,bisect_right(src,z)-1))
    u=(z-src[idx])/(src[idx+1]-src[idx])
    return dest[idx]+u*(dest[idx+1]-dest[idx])


def move(xyz, profile):
    """Same transform for both sides of any seam; no inferred metric scale."""
    x,y,z=xyz
    old,new=profile['x']; a,b=profile['y']
    return x*new/old,(y*b/a if y>=0 else y*profile['annex']),interpolate(z,Z,profile['z'])


def ratios(p):
    z,e,r=p['z'][2:]
    return {'pignon_eave_width':e/p['y'][1], 'garden_eave_width':e/p['x'][1],
            'terrace_eave':z/e,'roof_rise_span':(r-e)/p['y'][1]}


RANGES={
    'pignon_eave_width': (.81,.98),         # P1 main planes, approximate
    'garden_eave_width': (.84,1.13),       # P3 base partly hidden
    'terrace_eave': (.27,.48),             # P3 off-facade; weak control
    'roof_rise_span': (.075,.17),          # P1 ridge not in same frontal plane
}


def review():
    return {name:{'ratios': ratios(p),'outside_visual_bands':[
        key for key,value in ratios(p).items() if not RANGES[key][0]<=value<=RANGES[key][1]],
        'metric':False} for name,p in PROFILES.items()}


if __name__=='__main__':
    import json
    print(json.dumps({'scenarios':review(),'visual_bands':RANGES,
        'scope':'broad photographic plausibility, not metric fit; no projective registration or interior verification'},indent=2))
