"""Optional portrait hypotheses from a generic Studio region map, not a recognizer.

No case-specific coordinates. Surface groups are retained with their support
and alternatives. A board without a sufficiently clear two-accent pattern
does not receive invented eyes, nose, clothing, or pupils.
"""
from __future__ import annotations

import argparse,json
from pathlib import Path
from itertools import combinations
import numpy as np
from scipy import ndimage as ndi

def hypotheses(scene):
    role=np.asarray(scene["roles"],dtype=str)
    if role.ndim!=2 or min(role.shape)<5:raise ValueError("invalid role map")
    H,W=role.shape
    raw=[(np.asarray(a["cell"],float),a) for a in scene["accent_candidates"]]
    if any(p.shape!=(2,) or not np.isfinite(p).all() for p,a in raw):
        raise ValueError("invalid accent coordinate")
    zz,xx=np.indices(role.shape);pan=np.stack([xx,zz],axis=2)
    warm=np.isin(role,("matiere-claire-chaude","matiere-brune"))
    pale=role=="incrustations-claires"
    pairs=[]
    for (a,A),(b,B) in combinations(raw,2):
        a,b=(a,b) if a[0]<=b[0] else (b,a)
        delta=b-a; span=float(np.linalg.norm(delta))
        if span<3 or span>min(W,H)*.47 or abs(delta[1])>.72*span:continue
        axis=delta/span
        down=np.array([-axis[1],axis[0]])
        center=(a+b)*.5
        from_eyes=pan-center
        u=from_eyes @ axis/span
        v=from_eyes @ down/span
        ghost=warm&(abs(u)<.92)&(abs(v)<.85)
        if ghost.sum()<.20*span*span:continue
        # A detached pale mass below the eye candidates strengthens a smile
        # hypothesis. Single highlights and bright clouds remain competitors.
        labels,n=ndi.label(pale&(abs(u)<1.02)&(v>.34)&(v<1.78))
        options=[]
        for k in range(1,n+1):
            t=labels==k
            narea=int(t.sum())
            if narea<max(4,.10*span**2) or np.ptp(u[t])<.36:continue
            u0,v0=float(u[t].mean()),float(v[t].mean())
            if abs(u0)>.55:continue
            if (ndi.binary_dilation(t)&warm).sum()<2:continue
            p=min(1.,narea/(span**2*.28))
            options.append((p-.27*abs(u0)-.16*abs(v0-.86),t))
        if not options:continue
        val,mouth=max(options,key=lambda k:k[0])
        score=float(val+.25*(A.get("white_halo",0)+B.get("white_halo",0)))
        pairs.append((score,center,axis,down,span,a,b,mouth,u,v))
    if not pairs:
        return {"status":"abstain_no_supported_portrait_cluster","regions":[]}
    pairs.sort(key=lambda t:t[0],reverse=True)
    if len(pairs)>1 and pairs[0][0]-pairs[1][0]<.16:
        return {"status":"abstain_competing_accent_pairs","regions":[]}
    _,center,axis,down,span,a,b,mouth,u,v=pairs[0]
    hypotheses=[]
    def record(label,mask,evidence,condition="provisional"):
        z,x=np.where(mask)
        if len(x):
            hypotheses.append(dict(name=label,status=condition,n=int(len(x)),
                 bbox=[int(x.min()),int(z.min()),int(x.max()+1),int(z.max()+1)],
                 shape="connected components or bounded patch",evidence=evidence))
    eye_inclusions=(role=="accent-sombre")&((np.linalg.norm(pan-a,axis=2)<.55)|(np.linalg.norm(pan-b,axis=2)<.55))
    face=warm&(u*u/1.26**2+((v-.43)/1.44)**2<=1)
    hair=(role=="traits-sombres")&(abs(u)<1.85)&(v<.78)&(v>-1.45)&~face
    outer_warm=warm&~face&((abs(u)>1.12)|(v>1.16))
    hat=(role=="matiere-brune")&((v<-.48)|(abs(u)>1.02))&(v<.42)&(v>-2.25)&(abs(u)<2.13)
    # A true nasal silhouette is not guaranteed by the presence of two eyes.
    nose=face&(abs(u)<.26)&(v>.20)&(v<.64)&~mouth
    clothes=(role=="matiere-rouge")&(v>.86)
    record("accents_compatibles_avec_yeux",eye_inclusions,
           ["deux îlots sombres entourés de clair", "position relative et masse pâle basse cohérentes"])
    record("sourire_pale",mouth,["masse claire contiguë sous les accents", "entourée de teintes chaudes"])
    record("visage_matiere_chaude",face,["limite d'analyse issue du couple d'accents et du sourire"])
    record("cheveux_ou_ombre",hair,["masse sombre contiguë au visage", "la séparation fine reste inconnue"])
    record("chapeau_ou_matiere_du_fond",hat,["brun autour de la tête", "absence de modèle sémantique du couvre-chef"])
    record("nez_emplacement_possible",nose,["zone comprise entre accents et sourire", "relief non observé"],"unknown")
    record("bras_ou_peau_hors_visage",outer_warm,["teintes chaudes en dehors du visage", "contour anatomique non résolu"])
    record("vetement_ou_masse_rouge",clothes,["aplat rouge sous le visage"])
    record("nuages_ou_eclats_du_fond",role=="nuages-clairs",["composantes claires reliées au fond", "fonction supposée"])
    return {"status":"provisional_portrait_hypotheses","regions":hypotheses,"eye_spacing_cells":span,
            "motor_scope":"diagnostic only; labels do not force placement or geometry"}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("analysis",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.write_text(json.dumps(hypotheses(json.loads(a.analysis.read_text())),indent=2,ensure_ascii=False)+"\n")
