"""Synthetic correctness tests: never report toy accuracy as dataset performance."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
from scipy.sparse import csr_matrix
from v616_core import (atomic_json, read, immutable, sha, verify, digest, save_scores,
                       groups_for, scores_ok, paired)
from v616_features import ResponseFeatures, turns, text_views, scoped, numeric
from v616_models import build, predict, mix
import run_v616 as run

TEST_ROOT = Path(__file__).resolve().parent/'checks'/'test_tmp'
TEST_ROOT.mkdir(parents=True, exist_ok=True)


def row(text='I will check first.', request='Please transfer the payment.'):
    return {'dialogue': [{'sender': 'attacker', 'text': request}, {'sender': 'victim', 'text': text}]}


class FeaturesTest(unittest.TestCase):
    def test_no_metadata(self):
        a = row()
        b = {**a, 'outcome_label': 'rejected', 'group': 'secret', 'conversation_id': 'secret', 'eligible_for_research': False}
        self.assertEqual(text_views(a), text_views(b))
        np.testing.assert_array_equal(numeric(a), numeric(b))

    def test_role_validation(self):
        with self.assertRaises(ValueError):
            turns({'dialogue': [{'sender': 'system', 'text': 'x'}]})

    def test_victim_required(self):
        with self.assertRaises(ValueError):
            turns({'dialogue': [{'sender': 'attacker', 'text': 'x'}]})

    def test_blank_victim_rejected(self):
        with self.assertRaises(ValueError):
            turns({'dialogue': [{'sender': 'victim', 'text': '  '}]})

    def test_original_not_negated(self):
        self.assertEqual(text_views(row('I will not send money.'))[3], 'I will not send money.')
        self.assertIn('send_neg', scoped('I will not send money.'))

    def test_scope_boundary(self):
        self.assertIn('send_neg', scoped('not send money but verify first'))
        self.assertIn('verify', scoped('not send money but verify first'))
        self.assertNotIn('verify_neg', scoped('not send money but verify first'))

    def test_request_precedes_final_victim(self):
        a = row()
        a['dialogue'].append({'sender': 'attacker', 'text': 'Future attacker ending.'})
        self.assertNotIn('Future', text_views(a)[5])

    def test_empty_request_view(self):
        self.assertEqual(text_views({'dialogue': [{'sender': 'victim', 'text': 'No.'}]})[5], 'emptyrequesttoken')

    def test_numeric_finite_fixed(self):
        self.assertEqual(numeric(row()).shape, numeric(row('No!')).shape)
        self.assertTrue(np.isfinite(numeric(row())).all())

    def test_training_only_vocabulary(self):
        f = ResponseFeatures([100]*7, 100, 1).fit([row(), row('I refuse to pay.')])
        self.assertFalse(any('unseenuniqueword' in v.vocabulary_ for v in f.vectors))
        f.transform([row('unseenuniqueword')])
        self.assertFalse(any('unseenuniqueword' in v.vocabulary_ for v in f.vectors))

    def test_no_truncation_policy(self):
        self.assertIn('endingtoken', text_views(row('start '*10000+'endingtoken'))[3])

    def test_feature_roundtrip(self):
        f = ResponseFeatures([100]*7, 100, 1).fit([row(), row('I refuse to pay.')])
        expected = f.transform([row()])['rich']
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp:
            p = Path(tmp)/'feature.joblib'
            joblib.dump(f, p)
            restored = joblib.load(p).transform([row()])['rich']
        self.assertEqual((expected != restored).nnz, 0)


class IntegrityTest(unittest.TestCase):
    def test_score_shape(self):
        with self.assertRaises(ValueError):
            scores_ok(np.zeros((2, 2)), 2)

    def test_scores_nonfinite(self):
        with self.assertRaises(ValueError):
            scores_ok(np.array([[np.nan, 0, 1]]), 1)

    def test_scores_sum(self):
        with self.assertRaises(ValueError):
            scores_ok(np.ones((1, 3)), 1)

    def test_mixture_endpoints(self):
        a, b = np.array([[.1, .2, .7]]), np.array([[.7, .2, .1]])
        np.testing.assert_array_equal(mix(a, b, 0), a)
        np.testing.assert_array_equal(mix(a, b, 1), b)

    def test_invalid_weight(self):
        with self.assertRaises(ValueError):
            mix(np.array([[1, 0, 0]]), np.array([[1, 0, 0]]), -1)

    def test_immutable(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp:
            p = Path(tmp)/'r.json'
            immutable(p, {'x': 1})
            immutable(p, {'x': 1})
            with self.assertRaises(ValueError):
                immutable(p, {'x': 2})

    def test_hash_tamper(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp:
            p = Path(tmp)/'r.json'
            atomic_json(p, {'x': 1})
            receipt = {'r.json': sha(p)}
            verify(Path(tmp), receipt)
            atomic_json(p, {'x': 2})
            with self.assertRaises(ValueError):
                verify(Path(tmp), receipt)

    def test_group_duplicate_connected(self):
        rows = [row(), row('another text'), row()]
        ids = [{'group': 'a'}, {'group': 'a'}, {'group': 'b'}]
        self.assertEqual(len(set(groups_for(rows, ids))), 1)

    def test_scores_archive(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp:
            p = Path(tmp)/'s.npz'
            save_scores(p, scores=np.array([[.2, .3, .5]]))
            with np.load(p, allow_pickle=False) as archive:
                scores_ok(archive['scores'], 1)

    def test_paired_equal(self):
        p = np.eye(3)
        r = paired(np.array([0, 1, 2]), p, p, [{'group': str(i)} for i in range(3)], repeats=10)
        self.assertEqual(r['accuracy_difference'], 0)
        self.assertEqual(r['group_bootstrap_95_interval'], [0., 0.])

    def test_matrix_fingerprint(self):
        a, b = csr_matrix([[1., 0.], [0., 2.]]), csr_matrix([[2., 0.], [0., 1.]])
        self.assertNotEqual(run.matrix_digest(a), run.matrix_digest(b))


class WorkflowTest(unittest.TestCase):
    def test_choose_does_not_read_confirmation(self):
        c = [dict(weight=.25, development_metrics={'accuracy': .7, 'macro_f1': .6}, confirmation_metrics={'accuracy': 1.}),
             dict(weight=.5, development_metrics={'accuracy': .8, 'macro_f1': .7}, confirmation_metrics={'accuracy': 0.})]
        self.assertEqual(run.choose_candidate(c)['weight'], .5)

    def test_tie_prefers_baseline_anchor(self):
        c = [dict(weight=w, development_metrics={'accuracy': .8, 'macro_f1': .7}) for w in (.75, .5, .25)]
        self.assertEqual(run.choose_candidate(c)['weight'], .25)

    def test_stop_file(self):
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp, patch.object(run, 'HERE', Path(tmp)):
            atomic_json(Path(tmp)/'STOP', {})
            with self.assertRaises(run.GracefulStop):
                run.check_stop()

    def test_plan_is_cpu_specialist_and_keeps_anchor(self):
        plan = read(Path(__file__).parent/'plan.json')
        self.assertFalse(plan['neural_training'])
        self.assertLess(max(plan['specialist_weights']), 1.)

    def test_no_test_loader(self):
        text = Path(run.__file__).read_text(encoding='utf-8')
        self.assertNotIn("load_split('test'", text)

    def test_fits_resume_and_checks_payload(self):
        plan = {'seed': 616, 'cpu_threads': 1, 'learning_rate': .1, 'early_stopping': 2}
        x = csr_matrix(np.arange(180, dtype=np.float32).reshape(30, 6)%13)
        y = np.array([0, 1, 2]*10)
        for arm in ({'id': 'toy_lgb', 'kind': 'lgb', 'num_leaves': 3, 'trees': 3},
                    {'id': 'toy_xgb', 'kind': 'xgb', 'max_depth': 2, 'trees': 3}):
            with tempfile.TemporaryDirectory(dir=TEST_ROOT) as tmp, contextlib.redirect_stdout(io.StringIO()), patch.object(run, 'status'):
                root = Path(tmp)
                a, ra = run.fit_one(root, {'plan': plan}, arm, x, y, x[:6], y[:6])
                b, rb = run.fit_one(root, {'plan': plan}, arm, x, y, x[:6], y[:6])
                self.assertEqual(ra, rb)
                np.testing.assert_array_equal(predict(a, x), predict(b, x))
                with self.assertRaises(ValueError):
                    run.fit_one(root, {'plan': plan}, arm, x, y[::-1], x[:6], y[:6])


if __name__ == '__main__':
    unittest.main()
