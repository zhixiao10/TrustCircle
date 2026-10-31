"""Isolated V61.6 storage and a fixed V60 historical comparison boundary."""
import contextlib
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys

for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[name] = '4'
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
BASE = RESEARCH/'v60'
sys.path.insert(0, str(BASE))
from v60_core import DATA, CLASSES, LIMITS, disjoint, fingerprint, load_split, metrics, sha, verify
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold

EXPECTED = {'train': '146e68eb025182d88e7126063e24983d039868686e6564b8a571cb3cc8ae889c',
    'validation': '35d1ff2e48202c90f3de7a452a29e50aed5a31ce43133ebc0a578310f485c9af',
    'test': '64566fe8d60639629527e3de9c8f8779b5cc8d1e3f05768130a5f670eff7158b'}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix+'.tmp')
    with temp.open('w', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=True, indent=2, allow_nan=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def immutable(path, value):
    if Path(path).exists():
        if read(path) != value:
            raise ValueError(f'Frozen artifact differs: {path}')
    else:
        atomic_json(path, value)


def save_model(path, value):
    import joblib
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix+'.tmp')
    joblib.dump(value, temp, compress=3)
    os.replace(temp, path)


def save_scores(path, **values):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    with temp.open('wb') as handle:
        np.savez_compressed(handle, **values)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def scores_ok(value, n):
    value = np.asarray(value, dtype=np.float64)
    if value.shape != (n, 3) or not np.isfinite(value).all() or (value < 0).any() or not np.allclose(value.sum(1), 1, atol=1e-5):
        raise ValueError('Invalid three-class scores.')
    return value


def report(y, value):
    result = metrics(y, scores_ok(value, len(y)).argmax(1))
    result.pop('accuracy_at_least_095', None)
    return result


def groups_for(rows, identities):
    parent = list(range(len(rows)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen = {}
    for i, (row, identity) in enumerate(zip(rows, identities)):
        for tag in (('group', identity['group']), ('text', fingerprint(row))):
            if tag in seen:
                parent[find(i)] = find(seen[tag])
            else:
                seen[tag] = i
    return np.array([find(i) for i in range(len(rows))])


def partition(rows, y, identities):
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=602)
    a, b = next(splitter.split(np.zeros(len(y)), y, groups_for(rows, identities)))
    disjoint([rows[i] for i in a], [identities[i] for i in a], [rows[i] for i in b], [identities[i] for i in b])
    return a, b


@contextlib.contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('r+b' if path.exists() else 'w+b') as handle:
        if path.stat().st_size == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def protocol():
    plan = read(HERE/'plan.json')
    if plan['version'] != 'V61.6':
        raise ValueError('Wrong version.')
    if {s: sha(DATA/'splits'/f'{s}.jsonl') for s in EXPECTED} != EXPECTED:
        raise ValueError('Dataset bytes changed.')
    baseline = read(BASE/'release'/'selection.json')
    if baseline['selected']['validation']['correct'] != 803 or baseline['data_sha256'] != EXPECTED:
        raise ValueError('Historical baseline changed.')
    code = list(HERE.glob('*.py'))+[HERE/'plan.json', BASE/'v60_core.py', RESEARCH/'covax'/'load_covax_v2.py']
    return {'version': 'V61.6', 'plan': plan, 'data_sha256': EXPECTED,
        'code': {p.relative_to(RESEARCH).as_posix(): sha(p) for p in code},
        'baseline_selection_sha256': sha(BASE/'release'/'selection.json'),
        'baseline_components': baseline['component_sha256'],
        'packages': {p: importlib.metadata.version(p) for p in ('numpy', 'scipy', 'scikit-learn', 'lightgbm', 'xgboost', 'torch', 'joblib')},
        'limitations': LIMITS+[
            'V60 was historically selected using the repeatedly exposed validation set.',
            'Inner V60-style proxy checkpoints were early-stopped on this reused inner holdout; secondary confirmation is not independent.',
            'The original V60 checkpoint has seen all training rows and is never used for inner selection.',
            'Final mixture retains V60 neural weight at 50% and replaces its lexical branch; proxy is not exact V60 training.',
            'Rule-based cue counts are approximate features, not verified linguistic interpretations.']}


def paired(y, candidate, baseline, identities, repeats=2000):
    delta = (candidate.argmax(1) == y).astype(float)-(baseline.argmax(1) == y).astype(float)
    mapping = {}
    for i, item in enumerate(identities):
        mapping.setdefault(item['group'], []).append(i)
    sums = np.array([delta[ix].sum() for ix in mapping.values()])
    sizes = np.array([len(ix) for ix in mapping.values()])
    rng = np.random.RandomState(616)
    samples = []
    for _ in range(repeats):
        ix = rng.randint(len(sums), size=len(sums))
        samples.append(sums[ix].sum()/sizes[ix].sum())
    return {'accuracy_difference': float(delta.mean()), 'group_bootstrap_95_interval': np.quantile(samples, [.025, .975]).tolist(),
            'caution': 'Descriptive only; repeated validation selection is not corrected.'}
