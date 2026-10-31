"""Small, predetermined classical specialists; no additional neural training."""
import numpy as np
from v616_core import scores_ok


def ordinal_probabilities(cumulative):
    c = np.asarray(cumulative, dtype=np.float64).copy()
    if c.ndim != 2 or c.shape[1] != 2 or not np.isfinite(c).all() or (c < 0).any() or (c > 1).any():
        raise ValueError('Invalid cumulative scores.')
    crossing = c[:, 0] < c[:, 1]
    c[crossing] = c[crossing].mean(axis=1, keepdims=True)
    return scores_ok(np.c_[1-c[:, 0], c[:, 0]-c[:, 1], c[:, 1]], len(c))


class OrdinalLGBM:
    """Two fixed-round binary thresholds, with projected cumulative scores."""
    def __init__(self, options):
        self.options = options

    def fit(self, x, y, eval_set=None, eval_metric=None, callbacks=None):
        if eval_set is not None:
            raise ValueError('Ordinal cross-fit uses fixed rounds; no held-out early stopping.')
        from lightgbm import LGBMClassifier
        self.models_ = []
        self.classes_ = np.array([0, 1, 2])
        self.n_estimators_ = self.n_estimators = self.options['n_estimators']
        self.best_iteration_ = 0
        for threshold in (0, 1):
            binary = (y > threshold).astype(int)
            if set(binary) != {0, 1}:
                raise ValueError('Ordinal fitting partition misses a threshold class.')
            model = LGBMClassifier(**self.options, objective='binary', metric='binary_logloss')
            print(f'Ordinal threshold Y>{threshold}: fitting {len(y)} rows.', flush=True)
            model.fit(x, binary, callbacks=callbacks)
            self.models_.append(model)
        return self

    def predict_proba(self, x):
        return ordinal_probabilities(np.stack([model.predict_proba(x)[:, 1] for model in self.models_], axis=1))


def build(arm, plan, trees=None):
    shared = dict(n_estimators=trees or arm['trees'], learning_rate=plan['learning_rate'],
                  n_jobs=plan['cpu_threads'], random_state=plan['seed'])
    if arm['kind'] == 'ordinal':
        return OrdinalLGBM(dict(**shared, num_leaves=arm['num_leaves'],
            min_child_samples=20, colsample_bytree=.8, subsample=.85, subsample_freq=1,
            reg_lambda=10., reg_alpha=.1, max_bin=63, verbosity=-1,
            deterministic=True, force_col_wise=True, device_type='cpu'))
    if arm['kind'] == 'lgb':
        from lightgbm import LGBMClassifier
        return LGBMClassifier(**shared, num_leaves=arm['num_leaves'], objective='multiclass',
            num_class=3, min_child_samples=20, colsample_bytree=.8, subsample=.85,
            subsample_freq=1, reg_lambda=10., reg_alpha=.1, max_bin=63, verbosity=-1,
            deterministic=True, force_col_wise=True, device_type='cpu', metric='multi_error')
    if arm['kind'] == 'xgb':
        from xgboost import XGBClassifier
        return XGBClassifier(**shared, max_depth=arm['max_depth'], objective='multi:softprob',
            num_class=3, min_child_weight=5, colsample_bytree=.8, subsample=.85,
            reg_lambda=10., reg_alpha=.1, max_bin=64, tree_method='hist',
            eval_metric='merror', device='cpu')
    raise ValueError('Unknown arm.')


def predict(model, x):
    if list(model.classes_) != [0, 1, 2]:
        raise ValueError('Class order changed.')
    # The sparse columns have deterministic order; they deliberately have no names.
    import warnings
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='X does not have valid feature names')
        return scores_ok(model.predict_proba(x), x.shape[0])


def mix(base, specialist, weight):
    if not 0 <= weight <= 1:
        raise ValueError('Invalid mixture weight.')
    base, specialist = scores_ok(base, len(base)), scores_ok(specialist, len(base))
    return scores_ok((1-weight)*base+weight*specialist, len(base))


def component_mix(base, old_lexical, new_lexical):
    """Replace V60's lexical 50% only; preserve its original neural 50%."""
    n = len(base)
    base, old_lexical, new_lexical = (scores_ok(s, n) for s in (base, old_lexical, new_lexical))
    result = base + .5*(new_lexical-old_lexical)
    if (result < -1e-6).any():
        raise ValueError('Baseline is incompatible with declared 50/50 component mixture.')
    result = np.maximum(result, 0)
    result /= result.sum(axis=1, keepdims=True)
    return scores_ok(result, n)
