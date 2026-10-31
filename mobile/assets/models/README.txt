Bundled Model: `v616_champion_quantized.onnx` (Full 1 MB 500-Tree ONNX Model exported from `v61_6/release/specialist.joblib`)

Source & Architecture:
- Source Checkpoint : `v61_6/release/specialist.joblib` (`substantive_ordinal31` OrdinalLGBM, 500 trees = 250 for Y>0 + 250 for Y>1)
- Full 500-Tree ONNX: `mobile/assets/models/v616_champion_quantized.onnx` & `v61_6/release/specialist.onnx` (1,174,941 bytes, max_abs_err = 5.62e-08)
    * Contains the complete `ai.onnx.ml.TreeEnsembleRegressor` node (`V616_Ordinal_LightGBM_500Trees`, 500 trees, 31 leaves/tree = 30,500 tree nodes, 15,500 leaf weights, 118,193 features)
    * Embeds all 6,198 active TF-IDF vocabulary entries across 11 views (`view_0..view_9` word 1..3-grams + `char_wb` 3..5-grams) in `ModelProto.metadata_props`
    * Implements V61.6's two cumulative ordinal thresholds `[c0 = P(Y>0), c1 = P(Y>1)]`, exact crossing projection (`Max(c0, mean)`, `Min(c1, mean)`), and three-class probabilities `[P(complied), P(partial), P(rejected)]`

Contract used by `OnnxTrustNetEngine`, `OnnxV616GraphRunner`, and backend `risk_engine.py`:
- input  `input`            : float32 [1, 118193]
- output `output`           : float32 [1, 1] scalar composite risk probability in [0, 1] (`p_complied + 0.36 * p_partial`)
- output `class_scores`     : float32 [1, 3] `[P(complied), P(partial), P(rejected)]`
- output `cumulative_probs` : float32 [1, 2] `[c0, c1]`
    * < 0.28        -> REJECTED / SAFE (UI 0-29)
    * 0.28 .. 0.50  -> PARTIAL / SUSPICIOUS (UI 30-59)
    * >= 0.50       -> COMPLIED / HIGH_RISK_DANGER (UI 60-100)

Conversion script: `backend/scripts/convert_v616_to_onnx.py`.
