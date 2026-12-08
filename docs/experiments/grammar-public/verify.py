"""Feed explicit model witnesses to BOLDÜNGO, not projected darkness or angles."""
from brickhouse.vision.architectural_grammar import inspect_assembly
from brickhouse.vision.assembly_relations import Part as Witness


def audit(name, parts):
    by_id={p.id:p for p in parts}

    def boxed(id, role):
        p=by_id[id]
        return Witness(id,role,tuple(float(x) for x in p.v.min(0)),
                       tuple(float(x) for x in p.v.max(0)), 'inferred')

    if name=='red':
        # The model places a continuous wall segment under each side of the
        # wing. AABB bearing screen is intentionally conservative for this
        # pitched roof; the grade and rear of the garden arched mouth are unknown.
        return inspect_assembly('roof_gable',{
            'roof':boxed('steep_wing_roof','roof'),
            'support':boxed('projecting_wing_left_wall_0_top','wall'),
            'gable':boxed('brick_gable_end','gable'),
            'chimney':boxed('brick_chimney_1','chimney')
        })
    if name=='gropius':
        # This is the boundary of the non-solid threshold, not a fictitious
        # glazed door leaf. Façade span describes the host, not a filled solid.
        threshold=Witness('upper_wall_clear_threshold','door',(7.32,0,2.85),(8.2,.17,4.39),'inferred')
        host=Witness('host_front_facade_extent','wall',(0,0,.3),(8.4,.17,4.76),'inferred')
        return inspect_assembly('wall_door',{'opening':threshold,'wall':host,'level':boxed('landing_link','landing')})
    if name=='rietveld':
        return inspect_assembly('parapet',{
            'guard':boxed('white_front_balustrade','parapet'),
            'level':boxed('elevated_outer_floor','deck')
        })
    raise KeyError(name)
