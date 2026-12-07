"""Private photo observations reduced to architectural claims, without crops or cotes."""
import json
from brickhouse.vision.solid_void import Mouth
from brickhouse.vision.volume_evidence import ViewEvidence, classify_volume


def e(view,kind,*,tied=True,evidence='observed'):
    return ViewEvidence(view,view,kind,evidence=evidence,tied=tied)


def audit():
    # Normalized test volume, not derived geometry or a metric depth prior.
    unit=Mouth(1,0.,1,(-.59,0.),(0.,1.))
    return {
        'p4p5_entry': classify_volume(unit,1.10,views=[
            e('P4','mouth'),e('P5','mouth'),e('P4','dark_patch',tied=False),
            e('P5','dark_patch',tied=False),
            # No calibrated lower bound or two assigned surfaces.
            e('P4','unresolved'),e('P5','unresolved')]),
        'p4p5_outer_corner':classify_volume(unit,1.10,views=[
            e('P4','direction_change'),e('P5','direction_change')]),
        'p3_post_foot':classify_volume(unit,1.10,views=[
            e('P3','foreground'),e('P4','unresolved',tied=False)]),
        'p2_glass_block_control':classify_volume(unit,1.10,views=[
            e('P2','front_surface')]),
    }


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,ensure_ascii=False))
