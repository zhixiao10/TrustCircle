"""Small, predetermined classical specialists; no additional neural training."""
import numpy as np
from v616_core import scores_ok


def build(arm, plan, trees=None):
    shared = dict(n_estimators=trees or arm['trees'], learning_rate=plan['learning_rate'],
                  n_jobs=plan['cpu_threads'], random_state=plan['seed'])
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
