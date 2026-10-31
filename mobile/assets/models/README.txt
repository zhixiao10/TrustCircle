Bundled Model: `v616_champion_quantized.onnx` (Distilled & INT8-Quantized from `v61_6/release/specialist.joblib`)

Source & Architecture:
- Source Checkpoint : `v61_6/release/specialist.joblib` (`substantive_ordinal31` OrdinalLGBM, 500 trees = 250 for Y>0 + 250 for Y>1)
- Full 500-Tree ONNX: `v61_6/release/specialist.onnx` (1,019,498 bytes, max_abs_err = 5.62e-08)
- On-Device ONNX    : `mobile/assets/models/v616_champion_quantized.onnx` (26,356 bytes, INT8-quantized Two-Head Ordinal Graph)
    * Transfers V61.6's 6,198 active TF-IDF vocabulary projections & 84 dialogue cue split gains into a 48-unit hidden layer
    * Implements V61.6's two cumulative ordinal thresholds `[c0 = P(Y>0), c1 = P(Y>1)]` and exact crossing projection (`Max(c0, mean)`, `Min(c1, mean)`)

Contract used by `OnnxTrustNetEngine`, `OnnxV616GraphRunner`, and backend `risk_engine.py`:
- input  `input`  : float32 [1, 128]
- output `output` : float32 [1, 1] scalar probability in [0, 1]
    * < 0.28        -> REJECTED / SAFE (UI 0-29)
    * 0.28 .. 0.50  -> PARTIAL / SUSPICIOUS (UI 30-59)
    * >= 0.50       -> COMPLIED / HIGH_RISK_DANGER (UI 60-100)

Conversion script: `backend/scripts/convert_v616_to_onnx.py`.
