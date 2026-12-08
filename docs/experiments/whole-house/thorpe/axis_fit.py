"""Conditional 1D façade projective alignment for Thorpe.
Only the three façade anchors fit each photo. Openings are independent observations.
Coordinates in this experiment are manually read; no calibrated camera/physical length.
"""
import json
from pathlib import Path
import numpy as np

def perspective(xs,us):
    x=np.array(xs,dtype=float); origin=x[0]; scale=x[-1]-origin;x=(x-origin)/scale
    u=np.array(us,dtype=float)
    a,b,c=np.linalg.solve(np.c_[x,np.ones(3),-x*u],u)
    def apply(p):
        q=(np.asarray(p,dtype=float)-origin)/scale
        return (a*q+b)/(c*q+1)
    return apply

if __name__=="__main__":
    spec=json.loads(Path("thorpe.json").read_text())["specs"][0]
    depth=spec["depth"]
    p=spec["porch"]["depth"]/depth
    # Image-space x coordinates at fascia. Window centers are lifted using the visible local vertical:
    # P2 shutter edges, P-hold independent recess/column/end + open glazing edges; no same-pixel match.
    # Projection on the fascia rather than using the slanted awning edges as positions.
    train=dict(image="P2",wh=[1200,780],anchors=[82,268,1076], aperture_centers=[537,969])
    hold=dict(image="reserve_est",wh=[1500,1000],anchors=[280,450,1120],aperture_centers=[696,1034])
    markers=["east_shutter_near","east_shutter_far"]
    before=np.array([next(o["u"] for o in spec["openings"] if o["id"]==m)/depth for m in markers])
    def values(obs, middle, anchor_shift=0, opening_shift=0):
        return perspective(np.array(obs["anchors"])+anchor_shift,[0,middle,1])(np.array(obs["aperture_centers"])+opening_shift)
    after=values(train,p)
    holdout=values(hold,p)
    err=lambda a,b:np.abs(a-b)
    rng=np.random.default_rng(42)
    deltas=[]
    for j in range(2500):
        middle=p+rng.uniform(-.035,.035)
        a=values(train,middle,rng.uniform(-8,8,3),rng.uniform(-14,14,2))
        b=values(hold,middle,rng.uniform(-12,12,3),rng.uniform(-19,19,2))
        deltas.append(err(before,b)-err(a,b))
    d0,d1=err(before,holdout),err(after,holdout)
    supported=np.quantile(deltas,.05,axis=0)>0
    final=before.copy();final[supported]=after[supported]
    train_width=float(np.diff(perspective(train["anchors"],[0,p,1])([871,1057]))[0])
    hold_width=float(np.diff(perspective(hold["anchors"],[0,p,1])([976,1100]))[0])
    previous_width=next(o["width"] for o in spec["openings"] if o["id"]==markers[-1])/depth
    row=dict(far_window_width=dict(prior=previous_width,trial=train_width,held=hold_width,
              conditional_error_before=abs(previous_width-hold_width),conditional_error_after=abs(train_width-hold_width),
              train_edges=[871,1057],held_edges=[976,1100]),method="manual visual correspondences; 1D projectivity, only monotone along façade with verified semantic identity, conditional on porch fraction; no scale",
             input=train,held=hold,expected_anchor_u=[0,p,1],components=markers,before=list(before),proposed=list(after),held_estimate=list(holdout),
             previous_held_error=list(d0),candidate_held_error=list(d1),applied=list(final),
             sensitivity_5th_percentile_improvement=list(np.quantile(deltas,.05,axis=0)),robustly_supported=supported.tolist(),
             limitations="Rolled verticals estimated visually; fascia anchor depth, awnings and crop introduce ambiguity. Held photo has separate photographer. Porch fraction is an unverified prior. No camera pose or global depth inferred.")
    Path("axis-check.json").write_text(json.dumps(row,indent=2))
