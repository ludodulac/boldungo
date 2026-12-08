"""Reproducible, fail-closed reconstruction from a five-view evidence manifest.

The detector/reader and image renderer live outside this module. Priors never
become observations; comparison callbacks may use RGB or geometric evidence.
No generic coordinates pretend to register uncalibrated photographs.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from math import isfinite
import json
from statistics import median

from .architectural_grammar import CATALOGUE, inspect_assembly
from .architectural_join import CellBox
from .assembly_relations import Part
from .assembly_hierarchy import build_hierarchy, rebuild_work
from .building_mass import SIDES, build_model, question_choices, rank_candidates, semantic_tracks
from .proportion_evidence import Reference, diagnose_scale
from .solid_void import Mouth
from .volume_evidence import RayEvidence, ViewEvidence, classify_volume

STAGES = (
    "massing_and_roof",
    "facades_levels_proportions",
    "openings",
    "stairs_and_secondary_works",
    "joints_and_free_space",
    "details_and_materials",
)
_HYPOTHESIS_ROOF = ("flat", "gable", "hip")
_NORMAL = {"south": [0,-1,0], "east": [1,0,0], "north": [0,1,0], "west": [-1,0,0]}
_PROPORTIONS = {"width/depth", "height/width"}
_WORKS = {
    "stair": ("stair_straight", "stair_turning"), "steps": ("stair_straight", "stair_turning"),
    "staircase": ("stair_straight", "stair_turning"), "terrace": ("deck_timber","terrace_concrete"),
    "deck": ("deck_timber","terrace_concrete"), "porch": ("covered_bay","raised_frame"),
    "carport": ("covered_bay","raised_frame"), "support": ("post_beam_braced",),
    "parapet": ("parapet","guardrail"), "guardrail": ("guardrail","parapet"),
    "opening": ("wall_door","wall_window","recess"), "door": ("wall_door","wall_window"),
    "window": ("wall_window","wall_door"), "french_door": ("wall_door","wall_window"),
    "niche": ("recess","wall_window"),
}
_MEASURES = {
    "door_height": ("door", "wall_door", "height"),
    "riser_height": ("stair", "stair_straight", "riser"),
    "rail_height": ("guard", "deck_timber", "guard_height"),
    "door_width": ("door", "wall_door", "clear_width"),
}


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _region(value):
    if (not isinstance(value, (tuple,list)) or len(value)!=4
            or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v) for v in value)):
        raise ValueError("regions must have four finite normalized coordinates")
    a,b,c,d=value
    if not (0<=a<c<=1 and 0<=b<d<=1):
        raise ValueError("regions must have four ordered normalized coordinates")
    return list(value)


def spatial_memory(views):
    """Assemble local identities and façade hypotheses without inventing a camera."""
    views = list(views)
    ids = [row["id"] for row in views]
    if len(views)!=5 or len(set(ids))!=5 or any(not isinstance(i,str) or not i for i in ids):
        raise ValueError("provide five distinct named photo views")
    hashes = [row.get("sha256") for row in views if row.get("sha256")]
    if len(hashes)!=len(set(hashes)):
        raise ValueError("duplicate photo content must not count as another view")
    indexed = {}
    facades = {side:dict(side=side, normal=_NORMAL[side], observations=[], views=[], status="unknown")
               for side in SIDES}
    sources = {}
    features = []
    uncertain = []
    for row in views:
        view = row["id"]
        group = row.get("group", view)
        if not isinstance(group,str) or not group:
            raise ValueError("photo source group must be named")
        sources[view] = group
        for i, raw in enumerate(row.get("features",()), start=1):
            if not isinstance(raw.get("kind"), str) or not raw["kind"]:
                raise ValueError(f"{view}: feature needs a kind")
            obs = deepcopy(raw)
            fid = str(obs.pop("id", i))
            state = obs.get("state","deduced")
            if state not in ("observed","deduced","assumed","unknown","occluded"):
                raise ValueError(f"{view}: unknown feature evidence state")
            obs["state"] = state
            key = f"{view}/{fid}"
            if key in indexed:
                raise ValueError(f"duplicate feature {key}")
            if "region" in obs:
                obs["region"] = _region(obs["region"])
            obs.update(id=key, view=view, group=group)
            indexed[key] = obs
            features.append(obs)
            side = obs.get("side")
            if side in SIDES and state in ("observed","deduced"):
                facades[side]["observations"].append(key)
                facades[side]["views"].append(view)
                facades[side]["status"] = "deduced"
            else:
                uncertain.append(key)

    for face in facades.values():
        face["views"] = sorted(set(face["views"]))
    relations = []
    for j,a in enumerate(SIDES):
        b=SIDES[(j+1)%4]
        witnesses=[x["id"] for x in features if x["kind"]=="corner"
                   and {x.get("side"), x.get("other_side")}=={a,b}
                   and x.get("state") in ("observed","deduced")]
        relations.append(dict(a=a,b=b,relation="meets_at_corner", evidence=witnesses,
                              status="deduced" if witnesses else "assumed"))
    for j in (0,1):
        relations.append(dict(a=SIDES[j],b=SIDES[j+2],relation="opposite_in_rectangular_hypothesis",
                              evidence=[],status="assumed"))
    # 'building' alone cannot distinguish the subject from its neighbour.
    links = semantic_tracks(x for x in features if x.get("descriptor") and
                            x["kind"] not in ("building","neighbor") and x["state"] not in ("unknown","occluded","assumed"))
    for track in links:
        track["source_groups"] = sorted({x["group"] for x in track["observations"]})
        if len(track["source_groups"])<2 and track["status"]=="proposed":
            track["status"]="same_source_only"
    return dict(view_ids=ids,sources=sources,features=features,facades=facades,
                relations=relations,tracks=links,unregistered_observations=uncertain,
                frame="local rectangular hypothesis; orientations are not compass bearings",
                calibrated=False)


def _vote_cues(memory):
    out=[]
    for f in memory["features"]:
        if f["state"] not in ("observed","deduced"):
            continue
        kind=f["kind"]
        values = []
        if kind in ("roof","gable"):
            roof=f.get("form","gable" if kind=="gable" else None)
            axis=f.get("axis")
            if roof in _HYPOTHESIS_ROOF:
                values.append(("roof.kind",roof))
            if axis in ("x","y") and roof!="flat":
                values.append(("roof.axis",axis))
        if (kind in ("levels","level") and type(f.get("count")) is int
                and 1<=f["count"]<=4):
            values.append(("levels.count",f["count"]-1))
        if kind=="proportion" and f.get("property") in _PROPORTIONS:
            values.append((f["property"], f.get("value")))
        for prop,value in values:
            out.append(dict(property=prop,value=value,source=f["id"],group=f["group"],
                            weight=1 if f["state"]=="observed" else .5))
    return out


def _median_range(cues, prop, fallback):
    intervals=defaultdict(list)
    for cue in cues:
        x=cue.get("value")
        if (cue["property"]==prop and isinstance(x,(tuple,list)) and len(x)==2
              and isfinite(x[0]) and isfinite(x[1]) and 0<x[0]<=x[1]):
            intervals[cue.get("group",cue["source"])].append(x)
    # Overlapping ranges in crops sharing a source count once. Conflicting
    # crops supply no sizing adjustment; their raw disagreement stays in cues.
    usable=[]
    for group in intervals.values():
        lo=max(x[0] for x in group)
        hi=min(x[1] for x in group)
        if lo<=hi:
            usable.append((lo+hi)/2)
    return median(usable) if usable else fallback


def _detected_openings(memory,w,d,h):
    """Associate boxes only on a documented front/rectified face.

    These positions remain approximate even with a detector match. The
    strongest host view per facade avoids duplicate cuts and false averaging.
    """
    by_side=defaultdict(list)
    for f in memory["features"]:
        if (f["kind"] in ("wall","facade") and f.get("side") in SIDES and "region" in f
                and f.get("rectified") is True and f["state"] in ("observed","deduced")):
            by_side[f["side"]].append(f)
    result=[]
    for side, hosts in by_side.items():
        host=max(hosts,key=lambda f:(f["region"][2]-f["region"][0])*(f["region"][3]-f["region"][1]))
        left,top,right,base=host["region"]
        span=w if side in ("south","north") else d
        openings=[]
        for i,f in enumerate(memory["features"]):
            if (f["kind"] not in ("door","window","opening","french_door") or f["view"]!=host["view"]
                    or f.get("side") not in (None,side) or "region" not in f
                    or f["state"] not in ("observed","deduced")):
                continue
            a,b,c,e=f["region"]
            if not (left+.01*(right-left)<a<c<right-.01*(right-left) and top<b<e<=base):
                continue
            x0,x1=(a-left)/(right-left)*span,(c-left)/(right-left)*span
            z0,z1=(base-e)/(base-top)*h,(base-b)/(base-top)*h
            if any(min(x1,x["u"]+x["width"]/2)>max(x0,x["u"]-x["width"]/2)
                   and min(z1,x["z"]+x["height"])>max(z0,x["z"]) for x in openings):
                continue
            role=f.get("role",f["kind"])
            openings.append(dict(id=f"opening-{i+1}",side=side,u=(x0+x1)/2,z=z0,
                                 height=z1-z0,width=x1-x0,status="deduced",role=role,
                                 evidence=[f["id"],host["id"]]))
        result.extend(openings)
    return result


def infer_hypotheses(memory,cues):
    """Make conservative exterior alternatives when no hand-authored spec exists."""
    floor_votes=defaultdict(set)
    for cue in cues:
        if cue["property"]=="levels.count" and type(cue.get("value")) is int and 0<=cue["value"]<=3:
            floor_votes[cue.get("group",cue["source"])].add(cue["value"])
    counts=Counter(next(iter(group)) for group in floor_votes.values() if len(group)==1)
    level_count=max(sorted(counts),key=counts.get) if counts else 0
    w=10.
    ratios=_median_range(cues,"width/depth",1.3)
    h=w*_median_range(cues,"height/width",.32+.22*level_count)
    candidates=[]
    # Distinct but plausible unresolved footprints; per-variant dimensions
    # are deliberately relative, not the result of metric photogrammetry.
    for depth_scale in (1.,1.24):
        d=w/ratios*depth_scale
        for roof,axis in (("gable","x"),("gable","y"),("hip","x"),("flat","x")):
            prior_for_form=any(c["property"]=="roof.kind" and c.get("value")==roof for c in cues)
            candidates.append(dict(id=f"{roof}-{axis}-{'compact' if depth_scale==1 else 'deep'}",
                width=w,depth=d,height=h,roof=dict(kind=roof,axis=axis,rise=.35*h,
                    status="deduced" if prior_for_form else "assumed"),
                sides={s:r["status"] for s,r in memory["facades"].items()},
                levels=[dict(z=h*(i+1)/(level_count+1),status="deduced") for i in range(level_count)],
                openings=_detected_openings(memory,w,d,h),
                unresolved_geometry=["plan intérieur","profondeur sans recoupement","parties occultées"],
            ))
    return candidates


def _functional_candidates(memory):
    result=[]
    for feature in memory["features"]:
        role=feature.get("role",feature["kind"])
        variants=_WORKS.get(role,_WORKS.get(feature["kind"],()))
        if not variants:
            continue
        plausible=[]
        for key in variants:
            grammar=CATALOGUE[key]
            parts=tuple(feature.get("parts", ()))
            supported=[x.name for x in grammar.slots
                       if set(x.roles).intersection(parts)]
            missing=[x.name for x in grammar.slots if x.required and x.name not in supported]
            plausible.append(dict(id=key,function=grammar.function,present_slots=supported,
                                  required_slots_not_verified=missing, relations=[asdict(r) for r in grammar.rules]))
        result.append(dict(observation=feature["id"],candidates=plausible,
                           geometry_status="not_located" if not feature.get("side") else "facade_hypothesis"))
    return result


def _scale(spec,memory,references):
    refs=[]
    for x in references:
        if str(x.get("source","")).casefold().strip().startswith(("owner","propriétaire","proprietaire")):
            raise ValueError("owner measures are evaluation only")
        refs.append(Reference(**x))
    for f in memory["features"]:
        key=f.get("measure_kind")
        value=f.get("model_length")
        if key not in _MEASURES or value is None or f["state"] not in ("observed","deduced"):
            continue
        family,variant,quantity=_MEASURES[key]
        for prior in CATALOGUE[variant].priors:
            if prior.quantity==quantity:
                refs.append(Reference(f["id"],family,value,prior.minimum,prior.maximum,
                                      f.get("relative_error",.12),f["id"]))
                break
    if not refs:
        # Box-derived pedestrian door dimensions can be a plausibility prior,
        # never a substitute for diverse measured architectural families.
        family,variant,quantity=_MEASURES["door_height"]
        prior=next(x for x in CATALOGUE[variant].priors if x.quantity==quantity)
        for o in spec.get("openings", ()):
            if o.get("role")=="door" and o.get("status") in ("observed","deduced"):
                refs.append(Reference(o["id"],family,o["height"],prior.minimum,prior.maximum,.2,"approximate façade footprint"))
    diagnosis=diagnose_scale(refs)
    scale={**diagnosis["strict"], "diagnosis": {k:v for k,v in diagnosis.items() if k!="strict"}}
    scale["nominal_geometry_unchanged"]=True
    if scale["bounds"]:
        scale["plausibility_metres"]={k:[spec[k]*x for x in scale["bounds"]] for k in ("width","depth","height")}
    return scale


def _topology(manifest,candidate_id):
    volumes=[]
    for v in manifest.get("volumes", ()):
        if v.get("candidate_id") not in (None,candidate_id):
            continue
        report=classify_volume(Mouth(**v["mouth"]),v["depth"],
                            views=[ViewEvidence(**x) for x in v.get("views",())],
                            rays=[RayEvidence(**x) for x in v.get("rays",())],
                            masonry=[CellBox(**x) for x in v.get("masonry",())])
        volumes.append(dict(id=v["id"],report=report))
    contacts=[]
    for a in manifest.get("assembly_checks", ()):
        if a.get("candidate_id") not in (None,candidate_id):
            continue
        parts={k:tuple(Part(**v) for v in value) if isinstance(value,list) else Part(**value)
               for k,value in a["bindings"].items()}
        contacts.append(dict(id=a["id"], report=inspect_assembly(a["variant"],parts,
                              axis=a.get("axis",0),inward=a.get("inward",1))))
    return dict(volumes=volumes,assemblies=contacts)


def _build_stage(spec, level):
    partial=deepcopy(spec)
    if level<2:
        partial["levels"]=[]
        partial["sides"]={}
    if level<3:
        partial["openings"]=[]
    if level<4:
        partial["extensions"]=[]
    if level<6:
        partial["roof_features"]=[]
    model=build_model(partial)
    ids={mesh["id"] for mesh in model["meshes"]}
    for m in spec.get("components",()):
        if not (4<=m.get("stage",4)<=6):
            raise ValueError("components must start in phases 4–6")
        if m.get("stage",4)>level:
            continue
        if not m.get("id") or m["id"] in ids:
            raise ValueError("component ids must be unique")
        ids.add(m["id"])
        if m.get("status", "unknown") in ("unknown","occluded"):
            model["unknowns"].append(m["id"])
            continue
        if m.get("status") not in ("observed","deduced","assumed"):
            raise ValueError("component needs an evidence status")
        mesh=deepcopy(m)
        vs,fs=mesh["vertices"],mesh["faces"]
        if (not vs or not fs or any(len(v)!=3 or not all(isfinite(x) for x in v) for v in vs)
            or any(len(set(f))<3 or any(type(i) is not int or not 0<=i<len(vs) for i in f) for f in fs)):
            raise ValueError("invalid explicit component geometry")
        model["meshes"].append(mesh)
    if level>=6:
        for mesh in model["meshes"]:
            if mesh["id"] in spec.get("materials",{}):
                mesh["material_hypothesis"]=deepcopy(spec["materials"][mesh["id"]])
    model["spec"]={k:deepcopy(v) for k,v in partial.items() if k not in ("components","materials","works","work_links")}
    model["assembly_hierarchy"]=build_hierarchy(model,spec.get("works",()),level=level,
                                                   work_links=spec.get("work_links",()))
    return model


def _validate_reviews(records, all_candidates):
    accepted=[]
    for raw in records:
        check=deepcopy(raw)
        level=check.get("stage")
        target=check.get("target_stage",level)
        if type(level) is not int or type(target) is not int or not 1<=target<=level<=len(STAGES):
            raise ValueError("review must identify audited phase and a preceding affected phase")
        if check.get("candidate_id") not in all_candidates:
            raise ValueError("review refers to an unknown candidate")
        if check.get("verdict") not in ("supports","contradicts","uncertain"):
            raise ValueError("invalid review verdict")
        if not isinstance(check.get("source"),str) or not check["source"]:
            raise ValueError("review needs a named source")
        # No unreviewed RGB state may masquerade as an independent comparison.
        check["target_stage"]=target
        accepted.append(check)
    return accepted


def _audit_rows(records,level,candidate_id):
    return [r for r in records if r["stage"]==level and r["candidate_id"]==candidate_id]


def _locks_preserved(base,alternate,ids):
    """Locked meshes cannot move during an unrelated rollback."""
    a={m["id"]:m for m in _build_stage(base,6)["meshes"]}
    b={m["id"]:m for m in _build_stage(alternate,6)["meshes"]}
    if any(k not in a for k in ids):
        raise ValueError("locked mesh absent from baseline")
    return all(k in b and (a[k]["vertices"],a[k]["faces"])==(b[k]["vertices"],b[k]["faces"]) for k in ids)


def _questions(candidates, cues, features):
    if not features or len(candidates)<2:
        return []
    dimensional=question_choices(candidates,cues)
    by_id={s["id"]:s for s in candidates}
    ranks=rank_candidates(candidates,cues)
    winner=by_id[ranks[0]["id"]]
    known_states={"free","solid","niche"}
    local=[]
    seen=set()
    # Competing explicit topology alternatives are meaningful when both
    # hypotheses model the same zone under roughly similar evidence.
    for rank in ranks[1:]:
        gap=ranks[0]["score"]-rank["score"]
        if gap>1:
            break
        option=by_id[rank["id"]]
        if _digest(_build_stage(winner,6)["meshes"])==_digest(_build_stage(option,6)["meshes"]):
            continue
        for zone, a in sorted(winner.get("topology",{}).items()):
            b=option.get("topology",{}).get(zone)
            if a==b or a not in known_states or b not in known_states or zone in seen:
                continue
            seen.add(zone)
            local.append(dict(property=f"topology.{zone}",
                prompt="Quelle maquette correspond à cet espace : plein, en retrait ou ouvert ?",
                target=zone,impact=3,score_gap=gap,score_kind="uncalibrated_consistency",
                options=[{"id":winner["id"],"value":a},{"id":option["id"],"value":b}],
                abstention="Je ne sais pas"))
    return (local+dimensional)[:2]


def reconstruct(manifest, review=None):
    """Reconstruct up to six auditable checkpoints.

    A review function `(level, model, memory) -> iterable of review records`
    can render and compare at each step. Static records can be replayed.
    When verified evidence contradicts a candidate, one scoped rollback
    occurs to the earliest affected level, or the result explicitly abstains.
    Bounds are finite (up to 24 hypotheses); a rejected candidate never returns.
    A no-review run can produce useful tentative models but is not validated.
    """
    memory=spatial_memory(manifest["views"])
    cues=_vote_cues(memory)+deepcopy(manifest.get("cues",[]))
    specs=deepcopy(manifest.get("proposals") or infer_hypotheses(memory,cues))
    rebuilds=manifest.get("work_rebuilds",())
    if not specs or len(specs)+len(rebuilds)>24:
        raise ValueError("select at most 24 finite reconstruction hypotheses")
    indexed={s["id"]:s for s in specs}
    for action in rebuilds:
        if action["base_id"] not in indexed or action["candidate_id"] in indexed:
            raise ValueError("work rebuild needs a known base and distinct candidate id")
        alternative=rebuild_work(indexed[action["base_id"]],action["work_id"],action["replacement"],
                                 locked_meshes=manifest.get("locked_meshes", ()),
                                 candidate_id=action["candidate_id"])
        specs.append(alternative)
        indexed[alternative["id"]]=alternative
    if len(indexed)!=len(specs):
        raise ValueError("identify hypotheses uniquely")
    ranked=rank_candidates(specs,cues)
    order=[x["id"] for x in ranked]
    baseline=manifest.get("baseline_id",order[0])
    if baseline not in indexed:
        raise ValueError("unknown baseline")
    if baseline!=order[0]:
        order.remove(baseline)
        order.insert(0,baseline)
    locked=tuple(manifest.get("locked_meshes", ()))
    accepted_ids=[key for key in order if not locked or _locks_preserved(indexed[baseline],indexed[key],locked)]
    records=_validate_reviews(manifest.get("reviews",()),indexed)
    reviewed_rows=[]
    visited=set()
    discarded=set()
    decisions=[]
    stages=[]
    level=1
    candidate=accepted_ids[0]
    state="provisional"
    while level<=len(STAGES):
        model=_build_stage(indexed[candidate],level)
        fresh=[]
        if review is not None and (level,candidate) not in visited:
            fresh=_validate_reviews(review(level,deepcopy(model),deepcopy(memory)) or (),indexed)
            if any(r["stage"]!=level or r["candidate_id"]!=candidate for r in fresh):
                raise ValueError("callback review must evaluate the current stage and candidate")
        rows=_audit_rows([*records,*fresh],level,candidate)
        reviewed_rows.extend(rows)
        visited.add((level,candidate))
        stage=dict(level=level,name=STAGES[level-1],candidate_id=candidate,model=model,
                   geometry_sha256=_digest(model["meshes"]),review=rows,
                   inspection_status="compared" if rows else "not_reviewed")
        if level>=4:
            stage["work_hypotheses"]=_functional_candidates(memory)
        if level>=5:
            stage["relations"]=_topology(manifest,candidate)
        contradictions=[r for r in rows if r["verdict"]=="contradicts" and r.get("verified") is True]
        stages.append(stage)
        if not contradictions:
            level+=1
            continue
        discarded.add(candidate)
        target=min(r["target_stage"] for r in contradictions)
        # Rebuild earlier if the alternatives already differ at that earlier
        # level (e.g. a later inferred step exposes an incompatible base).
        other=next((x for x in accepted_ids if x not in discarded),None)
        if other is None:
            decisions.append(dict(action="abstain", phase=level, rejected=candidate, target_stage=target))
            state="unresolved_contradiction"
            break
        for prior in range(1,target):
            if _digest(_build_stage(indexed[candidate],prior)["meshes"])!=_digest(_build_stage(indexed[other],prior)["meshes"]):
                target=prior
                break
        decisions.append(dict(action="rollback", phase=level, rejected=candidate,replacement=other,target_stage=target))
        stages=[s for s in stages if s["level"]<target]
        candidate=other
        level=target
    remaining=[indexed[key] for key in accepted_ids if key not in discarded]
    if state=="provisional" and all(s["inspection_status"]=="compared" for s in stages):
        state="reviewed_provisional"
    return dict(schema="boldungo.progressive.v1",memory=memory,stages=stages,
                active_candidate=candidate if state!="unresolved_contradiction" else None,
                state=state,hypotheses=ranked,
                proposals=specs,
                scale=_scale(indexed[candidate],memory,manifest.get("references", ())) if state!="unresolved_contradiction" else None,
                questions=_questions(remaining,cues,memory["features"]),
                events=decisions,review_log=reviewed_rows,
                locked_meshes_checked=list(locked),skipped_due_to_locked_meshes=sorted(set(indexed)-set(accepted_ids)))


def inspect_render_mask(stage, candidate_id, source, foreground, rendered, *, visible=None,
                        aligned=False, target_stage=None, max_error=.2, min_pixels=32):
    """Compare matched photo/render segmentation (solid material only).

    Set aligned only when the caller can justify a shared projection. Binary
    masks and unknown-region visibility must be computed independently of the
    candidate being tested. The error is symmetric difference over union; it
    is local, not a probability or a test of material identity or scale.
    """
    import numpy as np

    if not (0 <= max_error < 1 and type(min_pixels) is int and min_pixels > 0):
        raise ValueError("invalid render review thresholds")
    result=dict(stage=stage,candidate_id=candidate_id,source=source,
                verdict="uncertain",verified=False,method="registered_binary_silhouette")
    if target_stage is not None:
        result["target_stage"]=target_stage
    def mask(value):
        m=np.asarray(value)
        if m.ndim!=2 or not (np.issubdtype(m.dtype,np.bool_) or
                             np.issubdtype(m.dtype,np.integer) and np.all((m==0)|(m==1))):
            raise ValueError("render review masks must be two-dimensional and binary")
        return m.astype(bool)
    a,b=mask(foreground),mask(rendered)
    known=np.ones(a.shape,dtype=bool) if visible is None else mask(visible)
    if a.shape!=b.shape or a.shape!=known.shape:
        raise ValueError("render and photo masks must have the same raster")
    denom=int(np.count_nonzero((a|b)&known))
    matches=int(np.count_nonzero((a&b)&known))
    result.update(compared_pixels=denom,error=None,
                  summary="shared projection not verified" if not aligned else "too little visible evidence")
    if not aligned or denom<min_pixels:
        return result
    error=(denom-matches)/denom
    return dict(result,error=error,verified=True,
                verdict="contradicts" if error>max_error else "supports",
                summary="conditional visible mask comparison; not a whole-building verdict")


def main():
    """Local offline runner; consumes structured evidence, not raw RGB."""
    import argparse
    from pathlib import Path

    from .building_mass import write_obj

    p=argparse.ArgumentParser(description=main.__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    result=reconstruct(json.loads(args.manifest.read_text(encoding="utf-8")))
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",
                                           encoding="utf-8")
    for record in result["stages"]:
        write_obj(record["model"],args.output/f"phase-{record['level']:02d}.obj")
    for spec in result["proposals"]:
        if spec["id"] not in result["skipped_due_to_locked_meshes"]:
            write_obj(_build_stage(spec,len(STAGES)),args.output/f"hypothesis-{spec['id']}.obj")


if __name__=="__main__":
    main()
