"""Reuse ONLY training-holdout predictions, with provenance and identity checks."""
import numpy as np
from v616_core import HERE, RESEARCH, read, sha, verify, digest, immutable, save_scores, scores_ok


def cached_proxy(rows, y, identities, fit_ids, hold_ids):
    root = RESEARCH/'v61_1'
    old_protocol = read(root/'runs'/'protocol.json')
    partition = read(root/'runs'/'partition.json')
    if partition != {'fit': [identities[i]['conversation_id'] for i in fit_ids],
                     'hold': [identities[i]['conversation_id'] for i in hold_ids]}:
        raise ValueError('Cached proxy row order/identity mismatch.')
    source_files = {str(p.relative_to(RESEARCH).as_posix()): sha(p) for p in
                    (root/'runs'/'protocol.json', root/'runs'/'partition.json')}
    import torch
    values = []
    for seed in (6110, 6111):
        stage = root/'runs'/f'pilot_v60_control_{seed}'
        spec = read(stage/'specification.json')
        if spec['fit'] != fit_ids.tolist() or spec['hold'] != hold_ids.tolist() or spec['protocol'] != digest(old_protocol):
            raise ValueError('Proxy fitting population differs.')
        receipt = read(stage/'completed.json')
        verify(stage, {'holdout.pt': receipt['artifacts']['holdout.pt']})
        values.append(scores_ok(torch.load(stage/'holdout.pt', map_location='cpu', weights_only=True).numpy(), len(hold_ids)))
        for name in ('specification.json', 'completed.json', 'holdout.pt'):
            path = stage/name
            source_files[path.relative_to(RESEARCH).as_posix()] = sha(path)
    lexical_root = root/'checks'/('lexical-'+digest(old_protocol))
    receipt = read(lexical_root/'receipt.json')
    verify(lexical_root, {'holdout.pt': receipt['files']['holdout.pt']})
    lexical = scores_ok(torch.load(lexical_root/'holdout.pt', map_location='cpu', weights_only=True).numpy(), len(hold_ids))
    for name in ('receipt.json', 'holdout.pt'):
        path = lexical_root/name
        source_files[path.relative_to(RESEARCH).as_posix()] = sha(path)
    neural = scores_ok(np.mean(values, axis=0), len(hold_ids))
    result = scores_ok(.5*neural+.5*lexical, len(hold_ids))
    immutable(HERE/'runs'/'proxy_provenance.json', {'files': source_files,
        'fit_indices': fit_ids.tolist(), 'prediction_indices': hold_ids.tolist(),
        'weight_neural': .5, 'weight_lexical': .5,
        'scope': 'Training split only. Original V60 checkpoint is NOT loaded for model selection.',
        'caution': 'Proxy best epochs/tree count were already selected on the entire reused inner holdout. Secondary confirmation is not independent.'})
    save_scores(HERE/'runs'/'proxy_scores.npz', scores=result, neural=neural, lexical=lexical, hold_indices=hold_ids)
    return result, lexical
