import pytest
from brickhouse.vision.architectural_join import CellBox, FaceEdge, relate_edges, union_shell


def edge(pts,vis="visible",group="building"):
    return FaceEdge("named",group,*pts,vis)


def test_edges_need_finite_overlap_and_proximity():
    a=edge(((0,0,0),(0,0,2)))
    assert relate_edges(a,edge(((0,0,3),(0,0,4))))["state"]=="separate_in_model"
    assert relate_edges(a,edge(((.09,0,0),(.09,0,2))))["state"]=="separate_in_model"
    assert relate_edges(a,edge(((.01,0,2),(.01,0,1)), group="stair"))["cross_ensemble"]


def test_foreground_and_hidden_do_not_prove_continuity():
    a=edge(((0,0,0),(0,0,2)))
    assert relate_edges(a,edge((a.p,a.q),"foreground"))["state"]=="foreground_not_architecture"
    assert relate_edges(a,edge((a.p,a.q),"hypothesized"))["state"]=="joined_in_hypothesis_only"
    assert relate_edges(a,edge((a.p,a.q)))["state"]=="compatible_bounded_edge_not_structural_proof"


def test_shell_removes_partition_faces_without_filling_a_passage():
    b=CellBox((0,0,0),(3,3,3))
    shell, audit=union_shell([b], empty=[CellBox((1,0,0),(2,3,2))])
    assert audit["edge_closed_manifold"] and audit["occupied_cells"]==5
    # Nothing fills the hole in the front plane of the shell.
    for tri in shell.triangles:
        if all(y==0 for x,y,z in tri):
            x,_,z=(sum(v[k] for v in tri)/3 for k in range(3))
            assert not (1<x<2 and 0<z<2)


def test_touching_only_at_edge_does_not_make_manifold_solid():
    a=CellBox((0,0,0),(1,1,1))
    b=CellBox((1,1,0),(2,2,1))
    _, audit=union_shell([a,b])
    assert audit["nonmanifold_edges"]==1


def test_invalid_or_empty_cells():
    a=CellBox((0,0,0),(1,1,1))
    with pytest.raises(ValueError):
        union_shell([a],empty=[a])
    with pytest.raises(ValueError):
        union_shell([CellBox((0,0,0),(0,1,1))])


def test_find_shared_edge_of_finite_faces_without_extending():
    from brickhouse.vision.architectural_join import BoundedFace, candidate_face_joins
    a=BoundedFace("front","portal",((0,0,0),(2,0,0),(2,0,2),(0,0,2)))
    b=BoundedFace("side","portal",((2,0,0),(2,1,0),(2,1,2),(2,0,2)))
    elsewhere=BoundedFace("side","portal",tuple((x,y,z+3) for x,y,z in b.ring))
    assert candidate_face_joins(a,b)[0]["overlap"]==2
    assert not candidate_face_joins(a,elsewhere)
