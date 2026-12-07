"""Review declared geometry witnesses from Blender; preserve abstentions."""
import json,sys
from pathlib import Path
from brickhouse.vision.assembly_relations import Part,Link,infer_relationships

wanted={
 ('post','post_beam','supports'),('post','court_under_post','founded_on'),('post_beam','deck','supports'),
 ('low_arrival','turn','meets_level'),('high_departure','turn','meets_level'),
 ('high_arrival','concrete','meets_level'),('pignon_door','public_sill','walkable_threshold'),
 ('garden_access','garden_sill','walkable_threshold'),('garden_access','concrete','walkable_threshold'),
 ('recess_door','recess_sill','walkable_threshold'),('roof_eave','wall_top','borne_by'),
 ('window_top','wall_host_envelope','hosted_in'),('window_top','floor_hypothesis_window','serves_level'),
 ('sloped_parapet_unknown','turn','guards'),
}

def check(path):
    data=json.loads(Path(path).read_text())
    r=infer_relationships([Part(**p) for p in data['parts']],links=[Link(**l) for l in data['links']],
                          tolerance=.03, transition_tolerance=.065)
    report={'mode':data['mode'],'post_overlap_model_units':round(data['post_overlap'],5),
            'deck_chains':r['chains'],'selected_relations':[
                row for row in r['relations'] if (row['a'],row['b'],row['mode']) in wanted]}
    return report


if __name__=='__main__':
    print(json.dumps([check(p) for p in sys.argv[1:]],indent=2))
