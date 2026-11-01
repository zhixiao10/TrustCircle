"""Revision-2 boundaries, ordinal heads and synthetic cross-fit workflow tests."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.sparse import csr_matrix
from v616_core import read
from v616_features import text_views
from v616_models import ordinal_probabilities, component_mix, predict
import run_v616 as run
from test_v616 import row, TEST_ROOT


class RevisionTest(unittest.TestCase):
    def test_substantive_before_goodbye(self):
        a = row('I will not send any money.')
        a['dialogue'] += [{'sender': 'attacker', 'text': 'Goodbye.'}, {'sender': 'victim', 'text': 'Thanks. Goodbye.'}]
        self.assertEqual(text_views(a)[7], 'I will not send any money.')
        self.assertIn('transfer', text_views(a)[9])
        self.assertIn('Goodbye', text_views(a)[0])

    def test_component_retains_neural(self):
        neural, old, new = np.array([[.6, .3, .1]]), np.array([[.1, .3, .6]]), np.array([[.2, .6, .2]])
        np.testing.assert_allclose(component_mix(.5*neural+.5*old, old, new), .5*neural+.5*new)

    def test_ordinal_crossing_projection(self):
        p = ordinal_probabilities(np.array([[.2, .8], [.8, .2]]))
        np.testing.assert_allclose(p, [[.5, 0, .5], [.2, .6, .2]])

    def test_invalid_ordinal(self):
        with self.assertRaises(ValueError):
            ordinal_probabilities(np.array([[2., .3]]))

    def test_failed_confirmation_blocks_final(self):
        with self.assertRaises(ValueError):
            run.final({}, [], np.array([]), [], {'selected': {'confirmation_passed': False}})

    def test_ordinal_roundtrip(self):
        arm = {'id': 'toy_ordinal', 'kind': 'ordinal', 'num_leaves': 3, 'trees': 2}
        plan = {'seed': 6162, 'cpu_threads': 1, 'learning_rate': .1, 'early_stopping': 2}
        x, y = csr_matrix(np.arange(180, dtype=np.float32).reshape(30, 6)%13), np.array([0, 1, 2]*10)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp, contextlib.redirect_stdout(io.StringIO()), patch.object(run, 'status'):
            a, receipt = run.fit_one(Path(tmp), {'plan': plan}, arm, x, y, trees=2)
            b, _ = run.fit_one(Path(tmp), {'plan': plan}, arm, x, y, trees=2)
            np.testing.assert_array_equal(predict(a, x), predict(b, x))
            self.assertEqual(receipt['trees'], 2)

    def test_tiny_crossfit_workflow_and_boundaries(self):
        rows = [row(f'I will send payment number {i}.') for i in range(30)]
        y, ids = np.array([0, 1, 2]*10), [{'group': str(i), 'conversation_id': str(i)} for i in range(30)]
        a, b = np.arange(24), np.arange(24, 30)
        plan = {'seed': 6162, 'cpu_threads': 1, 'learning_rate': .1, 'early_stopping': 2,
                'crossfit_folds': 3, 'confirmation_minimum_gain': 0.,
                'features': {'word_caps': [100]*10, 'char_cap': 100, 'min_df': 1},
                'arms': [{'id': 'toy_nominal', 'kind': 'lgb', 'num_leaves': 3, 'trees': 2},
                         {'id': 'toy_ordinal', 'kind': 'ordinal', 'num_leaves': 3, 'trees': 2}]}
        proxy = np.full((6, 3), 1/3)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp, contextlib.redirect_stdout(io.StringIO()), \
                patch.object(run, 'HERE', Path(tmp)), patch.object(run, 'partition', return_value=(a, b)), \
                patch.object(run, 'status'), patch('v616_proxy.cached_proxy', return_value=(proxy, proxy)):
            selected = run.inner({'plan': plan}, rows, y, ids)
            self.assertFalse(selected['outer_used'])
            self.assertFalse(selected['test_used'])
            provenance = read(Path(tmp)/'runs'/'crossfit'/'provenance.json')
            self.assertTrue(all(v == 1 for v in provenance['coverage']))
            for fold in provenance['folds']:
                self.assertFalse(set(fold['fit_indices']) & set(fold['prediction_indices']))
                self.assertFalse(set(fold['fit_indices']) & set(b))
                self.assertFalse(fold['held_labels_used_for_early_stopping'])


if __name__ == '__main__':
    unittest.main()
