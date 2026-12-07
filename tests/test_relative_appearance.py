from dataclasses import replace

import numpy as np
import pytest

from brickhouse.render_inspection import Camera, MeshObject
from scripts.benchmark_relative_appearance import (
    Fit, eave_pose, iou, linked_garden_level, project, undirected, wave_distance,
)


def test_perspective_and_ortho_keep_independent_scale():
    camera=Camera("test",(0,-5,0),(0,0,0),2.,focal_px=500.)
    pixels=project(((0,0,0),(1,0,0)),camera,(1000,800))
    assert np.allclose(pixels,[(500,400),(600,400)])
    oblique=replace(camera,focal_px=None)
    assert np.allclose(project(((0,0,0),(1,0,0)),oblique,(1000,800)),[(500,400),(900,400)])
    assert project(((0,-6,0),),camera,(1000,800)) is None


def test_angles_ignore_edge_direction_and_cover_wrap():
    a=undirected(np.array([[0,0],[.01,1]]))
    b=undirected(np.array([[.01,-1],[0,0]]))
    assert wave_distance(a,b)==pytest.approx(1.145877,rel=1e-5)


def test_iou_does_not_count_no_observation_as_match():
    a=np.zeros((3,4),dtype=bool)
    assert iou(a,a) is None
    b=a.copy();b[0,0]=True
    assert iou(a,b)==0


def test_linked_material_joint_and_street_remain_distinct():
    face=(((0,0,.2),(1,0,.2),(1,0,.3)),)
    roof=MeshObject("street-wall",face)
    wood=MeshObject("timber-deck",face)
    stone=MeshObject("portal-lintel",face)
    out=linked_garden_level((roof,wood,stone),-.06)
    assert out[0]==roof
    assert out[1].triangles==out[2].triangles
    assert out[1].triangles[0][-1][2]==pytest.approx(.24)
    with pytest.raises(ValueError):
        linked_garden_level((roof,wood,stone),-.5)
