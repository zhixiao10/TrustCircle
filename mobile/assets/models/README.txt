Bundled Model: `v55_champion_quantized.onnx` (TrustNet V55 2-Layer Neural Network MLP)

Contract used by `OnnxTrustNetEngine` and backend `risk_engine.py`:
- input  `input`  : float32 [1, 128]
    * [0..49]   (50 dims): Normalized activations of the 50 bilingual scam lexicon & paraphrase patterns
    * [50..63]  (14 dims): Compositional semantic frames (Asset/Action/Container/Coercion roots) & cross-category interactions
    * [64..127] (64 dims): L2-normalized signed character/subword 2-gram & 3-gram FNV-1a hashed embeddings
- output `output` : float32 [1, 1] scalar probability in [0, 1]
    * < 0.28        -> SAFE (UI 0-29)
    * 0.28 .. 0.50  -> SUSPICIOUS (UI 30-59)
    * >= 0.50       -> HIGH_RISK_DANGER (UI 60-100)

Training & export script: `backend/scripts/train_trustnet_v55.py`.
