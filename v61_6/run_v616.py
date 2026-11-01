"""Supervised, restartable V60-anchored research. Never tune on outer validation."""
import argparse
import contextlib
from datetime import datetime, timezone
import gc
import json
import os
import signal
import time

import joblib
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold
from threadpoolctl import threadpool_limits

from v616_core import (HERE, BASE, RESEARCH, DATA, atomic_json, immutable, digest,
    load_split, lock, partition, groups_for, read, report, save_model, save_scores,
    scores_ok, sha, verify, protocol, disjoint, paired)
from v616_features import ResponseFeatures
from v616_models import build, predict, mix, component_mix

STOP_REQUESTED = False


class GracefulStop(Exception):
    pass


def stopping():
    return STOP_REQUESTED or (HERE/'STOP').exists()


def check_stop():
    if stopping():
        raise GracefulStop('Stopped safely. Rerun reuses completed model stages.')


def status(phase, **fields):
    value = {'version': 'V61.6', 'phase': phase, 'process_id': os.getpid(),
             'updated_utc': datetime.now(timezone.utc).isoformat(), **fields}
    atomic_json(HERE/'runs'/'status.json', value)
    print(json.dumps(value), flush=True)


def fit_one(root, p, arm, x, y, xdev=None, ydev=None, trees=None):
    """Resume only a hash-verified completed model, never a partial fit."""
    check_stop()
    spec = {'protocol': digest(p), 'arm': arm, 'rows': len(y), 'targets': digest(y.tolist()),
            'development_targets': digest(ydev.tolist()) if ydev is not None else None,
            'trees': trees, 'features': x.shape[1],
            'matrix_sha256': matrix_digest(x),
            'development_matrix_sha256': matrix_digest(xdev) if xdev is not None else None}
    immutable(root/'specification.json', spec)
    if (root/'complete.json').exists():
        receipt = read(root/'complete.json')
        verify(root, receipt['files'])
        return joblib.load(root/'model.joblib'), receipt
    model = build(arm, p['plan'], trees)
    started = time.monotonic()
    status('fitting', arm=arm['id'], stage=str(root.relative_to(HERE)), rows=len(y))
    if arm['kind'] in ('lgb', 'ordinal'):
        from lightgbm import early_stopping
        def progress(env):
            if env.iteration % 50 == 0:
                status('fitting', arm=arm['id'], iteration=env.iteration,
                       elapsed_seconds=round(time.monotonic()-started), stage=str(root.relative_to(HERE)))
            if stopping():
                raise GracefulStop('Stopped during LightGBM fit; current incomplete model will restart.')
        callbacks = [progress]
        if xdev is not None:
            callbacks.append(early_stopping(p['plan']['early_stopping'], first_metric_only=True, verbose=False))
        model.fit(x, y, eval_set=[(xdev, ydev)] if xdev is not None else None,
                  eval_metric='multi_error', callbacks=callbacks)
        selected = int(model.best_iteration_ or model.n_estimators_)
    else:
        from xgboost.callback import TrainingCallback
        class Progress(TrainingCallback):
            def after_iteration(self, booster, epoch, evals_log):
                if epoch % 50 == 0:
                    status('fitting', arm=arm['id'], iteration=epoch,
                           elapsed_seconds=round(time.monotonic()-started), stage=str(root.relative_to(HERE)))
                if stopping():
                    raise GracefulStop('Stopped during XGBoost fit; current incomplete model will restart.')
                return False
        model.set_params(callbacks=[Progress()])
        if xdev is not None:
            model.set_params(early_stopping_rounds=p['plan']['early_stopping'])
        model.fit(x, y, eval_set=[(xdev, ydev)] if xdev is not None else None, verbose=False)
        selected = int(model.best_iteration+1) if xdev is not None else int(model.n_estimators)
        # Do not serialize local callback closures or reuse early-stop callbacks at inference.
        model.set_params(callbacks=None)
    probe = xdev[:12] if xdev is not None else x[:12]
    reference = predict(model, probe)
    save_model(root/'model.joblib', model)
    restored = joblib.load(root/'model.joblib')
    error = float(np.abs(reference-predict(restored, probe)).max())
    if error > 1e-12:
        raise ValueError('Serializer replay failed.')
    receipt = {'trees': selected, 'seconds': time.monotonic()-started,
               'files': {'model.joblib': sha(root/'model.joblib')}, 'reload_error': error}
    atomic_json(root/'complete.json', receipt)
    status('model_completed', arm=arm['id'], **receipt)
    return model, receipt


def matrix_digest(x):
    import hashlib
    h = hashlib.sha256()
    for data in (x.data, x.indices, x.indptr, np.array(x.shape)):
        h.update(data.tobytes())
    return h.hexdigest()


def fit_features(root, p, rows, indices):
    immutable(root/'features_specification.json', {'protocol': digest(p), 'fit_indices': indices.tolist()})
    receipt = root/'features_receipt.json'
    if receipt.exists():
        verify(root, read(receipt)['files'])
        return joblib.load(root/'features.joblib')
    status('fitting_features', rows=len(indices), stage=str(root.relative_to(HERE)))
    features = ResponseFeatures(**p['plan']['features']).fit([rows[i] for i in indices])
    save_model(root/'features.joblib', features)
    atomic_json(receipt, {'files': {'features.joblib': sha(root/'features.joblib')}})
    return features


def choose_candidate(candidates):
    return max(candidates, key=lambda r: (r['development_metrics']['accuracy'],
               r['development_metrics']['macro_f1'], -r['weight']))


def inner(p, rows, y, identities):
    fit_ids, hold_ids = partition(rows, y, identities)
    disjoint([rows[i] for i in fit_ids], [identities[i] for i in fit_ids],
             [rows[i] for i in hold_ids], [identities[i] for i in hold_ids])
    immutable(HERE/'runs'/'partition.json', {'fit_indices': fit_ids.tolist(),
        'hold_indices': hold_ids.tolist(),
        'identities': identities, 'training_targets_sha256': digest(y.tolist())})
    from v616_proxy import cached_proxy
    proxy, old_lexical = cached_proxy(rows, y, identities, fit_ids, hold_ids)
    grouped = groups_for(rows, identities)
    splitter = StratifiedGroupKFold(n_splits=p['plan']['crossfit_folds'], shuffle=True,
                                   random_state=p['plan']['seed'])
    predicted = {a['id']: np.empty((len(fit_ids), 3)) for a in p['plan']['arms']}
    seen = np.zeros(len(fit_ids), dtype=int)
    provenance = []
    for fold, (local_fit, local_hold) in enumerate(splitter.split(np.zeros(len(fit_ids)), y[fit_ids], grouped[fit_ids])):
        a, b = fit_ids[local_fit], fit_ids[local_hold]
        disjoint([rows[i] for i in a], [identities[i] for i in a], [rows[i] for i in b], [identities[i] for i in b])
        root = HERE/'runs'/'crossfit'/f'fold-{fold}'
        immutable(root/'partition.json', {'fit': a.tolist(), 'predict': b.tolist(), 'protocol': digest(p)})
        features = fit_features(root, p, rows, a)
        x = features.transform([rows[i] for i in a])['rich']
        z = features.transform([rows[i] for i in b])['rich']
        for arm in p['plan']['arms']:
            model, receipt = fit_one(root/arm['id'], p, arm, x, y[a], trees=arm['trees'])
            predicted[arm['id']][local_hold] = predict(model, z)
            del model
            gc.collect()
        seen[local_hold] += 1
        provenance.append({'fold': fold, 'fit_indices': a.tolist(), 'prediction_indices': b.tolist(),
                           'held_labels_used_for_early_stopping': False})
        status('crossfit_fold_completed', fold=fold, folds=p['plan']['crossfit_folds'])
    if not np.all(seen == 1):
        raise ValueError('OOF prediction coverage is not exactly once.')
    save_scores(HERE/'runs'/'crossfit'/'oof_scores.npz', **predicted)
    immutable(HERE/'runs'/'crossfit'/'provenance.json', {'folds': provenance, 'coverage': seen.tolist()})
    candidates = [{'arm': a, 'cv_metrics': report(y[fit_ids], predicted[a['id']])} for a in p['plan']['arms']]
    chosen = max(candidates, key=lambda c: (c['cv_metrics']['accuracy'], c['cv_metrics']['macro_f1']))
    arm = chosen['arm']
    immutable(HERE/'runs'/'crossfit_selection.json', {'selected': chosen, 'candidates': candidates,
                'confirmation_used_for_selection': False, 'outer_used': False})
    status('crossfit_selection_frozen', selected=chosen)
    features = fit_features(HERE/'runs'/'inner', p, rows, fit_ids)
    x = features.transform([rows[i] for i in fit_ids])['rich']
    z = features.transform([rows[i] for i in hold_ids])['rich']
    model, receipt = fit_one(HERE/'runs'/'inner'/arm['id'], p, arm, x, y[fit_ids], trees=arm['trees'])
    s = predict(model, z)
    save_scores(HERE/'runs'/'inner'/arm['id']/'scores.npz', scores=s)
    selected = {'arm': arm, 'trees': receipt['trees'], 'weight': .5, 'cv_metrics': chosen['cv_metrics']}
    # Only this one CV-chosen head is tested on the reused training holdout.
    combined = component_mix(proxy, old_lexical, s)
    base = report(y[hold_ids], proxy)
    confirmed = report(y[hold_ids], combined)
    confirmation_gain = confirmed['accuracy']-base['accuracy']
    selected['confirmation_metrics'] = confirmed
    selected['confirmation_proxy_metrics'] = base
    selected['confirmation_gain'] = confirmation_gain
    selected['confirmation_passed'] = confirmation_gain > p['plan']['confirmation_minimum_gain']
    selected['confirmation_caution'] = 'Reused across previous research; proxy early stopping previously used these holdout labels. Not independent.'
    selection = {'selected': selected, 'crossfit_candidates': candidates,
                 'outer_used': False, 'test_used': False}
    immutable(HERE/'runs'/'selection.json', selection)
    status('selection_frozen', selected=selected)
    return selection


@contextlib.contextmanager
def gpu_lock():
    # Inference only. Respect the existing queues without truncating/deleting their lock files.
    with contextlib.ExitStack() as stack:
        for name in ('v60_1', 'v60_2', 'v60_3', 'v61', 'v61_1', 'v61_2'):
            path = RESEARCH/name/'runs'/'active.lock'
            if path.exists():
                stack.enter_context(lock(path))
        yield


def freeze(p, selection, features, model):
    root = HERE/'release'
    payload = {'features': features, 'model': model, 'selected': selection['selected']}
    if (root/'manifest.json').exists():
        manifest = read(root/'manifest.json')
        if manifest['protocol'] != p or manifest['selection'] != selection:
            raise ValueError('Frozen export differs.')
        verify(root, manifest['files'])
    else:
        save_model(root/'specialist.joblib', payload)
        immutable(root/'manifest.json', {'version': 'V61.6', 'protocol': p, 'selection': selection,
            'files': {'specialist.joblib': sha(root/'specialist.joblib')},
            'baseline_location': '../v60/release',
            'neural_training': False, 'neural_inference': True})
    return root


def final(p, rows, y, identities, selection):
    selected = selection['selected']
    if not selected['confirmation_passed']:
        raise ValueError('Failed confirmation blocks final refit and outer access.')
    ids = np.arange(len(y))
    features = fit_features(HERE/'runs'/'refit', p, rows, ids)
    x = features.transform(rows)['rich']
    model, _ = fit_one(HERE/'runs'/'refit'/selected['arm']['id'], p, selected['arm'], x, y,
                       trees=selected['trees'])
    if protocol() != p:
        raise ValueError('Code/plan/dependency changed while fitting.')
    root = freeze(p, selection, features, model)
    if (root/'validation_report.json').exists():
        status('completed', report=str(root/'validation_report.json'))
        return
    from v616_predict import V616Classifier
    with gpu_lock():
        check_stop()
        status('export_replay', note='Short original V60 inference; no neural optimization.')
        runtime = V616Classifier(root)
        sample = rows[:12]
        baseline = runtime.baseline.score_rows(sample)
        from v60_lexical import lexical_scores
        expected = component_mix(baseline, lexical_scores(runtime.baseline.lexical, sample),
                                 predict(model, features.transform(sample)['rich']))
        actual = runtime.score_rows(sample)
        error = float(np.abs(actual-expected).max())
        if error > 1e-5 or not np.array_equal(actual.argmax(1), expected.argmax(1)):
            raise ValueError('Full candidate export replay failed.')
        atomic_json(root/'export_replay.json', {'source': 'train', 'records': len(sample), 'max_abs_error': error})
        del runtime
        gc.collect()
    # Only AFTER all selection, fitting, freezing and training replay do we load validation.
    val, vy, vi = load_split('validation', DATA)
    vy = np.asarray(vy)
    disjoint(rows, identities, val, vi)
    b = read(BASE/'release'/'selection.json')
    if b['validation_ids'] != vi:
        raise ValueError('Validation identity order changed.')
    verify(BASE/'release', {'validation_scores.npy': b['component_sha256']['validation_scores.npy']})
    bs = scores_ok(np.load(BASE/'release'/'validation_scores.npy', allow_pickle=False), len(vy))
    if report(vy, bs)['correct'] != 803:
        raise ValueError('Historical baseline does not reproduce.')
    specialist = predict(model, features.transform(val)['rich'])
    from v60_lexical import lexical_scores
    old_lexical = lexical_scores(joblib.load(BASE/'release'/'lexical.joblib'), val)
    scores = component_mix(bs, old_lexical, specialist)
    result = report(vy, scores)
    better = result['correct'] > 803
    recommended = better and selected['confirmation_passed']
    value = {'version': 'V61.6', 'manifest_sha256': sha(root/'manifest.json'),
        'candidate_metrics': result, 'baseline_metrics': report(vy, bs),
        'paired_comparison': paired(vy, scores, bs, vi),
        'improvement_percentage_points': 100*(result['accuracy']-803/1016),
        'improved_validation_point_estimate': better,
        'secondary_confirmation_passed': selected['confirmation_passed'],
        'recommendation': 'V61.6 research candidate; independent confirmation still required' if recommended else 'Keep V60',
        'validation_baseline_source': 'Hash-verified V60 cached inference scores, same frozen components as deployment.',
        'selection': selection, 'test_evaluated': False, 'new_neural_training': False,
        'baseline_unchanged': True, 'limitations': p['limitations'],
        'predictions': [{'conversation_id': item['conversation_id'], 'decision_scores': s.tolist()}
                        for item, s in zip(vi, scores)]}
    atomic_json(root/'validation_report.json', value)
    save_scores(root/'validation_scores.npz', scores=scores)
    status('completed', accuracy=result['accuracy'], macro_f1=result['macro_f1'],
           improvement_percentage_points=value['improvement_percentage_points'], recommendation=value['recommendation'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilots-only', action='store_true')
    args = parser.parse_args()
    def signal_stop(*_):
        global STOP_REQUESTED
        STOP_REQUESTED = True
    signal.signal(signal.SIGINT, signal_stop)
    signal.signal(signal.SIGTERM, signal_stop)
    try:
        with lock(HERE/'runs'/'active.lock'), threadpool_limits(limits=4):
            check_stop()
            p = protocol()
            immutable(HERE/'runs'/'protocol.json', p)
            rows, y, identities = load_split('train', DATA)
            y = np.asarray(y)
            if (HERE/'runs'/'selection.json').exists():
                selection = read(HERE/'runs'/'selection.json')
            else:
                selection = inner(p, rows, y, identities)
            if not selection['selected']['confirmation_passed']:
                status('confirmation_failed', selected=selection['selected'],
                       outer_evaluated=False, action='Preserve attempt; no full-data refit or outer access.')
                return 4
            if not args.pilots_only:
                final(p, rows, y, identities, selection)
        return 0
    except GracefulStop as error:
        status('paused', message=str(error))
        return 2
    except PermissionError as error:
        status('waiting_for_lock', message=str(error), action='Retry unchanged; never delete peer lock files.')
        return 3
    except Exception as error:
        status('failed', message=repr(error))
        raise


if __name__ == '__main__':
    raise SystemExit(main())
