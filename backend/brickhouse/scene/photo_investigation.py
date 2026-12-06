"""Geometry and inference gates for a small, reversible photographic investigation.

Calibration assumptions and catalogue priors are not measurements. This module
has no access to owner dimensions, project paths, or canonical scenes.
"""
from dataclasses import dataclass
from math import isfinite
from statistics import median

import numpy as np


@dataclass(frozen=True)
class Interval:
    low: float
    center: float
    high: float

    def __post_init__(self):
        if not (all(map(isfinite, (self.low, self.center, self.high)))
                and 0 < self.low <= self.center <= self.high):
            raise ValueError("An estimate needs positive finite ordered bounds.")

    def times(self, other):
        return Interval(self.low*other.low, self.center*other.center, self.high*other.high)

    def divided_by(self, other):
        return Interval(self.low/other.high, self.center/other.center, self.high/other.low)


def rectangle_aspect(quad_px, image_wh, focal_trials, *, perpendicular_error=.10, corner_px=0):
    """Infer width/height of a known rectangle using tentative centered pinholes.

    Samples are a sensitivity interval, not a posterior or proof of a camera
    pose. Perturb all four image corners to make the conditioning visible.
    Reject candidate intrinsic/rectangle combinations with nonorthogonal axes.
    """
    import cv2

    q = np.asarray(quad_px, dtype=float)
    dims = np.asarray(image_wh, dtype=float)
    if (q.shape != (4,2) or not np.isfinite(q).all() or dims.shape != (2,)
            or not np.isfinite(dims).all() or min(dims) <= 0
            or not isfinite(corner_px) or corner_px < 0
            or not 0 < perpendicular_error < 1):
        raise ValueError("Invalid image rectangle.")
    focals = tuple(focal_trials)
    if not focals or any(not isfinite(f) or f <= 0 for f in focals):
        raise ValueError("Expected finite positive focal trials.")
    samples = [q]
    if corner_px:
        rng = np.random.default_rng(413)
        samples += [q+j for j in rng.uniform(-corner_px,corner_px,(64,4,2))]
    values, residuals, center = [], [], []
    for i, sample in enumerate(samples):
        if not cv2.isContourConvex(sample.astype(np.float32)):
            continue
        H = cv2.getPerspectiveTransform(np.float32([(0,0),(1,0),(1,1),(0,1)]), sample.astype(np.float32))
        for f in focals:
            K = np.array([[f,0,dims[0]/2],[0,f,dims[1]/2],[0,0,1.]])
            a,b = np.linalg.solve(K,H)[:,:2].T
            norm_a,norm_b = np.linalg.norm(a), np.linalg.norm(b)
            if min(norm_a,norm_b) < 1e-10:
                continue
            cosine = abs(float(a@b)/(norm_a*norm_b))
            if cosine <= perpendicular_error:
                ratio = float(norm_a/norm_b)
                values.append(ratio)
                residuals.append(cosine)
                if i==0:
                    center.append(ratio)
    # Perturbations must not rescue a failed nominal rectangle.
    if not center or len(values)<len(samples)*len(focals)*.45:
        return None, {"accepted":len(values),"trials":len(samples)*len(focals)}
    return Interval(min(values),median(center),max(values)), {
        "accepted":len(values),"trials":len(samples)*len(focals),"max_nonorthogonality_cosine":max(residuals),
        "nominal_accepted":len(center),
    }


@dataclass(frozen=True)
class CueGate:
    family: str
    question: str
    requirements: tuple[str, ...]

    def check(self, observations):
        missing = tuple(k for k in self.requirements if observations.get(k) is not True)
        return {"family":self.family,"eligible_for_scale":not missing,"missing":missing,
                "next_question":self.question if missing else None}


CUE_GATES = (
    CueGate("opening", "Le bord mesuré est-il bien le même que celui du catalogue, et combien de vantaux sont visibles ?",
            ("host_identity","both_ends_visible","dimension_type_compatible","same_metric_plane")),
    CueGate("utility_pole", "Peut-on identifier le type, voir le vrai pied et la tête ou un repère certifié, et relier le poteau au mur en 3D ?",
            ("support_type","height_above_grade_or_certified_mark","metric_depth_relation")),
    CueGate("curb", "Est-ce une bordure haute, abaissée ou une transition ? Les deux arêtes et le même plan de référence sont-ils visibles ?",
            ("curb_profile","both_ends_visible","same_metric_plane")),
    CueGate("stair", "Les nez de marche et les niveaux de départ et d’arrivée sont-ils identifiables dans deux vues ?",
            ("tread_identity","continuous_run","metric_depth_relation")),
    CueGate("neighbor", "Le bâtiment est-il le même hôte ? Un élément étalon est-il identifié sans transférer ses dimensions au voisin ?",
            ("host_identity","dimension_type_compatible","metric_depth_relation")),
)


def next_reference_search(gates, country_context=None):
    """Produce anonymous technical lookup tasks, never a request about the address.

    This is planning only: a search result must be reviewed before its values
    enter a prior. A country just scopes a catalogue, never decides an object's type.
    """
    lookup = {
        "opening": ("dimensions manufacturer window standard custom retrofit", "frame vs rough opening"),
        "utility_pole": ("electric distribution operator support classes nominal and exposed height", "identification and embedment"),
        "curb": ("road authority curb profiles flush raised dropped", "installed visible rise vs cross-section"),
        "stair": ("building authority stair riser tread dimension guidance", "counted riser vs overall grade"),
    }
    return [{"family":g["family"],"query_terms":lookup[g["family"]][0],
             "country_context":country_context,"confirm":lookup[g["family"]][1],
             "source_preference":"operator, public technical guidance, manufacturer",
             "must_not_assume":"catalogue dimension equals photographed dimension"}
             for g in gates if g["missing"] and g["family"] in lookup]
