Place the TrustNet V55 INT8 model here as `v55_champion_quantized.onnx`.

Contract expected by `OnnxTrustNetEngine`:
- input  `input`  : float32 [1, N], N = number of lexicon features (see `lexicon.dart`)
- output          : scalar probability in [0,1] (a raw logit is auto-sigmoided)

When the file is absent (or on web) the app transparently uses the deterministic
lexicon engine, which has the same interface and the same risk thresholds.
