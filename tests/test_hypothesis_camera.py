from copy import deepcopy

import numpy as np
import pytest

from brickhouse.vision.frozen_camera import look_at
from brickhouse.vision.hypothesis_camera import compare_camera_hypotheses


def scene():
    pytest.importorskip("cv2")
    pytest.importorskip("scipy")
    points = {"wall-left-foot": [-2, 0, 0], "wall-right-foot": [2,0,0],
              "wall-left-eave": [-2,0,3], "wall-right-eave": [2,0,3],
              "window-header-left": [-1,0,2], "window-header-right": [.6,0,2],
              "wall-side-low": [2,2,0], "wall-side-high": [2,2,3],
              "roof-ridge": [2,1.3,4], "porch-post-base": [.8,-1.7,0]}
    cameras = {"P1":look_at((4,-9,4), (0,.4,1.5), 650, (840,640)),
               "P2":look_at((6,-7,3), (0,.4,1.5), 500, (840,640))}
    observations = {}
    for view, cam in cameras.items():
        labels = list(points)
        pixels = dict(zip(labels,cam.project(list(points.values()))[0].tolist()))
        observations[view] = dict(fit={k:pixels[k] for k in labels[:-2]},
                                  reserved={k:pixels[k] for k in labels[-2:]},
                                  groups={k:k.rsplit("-",1)[0] if k.startswith("window") else
                                           "host" if k.startswith("wall") else k
                                           for k in labels})
    priors = {k:dict(image_size=[840,640],focal_px_options=[500,575,650],center_bounds=[
                       [1,-20,.4],[15,-2,8]]) for k in cameras}
    return points, cameras, observations, priors


def test_recompute_both_cameras_and_prefer_held_surfaces():
    true, cams, obs, priors = scene()
    alternate=deepcopy(true)
    alternate["wall-side-high"][1] *= 1.28
    alternate["wall-side-low"][1] *= 1.28
    alternate["roof-ridge"] = [2,1.6,3.8]
    alternate["porch-post-base"] = [.8,-1.1,0]
    h={"compact":alternate,"reference":true}
    starting=deepcopy(h)
    q=compare_camera_hypotheses(h,obs,priors=priors)
    assert h==starting
    assert q["preferred"]=="reference"
    for photo in cams:
        real=q["candidates"]["reference"][photo]
        alt=q["candidates"]["compact"][photo]
        assert real["fit"]["rms_px"]<.0005
        assert real["reserved"]["rmse_px"]<.0005
        assert not np.allclose(real["camera"]["center"], alt["camera"]["center"])
        assert real["camera"]["focal_px"]==cams[photo].focal_px
        assert not set(real["fit_ids"])&set(real["reserved_ids"])


def test_reserve_coordinates_do_not_participate_in_camera_or_focal_choice():
    true,_cams,obs,priors=scene()
    h={"a":true,"b":true}
    a=compare_camera_hypotheses(h,obs,priors=priors)
    changed=deepcopy(obs)
    changed["P1"]["reserved"]["roof-ridge"][0]+=13.
    b=compare_camera_hypotheses(h,changed,priors=priors)
    assert a["seals"]["fit_sha256"]==b["seals"]["fit_sha256"]
    assert a["seals"]["reserved_sha256"]!=b["seals"]["reserved_sha256"]
    assert a["candidates"]["a"]["P1"]["camera"]==b["candidates"]["a"]["P1"]["camera"]
    assert a["candidates"]["a"]["P1"]["profile"]==b["candidates"]["a"]["P1"]["profile"]
    assert a["preferred"] is None
    assert b["preferred"] is None


def test_semantic_train_holdout_overlap_across_views_fails():
    true,_cams,obs,priors=scene()
    obs["P1"]["groups"]["roof-ridge"]="host"
    with pytest.raises(ValueError,match="semantic groups"):
        compare_camera_hypotheses({"a":true,"b":true},obs,priors=priors)


def test_abstain_when_disjoint_reserved_groups_disagree():
    true,_cams,obs,priors=scene()
    wrong=deepcopy(true)
    wrong["porch-post-base"][0]+=.45
    a=deepcopy(true)
    a["roof-ridge"][2]-=.4
    q=compare_camera_hypotheses({"a":a,"b":wrong},obs,priors=priors)
    assert q["preferred"] is None
    assert q["status"]=="differences_small_or_controls_disagree"


def test_invalid_or_noncommon_protocol_rejected_and_one_group_never_wins():
    true,_cams,obs,priors=scene()
    malformed=deepcopy(priors)
    malformed["P2"]["center_bounds"][1][0]=float("inf")
    with pytest.raises(ValueError,match="finite"):
        compare_camera_hypotheses({"a":true,"b":true},obs,priors=malformed)
    for o in obs.values():
        o["groups"]["roof-ridge"]=o["groups"]["porch-post-base"]="same-assembly"
    q=compare_camera_hypotheses({"a":true,"b":true},obs,priors=priors)
    assert q["preferred"] is None
    assert q["status"]=="need_two_independent_reserved_feature_groups"


def test_optical_envelope_refuses_single_camera_win_when_admissible_pose_reverses():
    from brickhouse.vision.hypothesis_camera import _optical_envelope

    def audit(porch, roof):
        return dict(reserved=dict(group_rmse_px=dict(porch=porch[0], roof=roof[0])),
                    focal_sensitivity_not_used_for_selection=[
                        dict(reserved_balanced_px=(p+r)/2, reserved_group_rmse_px=dict(porch=p,roof=r),
                             center_on_prior_limit=False) for p,r in zip(porch,roof)])

    fits={"a":{"P1":audit([2,10],[3,12])},"b":{"P1":audit([6,7],[7,8])}}
    result=_optical_envelope(fits,True,["porch","roof"],1,1)
    assert result["preferred"] is None
    assert result["paired"][0]["lower_px"]<0<result["paired"][0]["upper_px"]
    fits["a"]["P1"]=audit([2,3],[3,4])
    assert _optical_envelope(fits,True,["porch","roof"],1,1)["preferred"]=="a"
    fits["a"]["P1"]["focal_sensitivity_not_used_for_selection"][1]["center_on_prior_limit"]=True
    assert _optical_envelope(fits,True,["porch","roof"],1,1)["preferred"] is None


def test_absolute_fit_budget_rejects_least_bad_camera():
    true,_cams,obs,priors = scene()
    obs["P1"]["fit"]["window-header-right"][0] += 28
    r=compare_camera_hypotheses({"a":true,"b":true},obs,priors=priors,max_fit_rms_px=1.5)
    assert r["candidates"]["a"]["P1"]["status"]=="fit_landmarks_above_error_budget"
    assert r["preferred"] is None
    assert r["optical_envelope"]["preferred"] is None


def test_reserved_vanishing_direction_does_not_steer_fit_or_disguise_mismatch():
    true,cams,obs,priors=scene()
    for v,o in obs.items():
        projection,_=cams[v].project([[1,0,0],[1,0,3]])
        o["axis_reserved"]={"plumb":dict(axis=[0,0,1],segment=projection.tolist(),group="unfitted-plumb")}
    x=compare_camera_hypotheses({"a":true,"b":true},obs,priors=priors)
    assert x["candidates"]["a"]["P1"]["reserved_directions"]["by_group_median_deg"]["unfitted-plumb"] < .001
    ob=deepcopy(obs)
    # Swap the same pictured segment to the wrong claimed orientation.
    ob["P1"]["axis_reserved"]["plumb"]["axis"]=[1,0,0]
    y=compare_camera_hypotheses({"a":true,"b":true},ob,priors=priors)
    assert x["seals"]["fit_sha256"]==y["seals"]["fit_sha256"]
    assert x["seals"]["reserved_sha256"]!=y["seals"]["reserved_sha256"]
    assert x["candidates"]["a"]["P1"]["camera"]==y["candidates"]["a"]["P1"]["camera"]
    assert y["candidates"]["a"]["P1"]["reserved_directions"]["by_group_median_deg"]["unfitted-plumb"] > 30
    ob["P1"]["axis_reserved"]["plumb"]["group"]="host"
    with pytest.raises(ValueError,match="semantic groups"):
        compare_camera_hypotheses({"a":true,"b":true},ob,priors=priors)
