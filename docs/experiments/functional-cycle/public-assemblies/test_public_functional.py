import json
from pathlib import Path
import unittest

from held import contains
from questions import DATA, replay

class PublicFunctional(unittest.TestCase):
    def test_only_confirmed_volume_is_modified(self):
        for key in DATA:
            a=replay(key)
            p=DATA[key]["part"]
            self.assertEqual(len(a["selected_questions"]["questions"]),1)
            self.assertEqual(a["frozen_autonomous"]["objects"][p]["occupancy"],"unknown")
            self.assertEqual(a["observer_substitute"]["affected"],[p])
            self.assertEqual(a["observer_substitute"]["state"]["objects"][p]["occupancy"],"free_to_door")

    def test_report_does_not_count_false_walls_or_unknown_interior_as_correct(self):
        # Recorded Blender witness outputs, not a pure unit test of ray-casting.
        a=json.loads(Path(__file__).with_name("results.json").read_text())
        for key,views,size in [("entry",("4","3"),6),("herz",("4","5"),9)]:
            obj=a[key]
            self.assertEqual(obj["unknown_filled"]["inspection_issues"],{"blocked_void":9,"sample_unknown":1})
            self.assertEqual(obj["resolved"]["inspection_issues"],{"sample_unknown":1,"void_clear_at_sample":9})
            for v in views:
                self.assertEqual(obj["unknown_filled"][v]["hits_false_block"],size)
                self.assertEqual(obj["resolved"][v]["inside_photo_door"],size)
                self.assertEqual(obj["resolved"][v]["hits_door_or_leaf"],size)

    def test_regions_do_not_accept_landmark_outside_photo_panel(self):
        self.assertTrue(contains((10,20,30,40),(10.1,39.9)))
        self.assertFalse(contains((10,20,30,40),(9.99,39.9)))
        self.assertFalse(contains((10,20,30,40),(29.9,40)))
