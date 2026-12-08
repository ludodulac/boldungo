"""Measure P3 closure from two paths that never fit P3 geometry."""
from __future__ import annotations

import argparse,json
from pathlib import Path
import numpy as np
from geometry_islands import audit,sample_grid

def check(vggt,left,right):
    reports, transforms = zip(*(audit(*sample_grid(vggt,m,i,"b"))
                                  for i,m in enumerate((left,right))))
    report={"input_similarity_fits":reports,
            "third_view_not_used_to_fit_bridge":True,
            "independent_sensor":False,
            "metric":False}
    if any(t is None for t in transforms):
        return report|{"status":"blocked_by_unavailable_alignments"}
    a,b=(m["xyz_a"] for m in (left,right))
    if a.shape!=b.shape:
        raise ValueError("The third view must share the same exact MASt3R raster")
    ok=np.isfinite(a).all(2)&np.isfinite(b).all(2)&(a[:,:,2]>0)&(b[:,:,2]>0)
    ok&=(left["conf_a"]>=1.5)&(right["conf_a"]>=1.5)
    X,Y=(s*xyz[ok]@R+t for xyz,(s,R,t) in zip((a,b),transforms))
    if len(X)<100:
        return report|{"status":"insufficient_third_view","samples":len(X)}
    # Common relative units; scale uses only a robust spread from the independent frame.
    unit=float(np.median(np.linalg.norm(X-np.median(X,axis=0),axis=1)))
    if not np.isfinite(unit) or unit<1e-9:
        return report|{"status":"insufficient_third_view_spread","samples":len(X)}
    err=np.linalg.norm(X-Y,axis=1)/unit
    return report|{"status":("suggestion_only" if all(r["status"]=="suggestion_only" for r in reports)
                             and np.mean(err<=.12)>=.65 else "reject_merge"),
                   "third_view_samples":len(X),"third_view_median_error_relative_spread":float(np.median(err)),
                   "third_view_p90_error_relative_spread":float(np.quantile(err,.9)),
                   "third_view_fraction_within_point12":float(np.mean(err<=.12))}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vggt",type=Path,required=True)
    parser.add_argument("--correspondence-pairs",type=Path,nargs=2,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    with np.load(args.vggt) as a,np.load(args.correspondence_pairs[0]) as b,np.load(args.correspondence_pairs[1]) as c:
        result=check(a,b,c)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main()
