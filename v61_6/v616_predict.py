"""Read-only V61.6 runtime: original V60 plus fixed response specialist."""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
from v616_core import HERE, BASE, RESEARCH, CLASSES, read, sha, verify
from v616_models import component_mix, predict


class V616Classifier:
    def __init__(self, root=HERE/'release', device=None):
        self.root = Path(root)
        manifest = read(self.root/'manifest.json')
        if manifest['version'] != 'V61.6':
            raise ValueError('Wrong release.')
        verify(self.root, manifest['files'])
        verify(RESEARCH, manifest['protocol']['code'])
        if sha(BASE/'release'/'selection.json') != manifest['protocol']['baseline_selection_sha256']:
            raise ValueError('V60 selection changed.')
        verify(BASE/'release', manifest['protocol']['baseline_components'])
        self.payload = joblib.load(self.root/'specialist.joblib')
        if self.payload['selected'] != manifest['selection']['selected']:
            raise ValueError('Selection/payload mismatch.')
        from v60_release import V60Classifier
        self.baseline = V60Classifier(BASE/'release', device=device)
        if not np.array_equal(self.baseline.weights, np.array([.5, .5, 0.])):
            raise ValueError('Component replacement requires unchanged V60 50/50 mixture.')

    def score_rows(self, rows):
        if not rows:
            return np.zeros((0, 3))
        response = predict(self.payload['model'], self.payload['features'].transform(rows)['rich'])
        from v60_lexical import lexical_scores
        return component_mix(self.baseline.score_rows(rows), lexical_scores(self.baseline.lexical, rows), response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('--cpu', action='store_true')
    args = parser.parse_args()
    value = read(args.input)
    rows = value if isinstance(value, list) else [value]
    runtime = V616Classifier(device='cpu' if args.cpu else None)
    scores = runtime.score_rows(rows)
    output = [{'version': 'V61.6', 'outcome': CLASSES[s.argmax()],
        'decision_scores': dict(zip(CLASSES, map(float, s))),
        'score_type': 'Uncalibrated normalized decision scores, not confidence probabilities.'} for s in scores]
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
