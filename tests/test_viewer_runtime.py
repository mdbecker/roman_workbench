"""Browser-free execution of the real JavaScript command and DOM-update code."""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Controls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = {}
        self.select = None
        self.option = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.elements[attrs['id']] = {'tag': tag, 'attrs': attrs, 'options': []}
        if tag == 'select':
            self.select = attrs.get('id')
        elif tag == 'option' and self.select:
            self.option = {'text': '', 'value': attrs.get('value'), 'selected': 'selected' in attrs}

    def handle_data(self, data):
        if self.option is not None:
            self.option['text'] += data

    def handle_endtag(self, tag):
        if tag == 'option' and self.option is not None:
            if self.option['value'] is None:
                self.option['value'] = self.option['text']
            self.elements[self.select]['options'].append(self.option)
            self.option = None
        elif tag == 'select':
            self.select = None


def node_runtime():
    explicit = os.environ.get('ROMAN_TEST_NODE')
    if explicit:
        return explicit
    local = Path(sys.prefix) / 'lib' / f'python{sys.version_info.major}.{sys.version_info.minor}' / 'site-packages/playwright/driver/node'
    return str(local) if local.is_file() else shutil.which('node')


def run_viewer(test, **extra):
    node = node_runtime()
    test.assertIsNotNone(node, 'Set ROMAN_TEST_NODE to a Node executable in a project environment')
    viewer = ROOT / 'viewer/index.html'
    controls = Controls()
    controls.feed(viewer.read_text())
    payload = {'viewer': str(viewer), 'elements': controls.elements,
               'dataset': json.loads((ROOT/'demo/dataset.json').read_text()),
               'taxonomy': json.loads((ROOT/'roman_workbench/data/object_taxonomy.json').read_text())}
    payload.update(extra)
    result = subprocess.run([node, str(ROOT/'tests/viewer_runtime_harness.js')],
                            input=json.dumps(payload), text=True, capture_output=True, timeout=30)
    test.assertEqual(result.returncode, 0, result.stdout + result.stderr)
    test.assertIn('Viewer runtime assertions passed', result.stdout)

class ViewerRuntime(unittest.TestCase):
    def test_real_viewer_commands(self):
        run_viewer(self)

    def test_recipe_selection_missing_f146(self):
        run_viewer(self, recipeOnly=True, datasetRoot=str(ROOT/'demo'))

    def test_native_t9_worker_and_cache(self):
        run_viewer(self, nativeWorker=True)
