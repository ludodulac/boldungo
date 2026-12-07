"""Audit exactly the normalized variants; no photos or user data are fetched."""
import json
from pathlib import Path
import sys
from brickhouse.vision.architectural_join import CellBox
from brickhouse.vision.solid_void import Mouth, inspect_void, corner_order_residual
from brickhouse.spatial_stairs import Flight, Landing, inspect_stairs

infile, projections, outfile = map(Path, sys.argv[1:])
case = json.loads(infile.read_text())
r = json.loads(projections.read_text())
out = {}
for k,v in case['variants'].items():
    axis=v['axis']; X,Y,H=case['scene']['block']
    Y=v.get('outerY',Y); j0,j1=v.get('mouthLateral',(.26,1.26))
    z=H-.23
    depth=v['depth']
    mouth=(Mouth(0,0,1,(j0,j1),(0,z)) if axis==0
           else Mouth(1,Y,-1,(.26,1.26),(0,z)))
    parts=[CellBox((0,0,z),(X,Y,H))]
    if not depth:
        parts.append(CellBox((0,0,0),(X,Y,z)))
    elif axis==0:
        parts.extend([CellBox((0,0,0),(X,j0,z)),CellBox((0,j1,0),(X,Y,z))])
        if depth<X:
            parts.append(CellBox((depth,j0,0),(X,j1,z)))
    else:
        parts.extend([CellBox((0,0,0),(.26,Y,z)),CellBox((1.26,0,0),(X,Y,z)),
                      CellBox((.26,0,0),(1.26,Y-depth,z))])
    # There is no securely matched back feature in the originals. Do not
    # fabricate a depth witness by reading distance off these candidate meshes.
    s=inspect_void(mouth,depth or .10,parts,[])
    for photo in ['P4','P5']:
        edge=case['photoCase'][photo]['corners_hint']
        p=r[k].get(photo.lower())
        if p:
            signed=(edge['right_jamb_at_lintel_x']-edge['front_return_seam_at_lintel_x'])/edge['image'][0]
            s[photo]={'observed':round(signed,5),'projected':p['jamb_minus_corner_widths'],
                      'order':corner_order_residual(signed,p['jamb_minus_corner_widths'],
                           uncertainty=2*edge['point_tolerance_px']/edge['image'][0])}
    shift=v.get('shiftX',0)
    y0=0 if v['wallAttached'] else .34
    m=case['scene']['middleLevel']
    xmin,xmax=-2.54+shift,-1.79+shift
    land=Landing(((xmin,y0),(xmax,y0),(xmax,1.58),(xmin,1.58)),m)
    flights=[Flight((-2.22+shift,2.92,0),(-2.22+shift,1.58,m),.62,6),
             Flight((xmin,y0+.31,m),(0,y0+.31,H),.62,8)]
    stairs=inspect_stairs(flights,[land],radius=.18,headroom=1.5)
    s['flight_checks']={k:stairs[k] for k in ('turns_deg','issues') if k in stairs}
    s['margin_to_host_wall']=y0
    out[k]=s
outfile.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
