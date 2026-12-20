"""Offline tests of mailbox collaboration and review identity validation."""
import unittest
from roman_workbench.live_viewer import Mailbox, Problem, valid_object_ids, valid_review_regions


class ObjectREST(unittest.TestCase):
    def test_takeover_cancels_only_queued_mutations(self):
        box = Mailbox()
        with box.changed:
            token = box.pair()
            first = {"id":"1", "type":"patch_object"}
            box.submit(first)
            self.assertEqual(box.poll(token), first)
            pending = box.submit({"id":"2", "type":"batch_create"})
            read = box.submit({"id":"3", "type":"probe"})
            box.control(True)
            self.assertEqual(pending["error"]["code"], "human_control")
            self.assertEqual(read["status"], "pending")
            with self.assertRaises(Problem) as err:
                box.submit({"id":"4", "type":"set_display"})
            self.assertEqual(err.exception.code, "human_control")
            self.assertEqual(box.submit(first)["status"], "pending")
            box.finish({"id":"1", "result":{}})
            self.assertEqual(box.poll(token)["id"], "3")
            box.finish({"id":"3", "result":{}})
            box.control(False)
            self.assertEqual(box.submit({"id":"5", "type":"patch_object"})["status"], "pending")

    def test_object_and_geometry_ids_are_separate_and_unique(self):
        self.assertTrue(valid_object_ids({"s":{"shapes":[{"object_id":"1","geometry_id":"1"},{}]}}))
        self.assertFalse(valid_object_ids({"s":{"shapes":[{"object_id":"1"},{"object_id":"1"}]}}))
        self.assertFalse(valid_object_ids({"s":{"shapes":[{"geometry_id":"bad id"}]}}))

    def test_review_regions_are_validated(self):
        sample = {"width":128, "height":128}
        region = {"kind":"box", "points":[[5,5],[25,25]], "classes":["jet"], "status":"adjudicated"}
        self.assertTrue(valid_review_regions(sample, {"review_regions":[region]}))
        self.assertFalse(valid_review_regions(sample, {"review_regions":[{**region,"classes":[]}]}))
        self.assertFalse(valid_review_regions(sample, {"review_regions":[{**region,"points":[[0,0],[128,10]]}]}))
        self.assertTrue(valid_review_regions(sample, {"review_regions":[{**region,"status":"excluded","classes":[]}]}))
