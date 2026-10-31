# V61.6: V60-anchored request/response specialists

V61.6 retains the original, immutable V60 hybrid and learns a separate CPU-only response specialist. **The complete model still uses V60's neural encoder for inference.** No new neural training is performed. It is not an all-classical release like V61.5. Goal: beat V60's historical 803/1,016 = 79.0354% validation accuracy; no improvement or 90% accuracy is promised.

## Run / resume

```cmd
cd /d "C:\Users\user\Downloads\TrustCircle Research\Application\research\v61_6"
RUN_V61_6.cmd
```

The launcher runs synthetic software tests and the real research workflow. A rerun verifies the same protocol and resumes at completed feature/model boundaries. A partially fitted model restarts. It never deletes, overwrites or retrains V60/V61.1/V61.2/V61.5 components. Do not launch a duplicate V61.6 writer. `runs/status.json` and the process log expose progress. CTRL+C or an own-version `STOP` file requests stopping; remove STOP yourself before resuming.

## Method

- Seven dialogue-only word/trigram views: full attributed dialogue, all victim turns, recent victim turns, final victim turn, final clauses, immediately preceding attacker request, approximate negation-scope view; final-response character n-grams.
- Numerical cue/recency/negation/conditional/request-response features. Cue counts do not assign outcome labels or relabel the dataset; they are imperfect text features with supervised weights.
- Four fixed candidate arms: two LightGBM leaf sizes and two XGBoost depths. CPU threads limited to four; no new model downloads or neural optimization.
- Cached **training-only V60-style proxy** scores from the two completed V61.1 control pilots (not the full-trained V60 model), plus its train-only lexical control. Validate all row identities, groups, fitting indices and source hashes before reuse.
- Separate the reused 1,653-row inner holdout group-wise into development and secondary confirmation. Fit vocabulary and model on 6,612 rows; early-stop and select a 25/50/75% specialist mixture on development only. Check the one selected candidate on confirmation, without reselection. **Confirmation is not independent:** the old proxy checkpoints were early-stopped on the full reused holdout.
- Freeze selected settings before refitting the specialist on all 8,265 training conversations. Retain at least 25% of original V60 scores. Original V60 is not used for inner fitting/selection because it has already seen all training rows.
- Export, hash-check and replay the complete deployed candidate on training examples before loading outer validation. The outer report uses the hash-checked original V60 cached scores on exactly the same 1,016 identities. Never change the mixture after seeing that report. Never load test examples.

The original V60 and the clean-inner proxy have different training/checkpoint selection, so a proxy gain may not transfer to the frozen baseline. Reused validation, synthetic labels and possible shared semantic templates prevent independent real-world performance claims. A failed secondary check blocks replacement recommendation even if the outer point estimate improves. All failed results are preserved.

## Supervision

The research writes stage updates and per-model timings, prevents duplicate writers, detects changed source/data/proxy artifacts, respects other GPU research locks during the short baseline-inference replay, and records a final comparison. The assistant can inspect these artifacts and retry a lock wait unchanged; it must not silently retune using outer labels. Keep the computer awake. A background process is not a guarantee that training will continue through sleep, shutdown or a host interruption.

`supervise_v616.py` is the finite background worker used by the assistant. It runs the tests first, then the full workflow, and records its PID/start/exit in `runs/worker.json` and an append-by-attempt receipt directory. It does not create an endless model-search loop or silently restart after errors. Only one worker of this version can run. The separate assistant follow-up checks completion/failures and may retry a lock wait unchanged; it does not change frozen experiments based on outer scores.

Results: `release/validation_report.json`; model: `release/specialist.joblib`; frozen dependency: `../v60/release`. Inference: the same environment's Python followed by `v616_predict.py path-to-dialogue.json` (optional `--cpu`). Keep the V60 dependency and source files for inference; the specialist alone is not the full hybrid.
