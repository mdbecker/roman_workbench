"""Bounded concurrent product retrieval must retain accumulation order."""
from contextlib import contextmanager
from threading import Event, Thread

import unittest
from unittest.mock import patch

from roman_workbench import extraction


class DummyArchive:
    @contextmanager
    def open(self, uri):
        if uri == 'bad':
            raise OSError('unavailable')
        yield uri


def products_for(*uris):
    products = [{'name': uri, 'uri': uri} for uri in uris]
    targets = {uri: [uri] for uri in uris}
    grids = {uri: uri for uri in uris}
    return products, targets, grids


class ExtractionSchedulerTests(unittest.TestCase):
    def test_default_lookahead_keeps_reader_busy_and_yields_in_order(self):
        products, targets, grids = products_for('0', '1', '2', '3', '4')
        release = Event()
        ahead = Event()
        beyond = Event()
        results = []

        def project(tree, grid):
            if tree == '0':
                assert release.wait(5), 'first product was never released'
            elif tree == '2':
                ahead.set()
            elif tree == '4':
                beyond.set()
            return tree

        self.addCleanup(patch.stopall)
        patch.object(extraction, 'project', project).start()

        def consume():
            results.extend(extraction.project_products(DummyArchive(), products, targets, grids, 2))

        thread = Thread(target=consume)
        thread.start()
        try:
            # Two workers, but the third product can run while the first is
            # blocked. The fifth remains outside the four-future default window.
            assert ahead.wait(3)
            assert not beyond.is_set()
            assert results == []
        finally:
            release.set()
            thread.join(5)
        assert not thread.is_alive()
        assert [p['uri'] for p, _, _ in results] == list('01234')
        assert all(patches == [(p['uri'], p['uri'])] and not errors for p, patches, errors in results)


    def test_scheduler_window_controls_submission(self):
        products, targets, grids = products_for('0', '1', '2', '3')
        submitted = []
        self.addCleanup(patch.stopall)
        patch.object(extraction, 'project', lambda tree, grid: tree).start()

        class Executor:
            def __init__(self, max_workers):
                assert max_workers == 2

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def submit(self, fn, p):
                submitted.append(p['uri'])

                class Future:
                    def result(self):
                        return fn(p)

                return Future()

        patch.object(extraction, 'ThreadPoolExecutor', Executor).start()
        iterator = extraction.project_products(DummyArchive(), products, targets, grids, 2, 3)
        assert next(iterator)[0]['uri'] == '0'
        assert submitted == ['0', '1', '2']
        assert next(iterator)[0]['uri'] == '1'
        assert submitted == ['0', '1', '2', '3']
        assert [p['uri'] for p, _, _ in iterator] == ['2', '3']


    def test_product_failures_preserve_order(self):
        products, targets, grids = products_for('0', 'bad', '2')
        with patch.object(extraction, 'project', lambda tree, grid: tree):
            for workers, lookahead in [(1, None), (2, 2), (2, 4)]:
                with self.subTest(workers=workers, lookahead=lookahead):
                    output = list(extraction.project_products(DummyArchive(), products, targets, grids, workers, lookahead))
                    assert [p['uri'] for p, _, _ in output] == ['0', 'bad', '2']
                    assert output[1][1] == []
                    assert output[1][2] == [{'product': 'bad', 'error': 'OSError'}]
                    assert output[2][1] == [('2', '2')]


    def test_scheduler_rejects_invalid_window(self):
        for workers, lookahead in [(0, None), (3, 2), (1, 0)]:
            with self.subTest(workers=workers, lookahead=lookahead):
                with self.assertRaises(ValueError):
                    list(extraction.project_products(DummyArchive(), [], {}, {}, workers, lookahead))
