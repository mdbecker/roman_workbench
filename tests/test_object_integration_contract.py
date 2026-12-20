"""Static integration guard; interactive parity is tested by the paired browser test."""
from pathlib import Path
import re
import unittest

from roman_workbench.live_viewer import READ_ACTIONS, WRITE_ACTIONS
from roman_workbench.taxonomy import CLASS_BY_ID


class ObjectIntegrationContract(unittest.TestCase):
    def test_advertised_actions_have_viewer_handlers(self):
        source = (Path(__file__).resolve().parents[1] / "viewer/index.html").read_text()
        handlers = set(re.findall(r"case '([^']+)':", source))
        self.assertEqual((READ_ACTIONS | WRITE_ACTIONS) - handlers, set())

    def test_example_classes_are_registered(self):
        self.assertTrue({"jet", "planetary_nebula", "galaxy"} <= CLASS_BY_ID.keys())
