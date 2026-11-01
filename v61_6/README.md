# V61.6 attempt 02: substantive evidence and component-preserving ordinal heads

V61.6 retains the original, immutable V60 hybrid and learns a separate CPU-only response specialist. **The complete model still uses V60's neural encoder for inference.** No new neural training is performed. It is not an all-classical release like V61.5. Goal: beat V60's historical 803/1,016 = 79.0354% validation accuracy; no improvement or 90% accuracy is promised.

**Measured result (2026-10-28, attempt 02):** V61.6 **813/1016 = 80.02%** validation accuracy, macro-F1 **0.76194**, versus V60 **803/1016 = 79.04%**, macro-F1 **0.74992**. Gain: **10 additional correct / +0.98 percentage points**. Descriptive paired 95% gain interval **-0.30 to +2.26 points** includes zero; repeated validation and reused proxy confirmation prevent a robust independent-superiority claim. This is not 90% or 95%. All 36 tests and training export replay passed. No test examples were evaluated. See `release/validation_report.json` and `CHECKS.md`. The original V60 baseline remains unchanged; the finished supervision schedule is disabled.

Attempt 01 failed its secondary check (655/826 versus proxy 659/826). The supervisor stopped it before outer validation. All sources, protocols, fitted models and logs are preserved under `history/attempt-01-response-blend-20261028T082636Z`; nothing was deleted. **Current sources/plan describe a new frozen attempt, not a cache migration.**

## Run / resume

```cmd
cd /d "C:\Users\user\Downloads\TrustCircle Research\Application\research\v61_6"
RUN_V61_6.cmd
```

The launcher runs synthetic software tests and the real research workflow. A rerun verifies the same protocol and resumes at completed feature/model boundaries. A partially fitted model restarts. It never deletes, overwrites or retrains V60/V61.1/V61.2/V61.5 components. Do not launch a duplicate V61.6 writer. `runs/status.json` and the process log expose progress. CTRL+C or an own-version `STOP` file requests stopping; remove STOP yourself before resuming.

## Method

- Ten dialogue-only word/trigram views. Keep all seven original views and add the latest substantive victim turn, latest three substantive victim turns, and the request preceding that evidence turn. Use fixed, imperfect action-cue scoring to avoid relying only on polite goodbyes. Full attributed history remains available; no conversations or labels are removed. Final-response character n-grams remain.
- Numerical cue/recency/negation/conditional/request-response features. Cue counts do not assign outcome labels or relabel the dataset; they are imperfect text features with supervised weights.
- Three fixed 250-round CPU heads: nominal LightGBM with 15 leaves, and two-binary-threshold ordinal LightGBM with 15 or 31 leaves. An ordinal head estimates P(Y>0), P(Y>1), projects crossings to their mean, and reconstructs three class scores. Ordered categories are a hypothesis, not a proven advantage. Four CPU threads; no new model downloads or neural optimization.
- Cached **training-only V60-style proxy** scores from the two completed V61.1 control pilots (not the full-trained V60 model), plus its train-only lexical control. Validate all row identities, groups, fitting indices and source hashes before reuse.
- Choose one of the three heads using three-fold group-separated out-of-fold predictions within 6,612 fitting rows. Vocabulary/IDF are fitted anew in every fold. Fixed rounds: held fold labels never select boosting rounds. Store exactly-once coverage and fitting/prediction indices. Rank by cross-fitted lexical accuracy, then macro-F1. This selects a lexical head, not a calibrated hybrid confidence model.
- Refit the single winner on 6,612 rows. Check its fixed component-preserving hybrid on the reused 1,653-row training holdout once. There is no mixture-weight search or reselection. **Confirmation is not independent:** this holdout was reused in earlier research and proxy checkpoints were early-stopped on its labels. Failure exits 4 automatically BEFORE full-training refit or outer access.
- After passing, refit the winner on all 8,265 training rows. Preserve exactly 50% original V60 neural contribution and replace only its old 50% lexical branch. Equivalently, candidate = V60 hybrid + 0.5*(new lexical - old lexical). Original V60 is never used for inner fitting/selection because it has already seen all training rows.
- Export, hash-check and replay the complete deployed candidate on training examples before loading outer validation. The outer report uses the hash-checked original V60 cached scores on exactly the same 1,016 identities. Never change the mixture after seeing that report. Never load test examples.

The original V60 and the training-only proxy have different training/checkpoint selection, so a proxy gain may not transfer to the frozen baseline. Reused holdout/validation, synthetic labels, dialogue annotations and possible shared semantic templates prevent independent real-world performance claims. A failed check blocks outer access, not just replacement. All failed results are preserved.

## Supervision

The research writes stage updates and per-model timings, prevents duplicate writers, detects changed source/data/proxy artifacts, respects other GPU research locks during the short baseline-inference replay, and records a final comparison. The assistant can inspect these artifacts and retry a lock wait unchanged; it must not silently retune using outer labels. Keep the computer awake. A background process is not a guarantee that training will continue through sleep, shutdown or a host interruption.

`supervise_v616.py` is the finite background worker used by the assistant. It runs the tests first, then the full workflow, and records its PID/start/exit in `runs/worker.json` and an append-by-attempt receipt directory. It does not create an endless model-search loop or silently restart after errors. Only one worker of this version can run. The separate assistant follow-up checks completion/failures and may retry a lock wait unchanged; it does not change frozen experiments based on outer scores.

Results: `release/validation_report.json`; model: `release/specialist.joblib`; frozen dependency: `../v60/release`. Inference: the same environment's Python followed by `v616_predict.py path-to-dialogue.json` (optional `--cpu`). Keep the V60 dependency and source files for inference; the specialist alone is not the full hybrid.
