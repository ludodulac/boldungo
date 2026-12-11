import numpy as np
from brickhouse.vision.architectural_bridge import fuse, iou, relations

def prop(role, box, count=3, stable=True):
    return {"role":role,"box_xyxy":box,"agreement":{"both_vocabularies":stable,
              "both_rasters":stable,"count":count}}

def evidence():
    return np.zeros((100,100)),np.zeros((100,100)),np.zeros((100,100))

def test_same_pixels_do_not_erase_window_door_conflict():
    m,z,a=evidence()
    pp=fuse([prop("window",[5,5,45,95]),prop("door",[5,5,45,95])],m,z,a)
    assert all(c["opening_ambiguous"] for c in pp)

def test_mask_can_promote_repeated_window_but_not_one_hallucination():
    m,z,a=evidence()
    m[10:30,10:30]=8
    c=prop("window",[10,10,30,30],count=2,stable=False)
    assert fuse([c],m,z,a)[0]["same_role_multimethod"]
    c["agreement"]["count"]=1
    assert not fuse([c],m,z,a)[0]["keep"]

def test_beam_has_no_segformer_vote():
    m,z,a=evidence()
    assert fuse([prop("beam",[10,10,30,30])],m,z,a)[0]["semantic_fraction"] is None

def test_occlusion_and_contact_are_distinct():
    m,z,a=evidence()
    z[7:70,15:35]=a[7:70,15:35]=1.
    z[27:70,20:29]=a[27:70,20:29]=0.
    post=prop("post",[20,20,29,71])
    beam=prop("beam",[5,7,60,20])
    keep=fuse([post,beam],m,z,a)
    # Agreement in image silhouette, conflict in depth challenges contact.
    a[21:27,20:29]=0.
    assert not relations(keep,z,a)
    a[:]=z
    rel=relations(keep,z,a)
    assert len(rel)==1 and rel[0]["state"]=="candidate_2d_contact_not_structural_proof"

def test_recession_does_not_invent_void_or_shadow_from_color():
    m,z,a=evidence()
    x=prop("post",[15,12,25,75]); y=prop("post",[72,12,82,75])
    ps=fuse([x,y],m,z,a)
    for plane in [z,a]:
        plane[12:75,15:25]=plane[12:75,72:82]=1.
    rel=relations(ps,z,a)
    assert len(rel)==1 and rel[0]["state"]=="possible_recess_occupancy_unknown"
    assert not relations(ps,z,np.zeros_like(a))

def test_touching_only_boxes_have_no_shared_area():
    assert iou((0,0,10,10),(10,0,20,10))==0

def test_wrong_depth_order_and_unresolved_are_reported_separately():
    from experiment import review_depth
    m,z,a=evidence()
    a[20:48,20:48]=1.
    z[:]=a
    rows=[["v","target",[51,51],[40,40]]]
    assert review_depth("v",z,a,rows)[0]["state"]=="opposite_order"
    assert review_depth("v",z,-a,rows)[0]["state"]=="unresolved"

def test_nosing_requires_three_distinct_levels_not_parallel_wall_grooves():
    from brickhouse.vision.architectural_bridge import repeated_nosings
    assert repeated_nosings([0,0,100,100],[[15,20,50,20],[20,30,57,31],[24,41,60,42]])
    assert not repeated_nosings([0,0,100,100],[[15,20,15,51],[20,20,20,49],[24,21,24,52]])
    assert not repeated_nosings([0,0,100,100],[[15,20,50,20],[15,21,50,21],[14,22,51,22]])

def test_repeated_same_class_ambiguous_texture_does_not_merge_instances():
    from experiment import same_object
    uv=np.array([[10,10],[19,12],[23,20],[14,25],[27,29]])
    a=[{**prop("window",[4,4,36,36]),"keep":True}]
    b=[{**prop("window",[4,4,36,36]),"keep":True},
       {**prop("window",[6,6,40,40]),"keep":True}]
    assert len(same_object((uv,uv),a,b[:1]))==1
    assert same_object((uv,uv),a,b)==[]
    assert same_object((uv,uv+50),a,b)==[]
