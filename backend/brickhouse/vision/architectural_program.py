"""Small machine-executable language for uncertain exterior architecture.

The source is data, never Python, an expression, an import or a file path.
Images and independent checks come from callers; no numerical scale is
inferred by this interpreter and nothing here certifies hidden geometry.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from math import isfinite
from pathlib import Path
import re

from .assembly_hierarchy import _primitive
from .building_mass import SIDES, _mesh, write_obj
from .progressive_architecture import reconstruct

SCHEMA = "boldungo.architectural-program.v1"
_STATES = {"observed", "deduced", "unknown", "occluded"}
_ROOF = {"flat", "gable", "hip"}
_ROLES = {"door", "window", "french_door", "recess"}
_COORD = 1000.


def _record(obj, required, optional=()):
    if not isinstance(obj, dict) or set(required)-obj.keys() or obj.keys()-(set(required)|set(optional)):
        raise ValueError(f"expected a record with {', '.join(required)} and optional {', '.join(optional)}")
    return obj


def _rows(value, limit):
    if not isinstance(value, list) or len(value)>limit:
        raise ValueError(f"expected a list with at most {limit} entries")
    return value


def _id(value, *, mesh=False):
    pattern = r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}" if mesh else r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}"
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("invalid short identifier")
    return value


def _note(value):
    if not isinstance(value, str) or not value.strip() or len(value)>1200:
        raise ValueError("expected a short plain-text explanation")
    return value


def _number(value, *, positive=False, bound=_COORD):
    if type(value) not in (int,float) or not -bound <= value <= bound or not isfinite(value):
        raise ValueError("invalid finite relative coordinate")
    if positive and value<=.000001:
        raise ValueError("expected positive dimension")
    return float(value)


def _vector(value, dim, bound):
    if not isinstance(value,list) or len(value)!=dim:
        raise ValueError(f"expected {dim} relative coordinates")
    return [_number(v,bound=bound) for v in value]


def _unique(values):
    if len(set(values))!=len(values):
        raise ValueError("duplicate identifier")
    return values


def _enum(value, choices, label):
    if not isinstance(value,str) or value not in choices:
        raise ValueError(f"invalid {label}")
    return value


def _roof(row, bound):
    row=_record(row, ("kind","axis","rise"))
    kind=_enum(row["kind"],_ROOF,"roof form")
    axis=_enum(row["axis"],{"x","y"},"roof axis")
    rise=_number(row["rise"],positive=kind!="flat",bound=bound)
    if kind=="flat" and rise!=0:
        raise ValueError("flat roofs have exactly zero rise")
    return dict(kind=kind,axis=axis,rise=rise,status="assumed")


def _permitted_mesh_id(work, part):
    key=f"part-{work}-{part}"
    if len(key)>96:
        raise ValueError("joint work/component identifier is too long")
    return key


def _wedge(key, role, lo, hi, axis, high_end, thickness, stage):
    """Inclined slab or triangular solid using a min/max footprint."""
    a,b,c=lo
    x,y,z=hi
    ring=[(a,b),(x,b),(x,y),(a,y)]
    k=0 if axis=="x" else 1
    high_marker=hi[k] if high_end=="max" else lo[k]
    top=[(u,v,z if (u,v)[k]==high_marker else c) for u,v in ring]
    bottom=[(u,v,w-thickness if thickness is not None else c) for u,v,w in top]
    return _mesh(key,role,"assumed",[bottom[::-1],top,
        *[[bottom[j-1],bottom[j],top[j],top[j-1]] for j in range(4)]],stage=stage)


def compile_program(program):
    """Compile photo observations and relative hypotheses to the stock six-stage engine."""
    _record(program, ("views","observations","house"), ("schema","id","hypotheses","decisions","locked_meshes"))
    if program.get("schema",SCHEMA)!=SCHEMA:
        raise ValueError("unknown architectural program protocol")
    view_ids=_unique([_id(v) for v in _rows(program["views"],5)])
    if len(view_ids)!=5:
        raise ValueError("program requires five distinct local view IDs")
    house=_record(program["house"],("width","depth","height","roof"),
                  ("sides","levels","openings","works","work_links"))
    candidate=_id(program.get("id","proposal"))
    w,d,h=(_number(house[k],positive=True) for k in ("width","depth","height"))
    bound=min(_COORD,3*max(w,d,h))
    by_view={k: {"id":k,"features":[]} for k in view_ids}
    sources={}
    for item in _rows(program["observations"],200):
        _record(item,("id","view","kind","note","status"),("region","side","other_side","descriptor"))
        key,view,kind=(_id(item[k]) for k in ("id","view","kind"))
        if key in sources or view not in by_view:
            raise ValueError("observation needs unique ID and known photo")
        state=_enum(item["status"],_STATES,"observation state")
        record=dict(id=key,kind=kind,state=state,note=_note(item["note"]))
        if "region" in item:
            a,b,c,e=_vector(item["region"],4,1)
            if not (0<=a<c<=1 and 0<=b<e<=1):
                raise ValueError("region must be a positive normalized rectangle")
            record["region"]=[a,b,c,e]
        for k in ("side","other_side"):
            if k in item:
                record[k]=_enum(item[k],set(SIDES),"local candidate face")
        if "descriptor" in item:
            record["descriptor"]=[_id(v) for v in _rows(item["descriptor"],8)]
        by_view[view]["features"].append(record)
        sources[key]=(f"{view}/{key}",state)

    def refs(value):
        keys=_unique([_id(k) for k in _rows(value,24)])
        if any(k not in sources for k in keys):
            raise ValueError("unregistered evidence identifier")
        return [sources[k][0] for k in keys]

    def informed(value):
        refs(value)
        return any(sources[k][1] in {"observed","deduced"} for k in value)

    hypothesis_ids=[]
    for item in _rows(program.get("hypotheses",[]),32):
        _record(item,("id","note","evidence"))
        hypothesis_ids.append(_id(item["id"]))
        _note(item["note"])
        refs(item["evidence"])
    _unique(hypothesis_ids)
    for item in _rows(program.get("decisions",[]),32):
        _record(item,("note","evidence"),("hypothesis",))
        _note(item["note"])
        refs(item["evidence"])
        if "hypothesis" in item and item["hypothesis"] not in hypothesis_ids:
            raise ValueError("decision refers to an unknown hypothesis")

    spec=dict(id=candidate,width=w,depth=d,height=h,roof=_roof(house["roof"],bound),
              sides={},levels=[],openings=[],components=[],works=[],work_links=[],interior_unknown=True)
    for side,evidence in _record(house.get("sides",{}),(),SIDES).items():
        spec["sides"][side]="deduced" if informed(evidence) else "unknown"
    last=0
    for level in _rows(house.get("levels",[]),12):
        z=_number(level,positive=True,bound=h)
        if not last<z<h:
            raise ValueError("levels must be sorted and strictly interior")
        last=z
        spec["levels"].append(dict(z=z,status="assumed"))

    for item in _rows(house.get("openings",[]),120):
        _record(item,("id","side","role","u","z","width","height","evidence"))
        side=_enum(item["side"],set(SIDES),"opening face")
        u,z,dw,dh=(_number(item[k],positive=k in {"width","height"},bound=bound)
                   for k in ("u","z","width","height"))
        spec["openings"].append(dict(id=_id(item["id"]),side=side,role=_enum(item["role"],_ROLES,"opening role"),
             u=u,z=z,width=dw,height=dh,status="deduced" if informed(item["evidence"]) else "unknown",
             evidence=refs(item["evidence"])))
    _unique([v["id"] for v in spec["openings"]])

    def links(items):
        result=[]
        for item in _rows(items,120):
            _record(item,("source","target","relation"),("evidence",))
            evidence=item.get("evidence",[])
            result.append(dict(source=_id(item["source"]),target=_id(item["target"]),
             relation=_id(item["relation"]),status="deduced" if informed(evidence) else "assumed",
             evidence=refs(evidence)))
        return result

    seen=set()
    for item in _rows(house.get("works",[]),32):
        _record(item,("id","kind","components","evidence"),
                ("parent","variant","orientation","form","function","links"))
        key=_id(item["id"])
        if key in seen:
            raise ValueError("duplicate work identifier")
        seen.add(key)
        evidence=item["evidence"]
        work=dict(id=key,kind=_id(item["kind"]),stage=4,evidence=refs(evidence),
                  status="deduced" if informed(evidence) else "assumed",components=[],links=links(item.get("links",[])))
        for k in ("parent","variant"):
            if k in item:
                work[k]=_id(item[k])
        for k in ("form","function"):
            if k in item:
                work[k]=_note(item[k])
        if "orientation" in item:
            work["orientation"]=_vector(item["orientation"],3,1)
        for part in _rows(item["components"],64):
            _record(part,("id","role","shape"),("min","max","outline","z0","z1","evidence","stage","orientation","axis","high_end","thickness"))
            name,role=(_id(part[k]) for k in ("id","role"))
            shape=_enum(part["shape"],{"box","prism","wedge","void","unknown","occluded"},"component shape")
            evidence=part.get("evidence",[])
            stage=part.get("stage",4)
            if type(stage) is not int or stage not in (4,5,6):
                raise ValueError("component stage must be 4, 5 or 6")
            status="deduced" if informed(evidence) else "assumed"
            c=dict(id=name,role=role,stage=stage,evidence=refs(evidence),status=status)
            if "orientation" in part:
                c["orientation"]=_vector(part["orientation"],3,1)
            lower=upper=None
            if ("min" in part or "max" in part) or shape in {"box","wedge","void"}:
                lower=_vector(part.get("min"),3,bound)
                upper=_vector(part.get("max"),3,bound)
                if any(a>=b for a,b in zip(lower,upper)):
                    raise ValueError("component requires positive bounds")
            if shape=="wedge":
                mesh_id=_permitted_mesh_id(key,name)
                axis=_enum(part.get("axis"),{"x","y"},"slope axis")
                high_end=_enum(part.get("high_end"),{"min","max"},"high end of slope")
                thickness=_number(part["thickness"],positive=True,bound=bound) if "thickness" in part else None
                if thickness is not None and lower[2]-thickness < -bound:
                    raise ValueError("sloped slab exceeds relative bound")
                spec["components"].append(_wedge(mesh_id,role,lower,upper,axis,high_end,thickness,stage))
                c.update(occupied="solid",mesh_ids=[mesh_id])
            elif shape in {"box","prism"}:
                primitive={"shape":shape}
                if shape=="box":
                    primitive.update(min=lower,max=upper)
                else:
                    if lower is not None:
                        raise ValueError("prism uses outline and altitudes, not box bounds")
                    primitive.update(outline=[_vector(v,2,bound) for v in _rows(part.get("outline"),64)],
                                     z0=_number(part.get("z0"),bound=bound),
                                     z1=_number(part.get("z1"),bound=bound))
                mesh_id=_permitted_mesh_id(key,name)
                spec["components"].append(_primitive(mesh_id,role,"assumed",primitive,stage))
                c.update(occupied="solid",mesh_ids=[mesh_id])
            else:
                c["occupied"]="free" if shape=="void" and informed(evidence) else (
                    "occluded" if shape=="occluded" else "unknown")
                if c["occupied"]!="free":
                    c["status"]=c["occupied"]
                if lower is not None:
                    c["zone_bounds"]=[list(pair) for pair in zip(lower,upper)]
            work["components"].append(c)
        _unique([c["id"] for c in work["components"]])
        spec["works"].append(work)
    if len(spec["components"])>300:
        raise ValueError("program geometry exceeds component budget")
    spec["work_links"]=links(house.get("work_links",[]))
    lock_names=_unique([_id(k,mesh=True) for k in _rows(program.get("locked_meshes",[]),128)])
    return dict(views=list(by_view.values()),proposals=[spec],baseline_id=candidate,locked_meshes=lock_names)


def execute_program(program):
    """Return all editable stages, along with original hypothesis/decision provenance."""
    manifest=compile_program(program)
    result=reconstruct(manifest)
    if result["stages"][-1]["model"]["rejected_openings"]:
        # An unknown opening stays visible in the report, not modeled as a hole.
        malformed=[r for r in result["stages"][-1]["model"]["rejected_openings"]
                   if r["reason"]!="unconfirmed-opening"]
        if malformed:
            raise ValueError(f"inconsistent façade openings: {malformed}")
    meshes={m["id"] for m in result["stages"][-1]["model"]["meshes"]}
    if not set(manifest["locked_meshes"])<=meshes:
        raise ValueError("at least one declared protected mesh is missing")
    result["program_notes"]={k:deepcopy(program.get(k,[])) for k in ("hypotheses","decisions")}
    result["program_frame"]={"units":"relative","origin":"centre of main footprint at grade",
        "south":"negative y (local reference face, not compass)",
        "east":"positive x","up":"positive z","aperture_u":"from left when seen from outside"}
    return result


def apply_revision(program, revision):
    """Apply finite, named revision operations without coordinates in physical units.

    The original is never mutated. An edit does not by itself establish the
    observation is true. Geometry outside a replaced work remains protected
    in the review loop unless a separate global operation touches that part.
    """
    rev=_record(revision,("id","note","evidence","operations"),("observations",))
    out=deepcopy(program)
    out["id"]=_id(rev["id"])
    if out["id"]==program.get("id","proposal"):
        raise ValueError("revision needs a new candidate ID")
    out["observations"].extend(deepcopy(_rows(rev.get("observations",[]),32)))
    operations=_rows(rev["operations"],12)
    if not operations:
        raise ValueError("empty revision")
    for action in operations:
        _record(action,("op","value"),("target",))
        op=_enum(action["op"],{"set_mass","set_roof","set_openings","set_levels","set_sides",
                                  "add_work","replace_work","remove_work","set_work_links"},"revision action")
        value=deepcopy(action["value"])
        house=out["house"]
        if op=="set_mass":
            house.update(_record(value,("width","depth","height")))
        elif op in {"set_roof","set_openings","set_levels","set_sides","set_work_links"}:
            house[op[4:]]=value
        elif op=="add_work":
            house.setdefault("works",[]).append(value)
        else:
            target=_id(action.get("target"))
            matches=[i for i,w in enumerate(house.get("works",[])) if w["id"]==target]
            if len(matches)!=1:
                raise ValueError("revision targets unknown work")
            if op=="remove_work":
                if value is not None:
                    raise ValueError("remove_work value must be null")
                house["works"].pop(matches[0])
            else:
                if not isinstance(value,dict) or value.get("id")!=target:
                    raise ValueError("replacement must identify the same work")
                if value.get("parent")!=house["works"][matches[0]].get("parent"):
                    raise ValueError("replacement cannot detach its parent")
                house["works"][matches[0]]=value
    out.setdefault("decisions",[]).append({"note":_note(rev["note"]),"evidence": deepcopy(_rows(rev["evidence"],24))})
    compile_program(out)
    return out


def _snapshot(result):
    return result["stages"][-1]["model"]


def _geometry(model):
    return {m["id"]:(m["vertices"],m["faces"]) for m in model["meshes"]}


def _disallowed_changes(before, after, protected):
    different=[k for k in protected if k not in before or k not in after or before[k]!=after[k]]
    return sorted(different)


def _verification(rows):
    out={}
    for r in _rows(rows,120):
        _record(r,("id","source","error","verified"),("maximum",))
        key=_id(r["id"])
        source=_note(r["source"])
        error=_number(r["error"],bound=1e6)
        if error<0 or type(r["verified"]) is not bool or not r["verified"] or key in out:
            raise ValueError("independent checks must be verified, unique nonnegative errors")
        maximum=_number(r["maximum"],bound=1e6) if "maximum" in r else None
        if maximum is not None and maximum<0:
            raise ValueError("hard limit must be nonnegative")
        out[key]=(source,error,maximum)
    return out


def revise_loop(program, propose, verify, *, max_cycles=3, tolerance=1e-8):
    """Rebuild, compare and accept only a Pareto improvement on independent checks.

    propose(current_program, current_result, prior_events) may return an edit;
    a real visual caller supplies photographs and fresh rendered views there.
    verify(model) is a separate trusted callback (never the planning model).
    It returns stable {'id','source','error','verified'} records, optionally
    with 'maximum' for a non-negotiable witness (e.g. a protected void).
    use frozen evidence IDs with the same photo/camera/exposure or a separate
    geometry invariant. Lower error is better. A blank comparison abstains.
    """
    if type(max_cycles) is not int or not 1<=max_cycles<=8:
        raise ValueError("revision budget must be between 1 and 8")
    tolerance=_number(tolerance,bound=.1)
    if tolerance<0:
        raise ValueError("non-regression tolerance must be nonnegative")
    current=deepcopy(program)
    state=execute_program(current)
    events=[]
    best=_verification(verify(deepcopy(_snapshot(state))))
    visited={current.get("id","proposal")}
    for cycle in range(1,max_cycles+1):
        revision=propose(deepcopy(current),deepcopy(state),deepcopy(events))
        if revision is None:
            break
        event={"cycle":cycle,"status":"rejected"}
        try:
            alternative=apply_revision(current,revision)
            key=alternative["id"]
            event["candidate"]=key
            event["revision"]=deepcopy(revision)
            if key in visited:
                raise ValueError("candidate already evaluated")
            visited.add(key)
            revised=execute_program(alternative)
            before,after=map(_geometry,(_snapshot(state),_snapshot(revised)))
            if before==after:
                raise ValueError("revision has no geometric effect")
            locked=set(current.get("locked_meshes",[]))|set(program.get("locked_meshes",[]))
            # Scoped work edits must leave every other mesh identical.
            ops=revision["operations"]
            if all(a["op"] in {"replace_work","remove_work","add_work","set_work_links"} for a in ops):
                changed_works={a["target"] for a in ops if a["op"] in {"replace_work","remove_work"}}
                removable={_permitted_mesh_id(w["id"],c["id"]) for w in current["house"].get("works",[])
                           if w["id"] in changed_works for c in w["components"] if c["shape"] in {"box","prism","wedge"}}
                locked.update(before.keys()-removable)
            regressed=_disallowed_changes(before,after,locked)
            if regressed:
                raise ValueError(f"protected geometry changed: {', '.join(regressed)}")
            new=_verification(verify(deepcopy(_snapshot(revised))))
            if not best or new.keys()!=best.keys() or any((best[k][0],best[k][2])!=(new[k][0],new[k][2]) for k in new):
                raise ValueError("missing or noncomparable independent evidence")
            event["errors"]={k:{"source":new[k][0],"before":best[k][1],"after":new[k][1]} for k in sorted(new)}
            if any(new[k][1]>best[k][1]+tolerance for k in new):
                raise ValueError("an independent check regressed")
            if any(row[2] is not None and row[1]>row[2]+tolerance for row in new.values()):
                raise ValueError("a required independent control still fails")
            if not any(new[k][1]<best[k][1]-tolerance for k in new):
                raise ValueError("no independent check materially improved")
            earlier=next(i for i,(a,b) in enumerate(zip(state["stages"],revised["stages"]),1)
                         if a["geometry_sha256"]!=b["geometry_sha256"])
            event.update(status="accepted_provisional",rollback_to_stage=earlier)
            current,state,best=alternative,revised,new
        except (ValueError,TypeError,KeyError) as err:
            event["reason"]=str(err)
        events.append(event)
    return {"program":current,"reconstruction":state,"events":events,
            "verification_scope":"paired independent checks only; architectural truth and metric scale unproven"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    if args.program.stat().st_size>500_000:
        parser.error("architectural program exceeds JSON size limit")
    result=execute_program(json.loads(args.program.read_text(encoding="utf-8")))
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"reconstruction.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for stage in result["stages"]:
        write_obj(stage["model"],args.out/f"phase-{stage['level']}.obj")


if __name__=="__main__":
    main()
