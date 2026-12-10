"""Refit a pinhole camera for each *frozen* geometry using the same evidence budget.

The reservation is a protocol, not a way to make reused landmarks blind. Freeze
semantic correspondences, image coordinates, priors and geometry independently
of these scores. Views need not share calibrated extrinsics; each gets its own
profile, under identical assumptions for all geometries.
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
from itertools import combinations

import numpy as np

from .frozen_camera import CameraPose, fit_camera_profile

_SCHEMA = "boldungo.camera-hypotheses.v1"


def _vector(value, dimensions):
    result = np.asarray(value, dtype=float)
    if result.shape != (dimensions,) or not np.isfinite(result).all():
        raise ValueError(f"expected finite {dimensions}-vector")
    return result


def _identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("use nonempty stable IDs")
    return value


def _digest(obj):
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(s.encode()).hexdigest()


def _direction_rows(value, w, h):
    if not isinstance(value, Mapping):
        raise ValueError("axis witnesses must be keyed by stable ID")
    out={}
    for key, line in value.items():
        _identifier(key)
        if set(line)!={"axis","segment","group"}:
            raise ValueError("axis witness requires axis, segment, group")
        axis=_vector(line["axis"],3)
        ends=np.asarray(line["segment"],float)
        if (np.linalg.norm(axis)<1e-8 or ends.shape!=(2,2) or not np.isfinite(ends).all()
                or np.any(ends<0) or np.any(ends >= [w,h]) or np.linalg.norm(ends[1]-ends[0])<8):
            raise ValueError("direction witnesses require a nonzero axis and visible segment >=8 px")
        out[key]={"axis":(axis/np.linalg.norm(axis)).tolist(),"segment":ends.tolist(),"group":_identifier(line["group"])}
    return out


def _directions(pose, lines):
    # Homogeneous form: the predicted vanishing point need not be finite.
    # The normalized line-angle error is separate from point RMSE.
    groups={}
    degenerate=[]
    for key, line in lines.items():
        axis=np.asarray(line["axis"])
        ends=np.asarray(line["segment"])
        x,y,z=np.asarray(pose.rotation_rows) @ axis
        v=pose.focal_px*np.array([x,y])+(np.asarray(pose.principal)-ends.mean(axis=0))*z
        d=ends[1]-ends[0]
        if np.linalg.norm(v)<1e-8:
            degenerate.append(key);continue
        r=abs(v[0]*d[1]-v[1]*d[0])/(np.linalg.norm(v)*np.linalg.norm(d))
        groups.setdefault(line["group"],[]).append(float(np.degrees(np.arcsin(np.clip(r,0,1)))))
    return {"by_group_median_deg":{k:float(np.median(v)) for k,v in sorted(groups.items())},
            "direction_count":sum(map(len,groups.values())),"degenerate_ids":degenerate}



def _prepare(observations, priors):
    if not observations or set(observations) != set(priors):
        raise ValueError("prepare exactly one prior for every compared photo")
    views = {}
    seen_fit, seen_reserved = set(), set()
    for name in sorted(observations):
        _identifier(name)
        o, p = observations[name], priors[name]
        if not {"fit", "reserved", "groups"} <= set(o) <= {"fit", "reserved", "groups","axis_fit","axis_reserved"}:
            raise ValueError("view requires fit, reserved and groups")
        fit, reserved, groups = [o[k] for k in ("fit", "reserved", "groups")]
        if not all(isinstance(x, Mapping) for x in (fit, reserved, groups)):
            raise ValueError("landmarks and groups must be keyed by semantic ID")
        if len(fit) < 6 or not reserved or set(fit) & set(reserved):
            raise ValueError("six fitting and at least one disjoint reserved landmark required")
        if set(groups) != set(fit) | set(reserved):
            raise ValueError("specify a semantic group for each landmark, not for unused points")
        for key in groups:
            _identifier(key)
            _identifier(groups[key])
        f, r = {groups[k] for k in fit}, {groups[k] for k in reserved}
        if len(f) < 2:
            raise ValueError("fitting needs at least two semantic groups per photo")
        seen_fit.update(f)
        seen_reserved.update(r)
        if set(p) - {"image_size", "focal_px_options", "center_bounds", "initial"}:
            raise ValueError("unknown camera prior field")
        w, h = _vector(p["image_size"], 2).tolist()
        if min(w, h) <= 0 or int(w) != w or int(h) != h:
            raise ValueError("image_size must be positive integer raster dimensions")
        axis_fit=_direction_rows(o.get("axis_fit",{}),w,h)
        axis_reserved=_direction_rows(o.get("axis_reserved",{}),w,h)
        if set(axis_fit)&set(axis_reserved):
            raise ValueError("axis witness IDs must be disjoint")
        seen_fit.update(v["group"] for v in axis_fit.values())
        seen_reserved.update(v["group"] for v in axis_reserved.values())
        coords = {k: _vector(v, 2).tolist() for s in (fit, reserved) for k, v in s.items()}
        if any(not (0 <= x < w and 0 <= y < h) for x, y in coords.values()):
            raise ValueError("landmarks must be in the actual working raster")
        lo, hi = [_vector(x, 3) for x in p["center_bounds"]]
        if np.any(lo >= hi):
            raise ValueError("camera center needs finite physical bounds")
        focal = sorted(set(map(float, p["focal_px_options"])))
        if not focal or len(focal) > 24 or not np.isfinite(focal).all() or focal[0] <= 0:
            raise ValueError("one to 24 fixed, positive focal options per photo")
        initial = p.get("initial")
        if initial is not None and (not isinstance(initial, CameraPose) or tuple(initial.image_size) != (w, h)):
            raise ValueError("initial must be a CameraPose in the same raster")
        views[name] = dict(fit=sorted(fit), reserved=sorted(reserved), groups=dict(groups), coordinates=coords,
                           image_size=[int(w), int(h)], focal_px_options=focal,
                           center_bounds=[lo.tolist(), hi.tolist()], initial=initial, axis_fit=axis_fit, axis_reserved=axis_reserved)
    if seen_fit & seen_reserved:
        raise ValueError("semantic groups must not appear in both fitting and reservation, even across views")
    return views


def _score(pose, world, pixels, gids):
    proj, depth = pose.project(world)
    if np.any(depth <= 0) or not np.isfinite(proj).all():
        return None
    d = np.linalg.norm(proj - pixels, axis=1)
    group = {k: float(np.sqrt(np.mean(d[gids == k]**2))) for k in sorted(set(gids))}
    return dict(pixel_errors=d.tolist(), rmse_px=float(np.sqrt(np.mean(d*d))),
                group_rmse_px=group, balanced_px=float(np.mean(list(group.values()))))


def _optical_envelope(fits, eligible, groups, min_gain_px, max_regression_px):
    """Treat near-tied fit-only cameras as nuisance parameters, not votes.

    Each reserved group contributes once, even if seen in several photos.
    The lower/upper endpoints bound arbitrary independent choices from the
    finite retained profiles; they are not statistical confidence limits.
    """
    if not eligible or len(groups) < 2:
        return dict(status="insufficient_independent_controls", preferred=None, paired=[])
    if any(not q["focal_sensitivity_not_used_for_selection"] or any(
            x["reserved_balanced_px"] is None or x["center_on_prior_limit"]
            for x in q["focal_sensitivity_not_used_for_selection"])
           for by_photo in fits.values() for q in by_photo.values()):
        return dict(status="admissible_pose_on_limit_or_unprojectable", preferred=None, paired=[])
    wins = {k:set() for k in fits}
    paired=[]
    for a,b in combinations(fits,2):
        intervals=[]
        for photo, qa in fits[a].items():
            qb=fits[b][photo]
            for group in qa["reserved"]["group_rmse_px"]:
                va=[x["reserved_group_rmse_px"][group] for x in qa["focal_sensitivity_not_used_for_selection"]]
                vb=[x["reserved_group_rmse_px"][group] for x in qb["focal_sensitivity_not_used_for_selection"]]
                intervals.append(dict(photo=photo, group=group, lower_px=min(va)-max(vb), upper_px=max(va)-min(vb)))
        def mean(bound):
            return float(np.mean([np.mean([x[bound] for x in intervals if x["group"]==g]) for g in groups]))
        lo,hi=mean("lower_px"),mean("upper_px")
        pref=None
        if hi < -min_gain_px and max(x["upper_px"] for x in intervals) <= max_regression_px:
            pref=a
        elif lo > min_gain_px and min(x["lower_px"] for x in intervals) >= -max_regression_px:
            pref=b
        if pref: wins[pref].add(b if pref==a else a)
        paired.append(dict(a=a,b=b,lower_px=lo,upper_px=hi,preferred=pref,controls=intervals))
    best=[k for k in wins if len(wins[k])==len(fits)-1]
    return dict(status="robust_reserved_preference" if best else "pose_or_control_ambiguity",
                preferred=best[0] if best else None, paired=paired)


def compare_camera_hypotheses(hypotheses, observations, *, priors,
                              min_gain_px=1.5, max_group_regression_px=None, sigma_px=3.0, max_fit_rms_px=None):
    """Fit each geometry/photo pair, then access the reserved pixels once fit is frozen.

    Inputs use the same local world frame and units. Keys in `groups` must denote
    independently chosen structural features (not different names for adjoining
    samples on the same border). The caller must attest semantic matches and
    that a point is visible; no automatic registration or leak detector.
    Return a relative comparison, never a metric calibration or a geometry edit.
    """
    if not isinstance(hypotheses, Mapping) or not 2 <= len(hypotheses) <= 16:
        raise ValueError("supply two to 16 frozen geometries")
    max_group_regression_px = min_gain_px if max_group_regression_px is None else max_group_regression_px
    if not np.isfinite([min_gain_px, max_group_regression_px, sigma_px]).all() or min_gain_px <= 0 or max_group_regression_px < 0 or sigma_px <= 0:
        raise ValueError("positive error scale/gain, nonnegative allowed group regression required")
    if max_fit_rms_px is not None and (not np.isfinite(max_fit_rms_px) or max_fit_rms_px<=0):
        raise ValueError("max_fit_rms_px must be positive and finite")
    protocol = _prepare(observations, priors)
    keys = sorted({k for o in protocol.values() for k in o["groups"]})
    scenes = {}
    for geometry, xyz in sorted(hypotheses.items()):
        _identifier(geometry)
        if not isinstance(xyz, Mapping) or not set(keys).issubset(xyz):
            raise ValueError("geometries must represent the same fitting and reserved features")
        scenes[geometry] = {k: _vector(xyz[k], 3).tolist() for k in keys}
    protocol_record = {v: {**o, "initial": o["initial"].serializable() if o["initial"] else None}
                       for v, o in protocol.items()}
    seals = dict(fit_sha256=_digest({v: {k: o[k] for k in ("fit","image_size","focal_px_options","center_bounds","initial","axis_fit")}
                                    | {"samples": {k: [o["coordinates"][k], o["groups"][k]] for k in o["fit"]}}
                                    for v,o in protocol_record.items()}),
                 reserved_sha256=_digest({v: {"points":{k: [o["coordinates"][k], o["groups"][k]] for k in o["reserved"]}, "axes":o["axis_reserved"]}
                                          for v, o in protocol_record.items()}),
                 hypotheses_sha256={k: _digest(xyz) for k, xyz in scenes.items()})
    runs = {}
    # Do NOT pass reserve coordinates, reserve landmark IDs or reserve geometry to
    # either optimization or focal selection.
    for geometry, xyz in scenes.items():
        runs[geometry] = {}
        for photo, o in protocol.items():
            f = o["fit"]
            fit_xyz = [xyz[k] for k in f]
            fit_uv = [o["coordinates"][k] for k in f]
            try:
                profile = fit_camera_profile(fit_xyz, fit_uv, groups=[o["groups"][k] for k in f],
                                             image_size=o["image_size"], focal_px_options=o["focal_px_options"],
                                             center_bounds=o["center_bounds"], initial=o["initial"], sigma_px=sigma_px,
                                             axis_lines=[(l["axis"],l["segment"]) for l in o["axis_fit"].values()])
            except ValueError:
                profile = ()
            runs[geometry][photo] = profile if profile else []
    fits, errors = {}, {}
    can_rank = True
    for geometry, xyz in scenes.items():
        fits[geometry], errors[geometry] = {}, {}
        for photo, o in protocol.items():
            profile = runs[geometry][photo]
            if not profile:
                fits[geometry][photo] = {"status": "no_plausible_fit"}
                can_rank = False
                continue
            pose, diag = profile[0]
            rr = o["reserved"]
            world = [xyz[k] for k in rr]
            pixels = np.asarray([o["coordinates"][k] for k in rr])
            gids = np.asarray([o["groups"][k] for k in rr])
            score = _score(pose, world, pixels, gids)
            poor_fit = max_fit_rms_px is not None and diag["rms_px"] > max_fit_rms_px
            normalized = (np.asarray(pose.center) - o["center_bounds"][0]) / np.diff(o["center_bounds"], axis=0)[0]
            on_limit = bool(np.any((normalized < .005) | (normalized > .995)))
            fcoords = np.asarray([xyz[k] for k in o["fit"]])
            rank = int(np.linalg.matrix_rank(fcoords - fcoords.mean(axis=0)))
            # This diagnostic cannot choose a camera; it exposes optical ambiguity
            # among separately trained candidates within the annotation noise.
            rms_max = diag["rms_px"] + sigma_px/3
            sensitivity = []
            for other, fit_diag in profile:
                if fit_diag["rms_px"] <= rms_max:
                    audit = _score(other, world, pixels, gids)
                    other_center = (np.asarray(other.center) - o["center_bounds"][0]) / np.diff(o["center_bounds"], axis=0)[0]
                    sensitivity.append({"focal_px":other.focal_px,
                                        "center_on_prior_limit": bool(np.any((other_center < .005) | (other_center > .995))),
                                        "reserved_group_rmse_px": audit["group_rmse_px"] if audit else None,
                                        "fit_rms_px":fit_diag["rms_px"],
                                        "reserved_balanced_px": audit["balanced_px"] if audit else None})
            fits[geometry][photo] = {"status": "projected_reserved" if score else "reserved_not_projectable",
                                     "camera": pose.serializable(), "fit": diag, "fit_ids": o["fit"],
                                     "reserved_ids": rr, "reserved": score, "center_on_prior_limit": on_limit,
                                     "fit_landmark_rank": rank,
                                     "fit_directions":_directions(pose,o["axis_fit"]),
                                     "reserved_directions":_directions(pose,o["axis_reserved"]), "focal_sensitivity_not_used_for_selection": sensitivity,
                                     "profile": [{"focal_px": c.focal_px, "fit_robust_cost": d["robust_cost"]}
                                                 for c, d in profile]}
            if poor_fit:
                fits[geometry][photo]["status"] = "fit_landmarks_above_error_budget"
            if not score or on_limit or poor_fit:
                can_rank = False
            if score:
                errors[geometry].update({(photo,g): e for g,e in score["group_rmse_px"].items()})
    reserves = {g for _, g in next(iter(errors.values())).keys()}
    comparisons, wins_against = [], {k:set() for k in scenes}
    if can_rank:
        for a,b in combinations(scenes, 2):
            diffs = {k: errors[a][k] - errors[b][k] for k in errors[a]}
            group_mean = {g: float(np.mean([d for (_v,k),d in diffs.items() if k==g])) for g in sorted(reserves)}
            delta = float(np.mean(list(group_mean.values())))
            winner = None
            if delta < -min_gain_px and max(diffs.values()) <= max_group_regression_px:
                winner = a
            elif delta > min_gain_px and min(diffs.values()) >= -max_group_regression_px:
                winner = b
            if winner:
                wins_against[winner].add(b if winner == a else a)
            comparisons.append({"a":a,"b":b,"a_minus_b_balanced_px":delta,
                                "by_photo_and_group":[{"photo":v,"group":g,"a_minus_b_px":d}
                                                      for (v,g),d in sorted(diffs.items())],
                                "preference":winner})
    winners = [k for k in scenes if len(wins_against[k]) == len(scenes)-1]
    winner = winners[0] if can_rank and len(winners)==1 and len(reserves)>=2 else None
    reason = ("paired_reserved_preference" if winner else
              "no_common_plausible_fit_or_camera_on_limit" if not can_rank else
              "need_two_independent_reserved_feature_groups" if len(reserves)<2 else
              "differences_small_or_controls_disagree")
    return dict(schema=_SCHEMA, seals=seals, candidates=fits, paired=comparisons,
                preferred=winner, status=reason, min_gain_px=min_gain_px,
                optical_envelope=_optical_envelope(fits,can_rank,sorted(reserves),min_gain_px,max_group_regression_px),
                max_group_regression_px=max_group_regression_px,
                scope="relative under the same bounded pinhole assumptions; not metric calibration")
