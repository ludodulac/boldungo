"""Functional hypotheses and constraints, separate from Survey facts and Scene geometry."""
from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .functional_knowledge import FUNCTIONAL_CATALOG
from .photo_scene_v2_inspection import Finding, _safe_shape, inspect_photo_scene
from .survey.models import Certainty, PhotoEvidence
from .survey.reasoning import QuestionImpact, SurveyHypothesis, SurveyOpenQuestion
from .vision.multiview import LocalObservation, ViewAssessment


class FunctionalClueObservation(LocalObservation):
    model_config = ConfigDict(extra="forbid")
    clue_key: str = Field(min_length=1, max_length=80)


class FunctionalObject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    object_id: str = Field(min_length=1, max_length=100)
    family: str = Field(min_length=1, max_length=80)
    views: list[ViewAssessment] = Field(max_length=32)
    clues: list[FunctionalClueObservation] = Field(default_factory=list, max_length=128)


class FunctionalEvidence(BaseModel):
    """Explicit object associations. Repeated views do not prove identity."""
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["boldungo.functional-evidence.v1"] = "boldungo.functional-evidence.v1"
    source: Literal["curated", "synthetic", "model_proposed"]
    photo_count: int = Field(ge=1, le=32, strict=True)
    objects: list[FunctionalObject] = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def check_references(self):
        object_ids = set()
        observation_ids = set()
        for obj in self.objects:
            if not obj.object_id.strip() or obj.object_id in object_ids:
                raise ValueError("Functional object identifiers must be unique and non-empty.")
            object_ids.add(obj.object_id)
            views = {v.photo_index: v.visibility for v in obj.views}
            if len(obj.views) != self.photo_count or set(views) != set(range(1, self.photo_count + 1)):
                raise ValueError(f"{obj.object_id}: supply exactly one visibility assessment per photograph.")
            catalogue = FUNCTIONAL_CATALOG.get(obj.family, ())
            keys = {c.key for h in catalogue for c in (*h.supporting_clues, *h.excluding_clues)}
            for clue in obj.clues:
                if clue.id in observation_ids:
                    raise ValueError(f"Duplicate clue observation ID: {clue.id}.")
                observation_ids.add(clue.id)
                if clue.photo_index not in views:
                    raise ValueError(f"Clue photo is outside the dataset: {clue.id}.")
                if clue.status == "observed" and views[clue.photo_index] != "visible":
                    raise ValueError(f"Observed clue on a hidden/absent view: {clue.id}.")
                if clue.clue_key not in keys:
                    raise ValueError(f"Unknown clue for this family: {clue.clue_key}.")
        return self


def _report_clues(observed):
    return [{"clue_key": key, "photo_indexes": sorted({x.photo_index for x in entries}),
             "observations": [x.model_dump(mode="json") for x in entries]}
            for key, entries in sorted(observed.items())]


def _rank_object(obj):
    observed = {}
    ignored = []
    for clue in obj.clues:
        if clue.status == "observed" and clue.visibility == "visible":
            observed.setdefault(clue.clue_key, []).append(clue)
        else:
            ignored.append(clue.model_dump(mode="json"))
    hypotheses = []
    catalogue = FUNCTIONAL_CATALOG.get(obj.family, ())
    for h in catalogue:
        support = {c.key:c.weight for c in h.supporting_clues if c.key in observed}
        contradict = sorted({c.key for c in h.excluding_clues if c.key in observed})
        hypotheses.append({
            "role":h.key, "label":h.label, "function":h.function,
            "status":"contradicted" if contradict else "possible",
            "support_score":sum(support.values()),
            "supporting_clues":sorted(support),
            "contradicting_clues":contradict,
            "required_relations":list(h.required_relations),
            "metric_requirements":list(h.metrics),
        })
    hypotheses.sort(key=lambda h:(h["status"]=="contradicted", -h["support_score"], h["role"]))
    contenders = [h for h in hypotheses if h["status"]!="contradicted" and h["support_score"]>0]
    selected = None
    if not catalogue:
        reason = "family_not_covered"
    elif not contenders:
        reason = "conflicting_evidence" if any(h["contradicting_clues"] for h in hypotheses) else "no_discriminating_evidence"
    elif len(contenders)>1 and contenders[0]["support_score"] == contenders[1]["support_score"]:
        reason = "observations_do_not_break_tie"
    else:
        selected = contenders[0]["role"]
        contenders[0]["status"] = "provisional"
        reason = "best_supported_non_contradicted_hypothesis"

    # Reuse the Survey question and hypothesis contracts without constructing
    # or mutating a factual ArchitecturalSurvey.
    by_key = {}
    for h in catalogue:
        if selected and h.key != selected:
            continue
        ranked = next(x for x in hypotheses if x["role"]==h.key)
        if ranked["status"]=="contradicted":
            continue
        photos = [
            PhotoEvidence(photo_index=x.photo_index, observation=x.statement, region=x.region)
            for key in ranked["supporting_clues"] for x in observed[key]
        ]
        for q in h.questions:
            resolves = set(q.resolves)
            if resolves and resolves <= set(observed):
                continue
            by_key.setdefault(q.key,(q,[]))[1].append(
                SurveyHypothesis(statement=h.function, certainty=Certainty.UNPROVEN, evidence=photos)
            )
    questions = [
        SurveyOpenQuestion(id=f"{obj.object_id}:{q.key}", question=q.text,
                           subject_observation_ids=[obj.object_id], hypotheses=options,
                           impact=q.impact, resolution_kind=q.resolution_kind,
                           suggested_evidence=q.suggested_evidence)
        for q,options in by_key.values()
    ]
    questions.sort(key=lambda q: (-list(QuestionImpact).index(q.impact), q.id))
    return {
        "object_id":obj.object_id,"family":obj.family,"selected_role":selected,"decision_reason":reason,
        "visibility":[v.model_dump(mode="json") for v in sorted(obj.views,key=lambda v:v.photo_index)],
        "observed_clues":_report_clues(observed),"non_voting_clues":ignored,
        "hypotheses":hypotheses,"open_questions":[q.model_dump(mode="json") for q in questions],
    }


def reason_about_objects(evidence: FunctionalEvidence | dict):
    if not isinstance(evidence, FunctionalEvidence):
        evidence = FunctionalEvidence.model_validate(evidence)
    objects = [_rank_object(obj) for obj in evidence.objects]
    # At equal impact, prefer one question per object before a second one
    # for the same object. Otherwise alphabetical IDs can crowd out whole
    # portions of a building (for example all questions about a staircase).
    ordered_objects = sorted(objects, key=lambda o: o["object_id"])
    questions = []
    for impact in reversed(list(QuestionImpact)):
        groups = [[q for q in o["open_questions"] if q["impact"] == impact.value]
                  for o in ordered_objects]
        for position in range(max(map(len,groups), default=0)):
            questions.extend(g[position] for g in groups if position < len(g))
    return {"schema_version":"boldungo.functional-report.v1", "source":evidence.source,
            "photo_count":evidence.photo_count, "objects":objects,
            "suggested_questions":questions[:5],
            "photographic_status":"not_certified", "structural_certification":False,
            "identity_status":"unreviewed grouping" if evidence.source=="model_proposed" else "provided grouping",
            "scores":"discriminating clue weights counted once per object; no probability or certified identity"}


class FunctionalSceneReview:
    """Pure checks of a proposed scene; fixed photo hypotheses across retries."""
    def __init__(self, evidence, *, tolerance=0.02):
        self.report = reason_about_objects(evidence)
        self.tolerance = tolerance
        self.roles = {o["object_id"]:o["selected_role"] for o in self.report["objects"]}

    def permits_patch(self, patch, _scene):
        # The existing automatic rule updates only inferred stair total rise.
        return (self.report["source"]!="model_proposed"
                and patch.rule=="stair_rise_from_endpoints_and_step_count"
                and self.roles.get(patch.object_id)=="staircase")

    def inspect(self, scene, *, geometry_findings=None):
        from .functional_scene_checks import check_object
        if not _safe_shape(scene, {}):
            return {}
        if geometry_findings is None:
            geometry_findings = inspect_photo_scene(scene, tolerance=self.tolerance).findings
        result = {}
        for ident, role in self.roles.items():
            if role:
                result[ident] = [asdict(c) if is_dataclass(c) else c.model_dump(mode="json")
                                 for c in check_object(scene, ident, role, tolerance=self.tolerance,
                                                       geometry_findings=geometry_findings)]
            else:
                result[ident] = [{"code":"ROLE_UNRESOLVED","status":"unknown",
                    "message":"No single object function is supported well enough to select."}]
        by_type = {
            "opening_id": [o for f in scene.get("facades", []) for o in f.get("openings", [])],
            "stair_id": scene.get("stairs", []), "platform_id": scene.get("platforms", []),
        }
        for key, objects in by_type.items():
            for o in objects:
                ident = o.get(key)
                if ident and ident not in result:
                    result[ident] = [{"code":"EVIDENCE_MISSING","status":"unknown",
                        "message":"Scene object has no functional photo dossier; no role has been assumed."}]
        if "roof" in scene.get("building", {}):
            result.setdefault("building/roof",[{"code":"FAMILY_OUT_OF_SCOPE","status":"unknown",
                "message":"Roof is checked geometrically; the functional catalogue does not yet cover it."}])
        return result

    def findings(self, scene, *, geometry_findings=None):
        for ident, checks in self.inspect(scene, geometry_findings=geometry_findings).items():
            for check in checks:
                if check["status"] != "met":
                    yield Finding("FUNCTION_"+check["code"],ident,
                                  "error" if check["status"]=="violated" else "unknown",check["message"])
