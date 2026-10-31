# V61.6 supervised experiment ledger

## Attempt 01 (archived, no outer evaluation)

- Started 2026-10-28 15:50 Taipei. All four inner candidates finished.
- Selected 15-leaf LightGBM, 212 rounds, specialist whole-hybrid weight 0.75 on development.
- Reused training secondary check: 655/826 (79.2978%) vs V60-style proxy 659/826 (79.7821%). Gain -0.4843 percentage points; check failed.
- Supervisor requested a graceful STOP during full refit. Worker confirmed exit 2 at 16:26:36 Taipei. No release or validation report existed; no outer examples were evaluated by this attempt.
- Exact source/run/STOP snapshots moved to `history/attempt-01-response-blend-20261028T082636Z`. No artifacts were deleted or silently reused under the revised protocol.

## Attempt 02 (new protocol)

- 36/36 synthetic software tests passed before launch, including ordinal projection/serialization, preserved neural contribution, earlier substantive evidence, failed-confirmation final-access guard and a tiny end-to-end 3-fold nominal/ordinal study.
- Synthetic tests are not a real-data accuracy claim.
- Fold-local feature fitting, fixed rounds and exactly-once OOF coverage tested. Main data checks bind immutable data bytes, identity order and previously trained proxy artifact hashes.
- Uses existing LightGBM installation without changing the shared environment. An eval_set deprecation warning from legacy synthetic tests is non-fatal; current real cross-fits use no eval_set or early stopping.
- Completed successfully at 2026-10-28 17:25:07 Taipei, worker exit 0. Attempt 02 started at 16:37:05 (about 48 minutes).
- All nine group-cross-fitted heads finished. Selected 31-leaf ordinal head, 250 rounds per binary threshold; OOF lexical-only accuracy 5065/6612 = 76.6031% (not the final hybrid accuracy).
- Fixed 50% neural / 50% new-lexical hybrid passed the reused training-holdout check: 1310/1653 = 79.2498%, versus V60-style proxy 1288/1653 = 77.9189%. This check is not independent; the prior proxy checkpoints used it for early stopping and the holdout was exposed in earlier research.
- Refit on 8265 training conversations, froze the selected head, then passed complete deployed export/reference replay on 12 training examples. Maximum score difference 0.00000529138, below the predefined 0.00001 tolerance; argmax labels agreed.
- Frozen validation comparison: V61.6 813/1016 = **80.019685%**, macro-F1 **0.761942609**; V60 803/1016 = **79.035433%**, macro-F1 **0.749921633**. Gain **+10 correct / +0.984252 percentage points**.
- Descriptive paired bootstrap 95% interval for accuracy gain: **-0.295276 to +2.263780 percentage points**, includes zero. It does not correct adaptive reuse of validation. This is a positive benchmark point estimate, not established independent superiority or a 90%/95% result.
- Final audit reproduced metrics from saved scores and unchanged validation identity order, verified frozen code/package/data protocol and all original V60 component hashes, checked manifest/model hashes and OOF coverage. V60 artifacts remain unchanged; test examples were not evaluated. No original baseline was overwritten or automatically promoted.
