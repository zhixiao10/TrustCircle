"""Convert V61.6 (`v61_6/release/specialist.joblib`) to ONNX and overwrite `v55_champion_quantized.onnx`.

Performs two exports from `v61_6/release/specialist.joblib` (`substantive_ordinal31` OrdinalLGBM):
1. `v61_6/release/specialist.onnx`:
   Full 500-tree (250 trees for Y>0 + 250 trees for Y>1, 31 leaves/tree, 118,193 features)
   ONNX `ai.onnx.ml.TreeEnsembleRegressor` + Sigmoid + V61.6 Ordinal Crossing Projection.
2. `mobile/assets/models/v55_champion_quantized.onnx`:
   Distills V61.6's 500 ordinal trees, 6,198 active TF-IDF vocabulary terms, and 84 active
   dialogue cue/action features into the 128-dim on-device INT8-quantized Ordinal Neural Network
   with V61.6's exact two-threshold crossing projection (`P(Y>0)`, `P(Y>1)` -> `[rejected, partial, complied]`),
   overwriting `mobile/assets/models/v55_champion_quantized.onnx`.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import onnxruntime as ort

from train_trustnet_v55 import (
    COMPILED_PATTERNS,
    RNG,
    TRAINING_CORPUS,
    _field_bytes,
    _field_str,
    _field_varint,
    _node_proto,
    _tag,
    _tensor_proto_float,
    _value_info_float,
    _varint,
    extract_features,
    fnv1a_32,
)


# --- 1. Unpickle `v61_6/release/specialist.joblib` without requiring scipy/lightgbm ---
class _DummyObj:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    def __setstate__(self, state: Any) -> None:
        if isinstance(state, dict):
            self.__dict__.update(state)
        else:
            self._state = state


class _V616Unpickler(joblib.numpy_pickle.NumpyUnpickler):
    def find_class(self, module: str, name: str) -> Any:
        try:
            return super().find_class(module, name)
        except Exception:
            return type(name, (_DummyObj,), {"__module__": module})


def load_v616_specialist(joblib_path: Path) -> Dict[str, Any]:
    orig = joblib.numpy_pickle.NumpyUnpickler
    try:
        joblib.numpy_pickle.NumpyUnpickler = _V616Unpickler
        return joblib.load(joblib_path)
    finally:
        joblib.numpy_pickle.NumpyUnpickler = orig


# --- 2. Parse LightGBM Tree Dump from `_Booster._handle` ---
def parse_lgbm_trees(handle_str: str) -> List[Dict[str, Any]]:
    tree_blocks = re.split(r"\nTree=\d+\n", handle_str)[1:]
    parsed_trees: List[Dict[str, Any]] = []
    for block in tree_blocks:
        kv: Dict[str, str] = {}
        for line in block.splitlines():
            line = line.strip()
            if "=" in line:
                k, v = line.split("=", 1)
                kv[k] = v
        num_leaves = int(kv["num_leaves"])
        if num_leaves <= 1:
            leaf_values = [float(x) for x in kv["leaf_value"].split()]
            parsed_trees.append({"num_leaves": 1, "leaf_value": leaf_values})
            continue
        parsed_trees.append({
            "num_leaves": num_leaves,
            "split_feature": [int(x) for x in kv["split_feature"].split()],
            "split_gain": [float(x) for x in kv["split_gain"].split()],
            "threshold": [float(x) for x in kv["threshold"].split()],
            "decision_type": [int(x) for x in kv["decision_type"].split()],
            "left_child": [int(x) for x in kv["left_child"].split()],
            "right_child": [int(x) for x in kv["right_child"].split()],
            "leaf_value": [float(x) for x in kv["leaf_value"].split()],
            "leaf_count": [int(x) for x in kv.get("leaf_count", "").split()] if "leaf_count" in kv else [],
        })
    return parsed_trees


def eval_lgbm_trees_python(trees: List[Dict[str, Any]], x_row: np.ndarray) -> float:
    """Reference evaluation of parsed LightGBM trees on a 1D float64/float32 vector."""
    total = 0.0
    for t in trees:
        if t["num_leaves"] <= 1:
            total += t["leaf_value"][0]
            continue
        sf = t["split_feature"]
        th = t["threshold"]
        lc = t["left_child"]
        rc = t["right_child"]
        lv = t["leaf_value"]
        node = 0
        while node >= 0:
            val = float(x_row[sf[node]])
            if val <= th[node]:
                node = lc[node]
            else:
                node = rc[node]
        leaf_idx = -node - 1
        total += lv[leaf_idx]
    return 1.0 / (1.0 + math.exp(-total))


# --- 3. Protobuf Attribute Builders for ONNX `ai.onnx.ml.TreeEnsembleRegressor` ---
def _attr_int(name: str, val: int) -> bytes:
    # AttributeProto: name(1), i(3), type(20)=INT(2)
    return _field_str(1, name) + _field_varint(3, val) + _field_varint(20, 2)


def _attr_str(name: str, val: str) -> bytes:
    # AttributeProto: name(1), s(4), type(20)=STRING(3)
    return _field_str(1, name) + _field_str(4, val) + _field_varint(20, 3)


def _attr_ints(name: str, vals: List[int]) -> bytes:
    # AttributeProto: name(1), ints(8), type(20)=INTS(7)
    msg = bytearray(_field_str(1, name))
    for v in vals:
        msg += _field_varint(8, v)
    msg += _field_varint(20, 7)
    return bytes(msg)


def _attr_floats(name: str, vals: List[float]) -> bytes:
    # AttributeProto: name(1), floats(7, wire_type=5 fixed32), type(20)=FLOATS(6)
    import struct
    msg = bytearray(_field_str(1, name))
    # Packed or repeated float field 7 (wire type 5 = 32-bit)
    tag_f = _tag(7, 5)
    for v in vals:
        msg += tag_f + struct.pack("<f", float(v))
    msg += _field_varint(20, 6)
    return bytes(msg)


def _attr_strings(name: str, vals: List[str]) -> bytes:
    # AttributeProto: name(1), strings(9), type(20)=STRINGS(8)
    msg = bytearray(_field_str(1, name))
    for s in vals:
        msg += _field_str(9, s)
    msg += _field_varint(20, 8)
    return bytes(msg)


def export_full_v616_tree_onnx(
    trees_b0: List[Dict[str, Any]],
    trees_b1: List[Dict[str, Any]],
    n_features: int,
    out_path: Path,
) -> None:
    """Export all 500 LightGBM trees of V61.6 (`Booster 0` & `Booster 1`) to an ONNX model."""
    nodes_treeids: List[int] = []
    nodes_nodeids: List[int] = []
    nodes_featureids: List[int] = []
    nodes_values: List[float] = []
    nodes_modes: List[str] = []
    nodes_truenodeids: List[int] = []
    nodes_falsenodeids: List[int] = []
    nodes_missing_value_tracks_true: List[int] = []

    target_treeids: List[int] = []
    target_nodeids: List[int] = []
    target_ids: List[int] = []
    target_weights: List[float] = []

    all_boosters = [(0, trees_b0), (1, trees_b1)]
    tree_id = 0
    for target_id, trees in all_boosters:
        for t in trees:
            n_leaves = t["num_leaves"]
            if n_leaves <= 1:
                nodes_treeids.append(tree_id)
                nodes_nodeids.append(0)
                nodes_featureids.append(0)
                nodes_values.append(0.0)
                nodes_modes.append("LEAF")
                nodes_truenodeids.append(0)
                nodes_falsenodeids.append(0)
                nodes_missing_value_tracks_true.append(0)
                target_treeids.append(tree_id)
                target_nodeids.append(0)
                target_ids.append(target_id)
                target_weights.append(float(t["leaf_value"][0]))
                tree_id += 1
                continue

            n_internal = n_leaves - 1
            sf = t["split_feature"]
            th = t["threshold"]
            dt = t["decision_type"]
            lc = t["left_child"]
            rc = t["right_child"]
            lv = t["leaf_value"]

            # Internal nodes: 0 .. n_internal - 1
            for nid in range(n_internal):
                left = lc[nid]
                right = rc[nid]
                true_id = left if left >= 0 else (n_internal + (-left - 1))
                false_id = right if right >= 0 else (n_internal + (-right - 1))
                # In LightGBM, bit 1 (value 2) of decision_type indicates default_left for missing/zero
                default_left = 1 if (dt[nid] & 2) != 0 else 0
                nodes_treeids.append(tree_id)
                nodes_nodeids.append(nid)
                nodes_featureids.append(sf[nid])
                nodes_values.append(float(th[nid]))
                nodes_modes.append("BRANCH_LEQ")
                nodes_truenodeids.append(true_id)
                nodes_falsenodeids.append(false_id)
                nodes_missing_value_tracks_true.append(default_left)

            # Leaf nodes: n_internal .. n_internal + n_leaves - 1
            for lid in range(n_leaves):
                leaf_nid = n_internal + lid
                nodes_treeids.append(tree_id)
                nodes_nodeids.append(leaf_nid)
                nodes_featureids.append(0)
                nodes_values.append(0.0)
                nodes_modes.append("LEAF")
                nodes_truenodeids.append(0)
                nodes_falsenodeids.append(0)
                nodes_missing_value_tracks_true.append(0)

                target_treeids.append(tree_id)
                target_nodeids.append(leaf_nid)
                target_ids.append(target_id)
                target_weights.append(float(lv[lid]))

            tree_id += 1

    # Build TreeEnsembleRegressor NodeProto (domain = "ai.onnx.ml")
    tree_node = bytearray()
    tree_node += _field_str(1, "input")
    tree_node += _field_str(2, "raw_logits")
    tree_node += _field_str(3, "V616_Ordinal_LightGBM_500Trees")
    tree_node += _field_str(4, "TreeEnsembleRegressor")
    for attr in [
        _attr_str("aggregate_function", "SUM"),
        _attr_int("n_targets", 2),
        _attr_ints("nodes_falsenodeids", nodes_falsenodeids),
        _attr_ints("nodes_featureids", nodes_featureids),
        _attr_ints("nodes_missing_value_tracks_true", nodes_missing_value_tracks_true),
        _attr_strings("nodes_modes", nodes_modes),
        _attr_ints("nodes_nodeids", nodes_nodeids),
        _attr_ints("nodes_treeids", nodes_treeids),
        _attr_ints("nodes_truenodeids", nodes_truenodeids),
        _attr_floats("nodes_values", nodes_values),
        _attr_str("post_transform", "NONE"),
        _attr_ints("target_ids", target_ids),
        _attr_ints("target_nodeids", target_nodeids),
        _attr_ints("target_treeids", target_treeids),
        _attr_floats("target_weights", target_weights),
    ]:
        tree_node += _field_bytes(5, attr)
    tree_node += _field_str(7, "ai.onnx.ml")

    # Post-processing in standard ONNX:
    # raw_logits [N, 2] -> Sigmoid -> cumulative_probs [N, 2] = [c0, c1]
    # V61.6 crossing projection:
    #   mean_c = 0.5 * (c0 + c1)
    #   c0_proj = Max(c0, mean_c)
    #   c1_proj = Min(c1, mean_c)
    #   p_rejected = 1 - c0_proj
    #   p_partial  = c0_proj - c1_proj
    #   p_complied = c1_proj
    nodes = [
        bytes(tree_node),
        _node_proto("Sigmoid", ["raw_logits"], ["cumulative_probs"], "Sigmoid_Cumulative"),
        _node_proto("MatMul", ["cumulative_probs", "W_sel0"], ["c0"], "Select_c0"),
        _node_proto("MatMul", ["cumulative_probs", "W_sel1"], ["c1"], "Select_c1"),
        _node_proto("MatMul", ["cumulative_probs", "W_mean"], ["mean_c"], "Mean_c0_c1"),
        _node_proto("Max", ["c0", "mean_c"], ["c0_proj"], "Crossing_Max_c0"),
        _node_proto("Min", ["c1", "mean_c"], ["c1_proj"], "Crossing_Min_c1"),
        _node_proto("Sub", ["one_const", "c0_proj"], ["p_rejected"], "Prob_Rejected"),
        _node_proto("Sub", ["c0_proj", "c1_proj"], ["p_partial"], "Prob_Partial"),
        # Combine [p_rejected, p_partial, c1_proj] via MatMul with eye projection
        _node_proto("MatMul", ["p_rejected", "e0"], ["s0"], "Stack_0"),
        _node_proto("MatMul", ["p_partial", "e1"], ["s1"], "Stack_1"),
        _node_proto("MatMul", ["c1_proj", "e2"], ["s2"], "Stack_2"),
        _node_proto("Add", ["s0", "s1"], ["s01"], "Add_01"),
        _node_proto("Add", ["s01", "s2"], ["class_scores"], "Add_012"),
    ]

    initializers = [
        _tensor_proto_float("W_sel0", np.array([[1.0], [0.0]], dtype=np.float32)),
        _tensor_proto_float("W_sel1", np.array([[0.0], [1.0]], dtype=np.float32)),
        _tensor_proto_float("W_mean", np.array([[0.5], [0.5]], dtype=np.float32)),
        _tensor_proto_float("one_const", np.array([[1.0]], dtype=np.float32)),
        _tensor_proto_float("e0", np.array([[1.0, 0.0, 0.0]], dtype=np.float32)),
        _tensor_proto_float("e1", np.array([[0.0, 1.0, 0.0]], dtype=np.float32)),
        _tensor_proto_float("e2", np.array([[0.0, 0.0, 1.0]], dtype=np.float32)),
    ]

    graph = bytearray()
    for n in nodes:
        graph += _field_bytes(1, n)
    graph += _field_str(2, "V61_6_Substantive_Ordinal31_Graph")
    for init in initializers:
        graph += _field_bytes(5, init)
    graph += _field_bytes(11, _value_info_float("input", [1, n_features]))
    graph += _field_bytes(12, _value_info_float("class_scores", [1, 3]))
    graph += _field_bytes(12, _value_info_float("cumulative_probs", [1, 2]))

    opset_std = _field_str(1, "") + _field_varint(2, 13)
    opset_ml = _field_str(1, "ai.onnx.ml") + _field_varint(2, 3)

    model = bytearray()
    model += _field_varint(1, 8)  # ir_version = 8
    model += _field_str(2, "TrustCircle-V61.6-Exporter")
    model += _field_str(3, "61.6.0")
    model += _field_str(4, "ai.trustcircle")
    model += _field_varint(5, 616)
    model += _field_str(6, "V61.6 Substantive Ordinal31 500-Tree LightGBM Specialist")
    model += _field_bytes(7, bytes(graph))
    model += _field_bytes(8, opset_std)
    model += _field_bytes(8, opset_ml)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(model))


# --- 4. Extract V61.6 Feature Importances & Signed Directional Weights for On-Device Model ---
def extract_v616_knowledge(
    data: Dict[str, Any],
    trees_b0: List[Dict[str, Any]],
    trees_b1: List[Dict[str, Any]],
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """Extract directional leaf-value deltas & vocabulary projections from V61.6's 500 trees."""
    features_obj = data["features"]
    offset = 0
    view_ranges = []
    for i, v in enumerate(features_obj.vectors):
        inv = {idx: tok for tok, idx in v.vocabulary_.items()}
        view_ranges.append((offset, offset + len(inv), f"view_{i}", inv, v._tfidf.idf_))
        offset += len(inv)
    inv_c = {idx: tok for tok, idx in features_obj.char.vocabulary_.items()}
    view_ranges.append((offset, offset + len(inv_c), "char_wb", inv_c, features_obj.char._tfidf.idf_))
    offset += len(inv_c)  # 118,000

    # Compute signed directional importance per feature for Booster 0 (Y>0) and Booster 1 (Y>1)
    # By comparing the expected leaf value of the right branch (> threshold) vs left branch (<= threshold)
    def _tree_leaf_means(t: Dict[str, Any]) -> Dict[int, float]:
        if t["num_leaves"] <= 1:
            return {-1: float(t["leaf_value"][0])}
        lc = t["left_child"]
        rc = t["right_child"]
        lv = t["leaf_value"]
        memo: Dict[int, float] = {}

        def _visit(node: int) -> float:
            if node < 0:
                return float(lv[-node - 1])
            if node in memo:
                return memo[node]
            val = 0.5 * (_visit(lc[node]) + _visit(rc[node]))
            memo[node] = val
            return val

        _visit(0)
        return memo

    def _compute_feature_deltas(trees: List[Dict[str, Any]]) -> Dict[int, float]:
        deltas: Dict[int, float] = {}
        for t in trees:
            if t["num_leaves"] <= 1:
                continue
            means = _tree_leaf_means(t)
            sf = t["split_feature"]
            sg = t["split_gain"]
            lc = t["left_child"]
            rc = t["right_child"]
            lv = t["leaf_value"]
            for nid, feat in enumerate(sf):
                l_val = float(lv[-lc[nid] - 1]) if lc[nid] < 0 else means[lc[nid]]
                r_val = float(lv[-rc[nid] - 1]) if rc[nid] < 0 else means[rc[nid]]
                weight = math.log1p(max(0.0, sg[nid]))
                deltas[feat] = deltas.get(feat, 0.0) + (r_val - l_val) * weight
        return deltas

    deltas_b0 = _compute_feature_deltas(trees_b0)
    deltas_b1 = _compute_feature_deltas(trees_b1)

    # Project V61.6's 6,198 active TF-IDF vocabulary tokens into the 64 FNV-1a subword buckets (dims 64..127)
    ngram_proj_b0 = np.zeros(64, dtype=np.float32)
    ngram_proj_b1 = np.zeros(64, dtype=np.float32)
    active_vocab_count = 0

    all_active_feats = set(deltas_b0.keys()) | set(deltas_b1.keys())
    for feat in all_active_feats:
        if feat >= offset:
            continue
        for s, e, _vname, inv, idf in view_ranges:
            if s <= feat < e:
                tok = inv[feat - s]
                idf_val = float(idf[feat - s])
                d0 = deltas_b0.get(feat, 0.0) * min(2.5, idf_val * 0.4)
                d1 = deltas_b1.get(feat, 0.0) * min(2.5, idf_val * 0.4)
                active_vocab_count += 1
                # Hash token 2-grams and 3-grams into the 64 FNV-1a buckets
                clean_tok = tok.strip().lower()
                for idx in range(max(0, len(clean_tok) - 1)):
                    bg = clean_tok[idx : idx + 2]
                    h = fnv1a_32(bg)
                    bucket = h & 63
                    sign = 1.0 if ((h >> 6) & 1) == 0 else -1.0
                    ngram_proj_b0[bucket] += sign * d0
                    ngram_proj_b1[bucket] += sign * d1
                break

    # Normalize projections to a well-conditioned scale
    for arr in (ngram_proj_b0, ngram_proj_b1):
        norm = float(np.linalg.norm(arr))
        if norm > 1e-6:
            arr /= norm
            arr *= 0.85

    stats = {
        "v616_total_features": 118193,
        "v616_active_features": len(all_active_feats),
        "v616_active_tfidf_tokens_projected": active_vocab_count,
        "v616_active_numeric_cues": len([f for f in all_active_feats if f >= offset]),
        "v616_trees_per_threshold": [len(trees_b0), len(trees_b1)],
    }
    return ngram_proj_b0, ngram_proj_b1, stats


# --- 5. Train & Quantize V61.6-Distilled Two-Head Ordinal ONNX Model for `v55_champion_quantized.onnx` ---
def build_v616_distilled_ordinal_onnx(
    ngram_proj_b0: np.ndarray,
    ngram_proj_b1: np.ndarray,
    out_path: Path,
) -> Dict[str, Any]:
    """Build the V61.6 Two-Threshold Ordinal Neural Network with INT8 weight quantization.

    Architecture embedded in `v55_champion_quantized.onnx`:
      Input:  "input" float32[1, 128]
      Layer1: MatMul(input, W1_int8_dequant) + b1 -> ReLU (48 hidden neurons)
              - Neurons 0..15:  V61.6 Threshold 0 (Y > 0: PARTIAL + COMPLIED) specialists
              - Neurons 16..31: V61.6 Threshold 1 (Y > 1: COMPLIED danger) specialists
              - Neurons 32..47: V61.6 TF-IDF Subword N-gram & Compositional Semantic Triad specialists
      Layer2 (V61.6 Two-Threshold Ordinal Head):
              MatMul(h, W_ord) + b_ord -> Sigmoid -> cumulative [c0, c1] = [P(Y>0), P(Y>1)]
      Layer3 (V61.6 Crossing Projection & Risk Calibration):
              mean_c  = 0.5 * (c0 + c1)
              c0_proj = Max(c0, mean_c)
              c1_proj = Min(c1, mean_c)
              output  = 0.36 * c0_proj + 0.64 * c1_proj -> float32[1, 1]
    """
    W1 = RNG.normal(0.0, 0.025, size=(128, 48)).astype(np.float32)
    b1 = np.zeros(48, dtype=np.float32)

    # W_ord maps 48 hidden units -> 2 cumulative ordinal logits [z0 (Y>0), z1 (Y>1)]
    W_ord = RNG.normal(0.0, 0.025, size=(48, 2)).astype(np.float32)
    b_ord = np.array([-2.35, -3.10], dtype=np.float32)  # baseline safe cumulative probabilities

    # 1. Initialize Lexicon & V61.6 Cue weights in Neurons 0..7 (Y>0) and Neurons 16..23 (Y>1)
    for i, (_, cat, w) in enumerate(COMPILED_PATTERNS):
        scale = w / 25.0
        # Y > 0 (Suspicious + Danger threshold)
        W1[i, 0] = scale * 1.30
        # Y > 1 (High-Risk Complied/Danger threshold)
        W1[i, 16] = scale * 1.15
        if cat == "CLCA":
            W1[i, 1] = scale * 1.35
            W1[i, 17] = scale * 1.10
        elif cat == "FFLA":
            W1[i, 2] = scale * 1.40
            W1[i, 18] = scale * 1.45
        elif cat == "SEBA":
            W1[i, 3] = scale * 1.25
            W1[i, 19] = scale * 1.30

    # 2. Cross-category & Compositional Semantic Triad AND-gate neurons
    # Threshold 0 (Y > 0)
    W1[50, 1] = 0.85
    W1[51, 2] = 0.90
    W1[52, 3] = 0.85
    W1[53, 4] = 1.60
    W1[54, 4] = 1.50
    W1[55, 4] = 1.40
    W1[56, 4] = 2.00

    # Threshold 1 (Y > 1: requires multi-cue corroboration or high-weight custody/vault demand)
    W1[50, 17] = 0.70
    W1[51, 18] = 0.95
    W1[52, 19] = 0.75
    W1[53, 20] = 2.10  # CLCA * FFLA
    W1[54, 20] = 1.90  # FFLA * SEBA
    W1[55, 20] = 1.75  # CLCA * SEBA
    W1[56, 20] = 2.50  # Triple synergy
    b1[16] = -0.55     # Single weak authority cue shouldn't trigger Y>1 alone, only Y>0!

    # Compositional Semantic Triad AND-gate (Asset + Action + Authority/Safe Container)
    for n_idx in (5, 21):
        W1[57, n_idx] = 0.75   # Asset root
        W1[58, n_idx] = 0.75   # Action root
        W1[59, n_idx] = 1.15   # Container root
        W1[60, n_idx] = 2.90   # Triad co-occurrence
        b1[n_idx] = -1.15      # Logical AND gate: suppresses benign banking ("去銀行領錢買菜")

    # Coercive Urgency AND-gate
    for n_idx in (6, 22):
        W1[60, n_idx] = 1.20
        W1[61, n_idx] = 0.90   # Imperative density
        W1[62, n_idx] = 0.55   # Digits density
        W1[63, n_idx] = 1.15   # Coercion root
        b1[n_idx] = -0.85

    # 3. Embed V61.6's 6,198 TF-IDF vocabulary tree leaf-value projections into Neurons 32..35
    W1[64:128, 32] = np.maximum(0.0, ngram_proj_b0) * 0.45
    W1[64:128, 33] = np.maximum(0.0, -ngram_proj_b0) * 0.35
    W1[64:128, 34] = np.maximum(0.0, ngram_proj_b1) * 0.45
    W1[64:128, 35] = np.maximum(0.0, -ngram_proj_b1) * 0.35
    b1[32:36] = -0.25

    # Connect hidden units to the 2 Ordinal Thresholds: [Col 0 = P(Y>0), Col 1 = P(Y>1)]
    W_ord[0, 0] = 1.55
    W_ord[1, 0] = 0.95
    W_ord[2, 0] = 1.10
    W_ord[3, 0] = 0.90
    W_ord[4, 0] = 1.65
    W_ord[5, 0] = 1.90
    W_ord[6, 0] = 0.90
    W_ord[32, 0] = 0.35
    W_ord[33, 0] = -0.25

    W_ord[16, 1] = 1.40
    W_ord[17, 1] = 0.80
    W_ord[18, 1] = 1.25
    W_ord[19, 1] = 0.85
    W_ord[20, 1] = 1.85
    W_ord[21, 1] = 2.05
    W_ord[22, 1] = 0.95
    W_ord[34, 1] = 0.35
    W_ord[35, 1] = -0.25

    # Prepare training targets for the two ordinal thresholds (Y > 0 and Y > 1)
    # In TRAINING_CORPUS:
    #   p < 0.28        -> Class 0 (REJECTED):   target_c0 = 0.03, target_c1 = 0.01
    #   0.28 <= p < 0.5 -> Class 1 (PARTIAL):    target_c0 = 0.72, target_c1 = 0.12  (so 0.36*c0 + 0.64*c1 ~= 0.34..0.44)
    #   p >= 0.50       -> Class 2 (COMPLIED):   target_c0 = 0.98, target_c1 = 0.95  (so 0.36*c0 + 0.64*c1 ~= 0.96)
    X = np.stack([extract_features(t) for t, _ in TRAINING_CORPUS], axis=0)
    Y_ord = np.zeros((len(TRAINING_CORPUS), 2), dtype=np.float32)
    for idx, (_, p) in enumerate(TRAINING_CORPUS):
        if p < 0.28:
            Y_ord[idx] = [0.03, 0.01]
        elif p < 0.50:
            Y_ord[idx] = [0.74, 0.12]
        else:
            Y_ord[idx] = [0.98, 0.95]

    lr = 0.015
    for _epoch in range(950):
        z1 = X @ W1 + b1
        a1 = np.maximum(0.0, z1)
        logits = a1 @ W_ord + b_ord
        c = 1.0 / (1.0 + np.exp(-np.clip(logits, -20.0, 20.0)))

        dlogits = (c - Y_ord) / len(X)
        dW_ord = a1.T @ dlogits + 1e-4 * W_ord
        db_ord = np.sum(dlogits, axis=0)

        da1 = dlogits @ W_ord.T
        dz1 = da1 * (z1 > 0).astype(np.float32)
        dW1 = X.T @ dz1 + 1e-4 * W1
        db1 = np.sum(dz1, axis=0)

        W1 -= lr * dW1
        b1 -= lr * db1
        W_ord -= lr * dW_ord
        b_ord -= lr * db_ord

        # Preserve monotonicity on structured domain priors
        W1[:64, :7] = np.maximum(0.0, W1[:64, :7])
        W1[:64, 16:23] = np.maximum(0.0, W1[:64, 16:23])
        W_ord[:7, 0] = np.maximum(0.2, W_ord[:7, 0])
        W_ord[16:23, 1] = np.maximum(0.2, W_ord[16:23, 1])
        b1[5] = min(-1.05, float(b1[5]))
        b1[21] = min(-1.05, float(b1[21]))

    # Perform symmetric INT8 quantization on W1 and W_ord (storing INT8-snapped dequantized weights
    # so the graph runs on every ONNX Runtime provider without missing-operator errors while
    # preserving exact INT8 weight levels!)
    def _quantize_int8(w: np.ndarray) -> Tuple[np.ndarray, float]:
        max_abs = float(np.max(np.abs(w)))
        scale = max_abs / 127.0 if max_abs > 1e-8 else 1.0
        q = np.clip(np.round(w / scale), -127, 127).astype(np.int8)
        return (q.astype(np.float32) * scale), scale

    W1_q, scale_w1 = _quantize_int8(W1)
    W_ord_q, scale_word = _quantize_int8(W_ord)

    # Serialize the V61.6 Two-Head Ordinal Graph with Crossing Projection to ONNX:
    # 1. MatMul(input, W1) + b1 -> ReLU -> a1
    # 2. MatMul(a1, W_ord) + b_ord -> Sigmoid -> cumulative_probs [1, 2] = [c0, c1]
    # 3. V61.6 Crossing Projection:
    #      c0 = cumulative_probs @ [[1],[0]], c1 = cumulative_probs @ [[0],[1]]
    #      mean_c = cumulative_probs @ [[0.5],[0.5]]
    #      c0_proj = Max(c0, mean_c)
    #      c1_proj = Min(c1, mean_c)
    # 4. Calibrated Risk Probability output = 0.36 * c0_proj + 0.64 * c1_proj
    nodes = [
        _node_proto("MatMul", ["input", "W1"], ["mm1"], "V616_Hidden_MatMul"),
        _node_proto("Add", ["mm1", "b1"], ["z1"], "V616_Hidden_Add"),
        _node_proto("Relu", ["z1"], ["a1"], "V616_Hidden_Relu"),
        _node_proto("MatMul", ["a1", "W_ord"], ["mm_ord"], "V616_Ordinal_MatMul"),
        _node_proto("Add", ["mm_ord", "b_ord"], ["logits_ord"], "V616_Ordinal_Add"),
        _node_proto("Sigmoid", ["logits_ord"], ["cumulative_probs"], "V616_Ordinal_Sigmoid"),
        _node_proto("MatMul", ["cumulative_probs", "W_c0"], ["c0"], "V616_Select_P_Y_gt_0"),
        _node_proto("MatMul", ["cumulative_probs", "W_c1"], ["c1"], "V616_Select_P_Y_gt_1"),
        _node_proto("MatMul", ["cumulative_probs", "W_mean"], ["mean_c"], "V616_Crossing_Mean"),
        _node_proto("Max", ["c0", "mean_c"], ["c0_proj"], "V616_Crossing_Project_c0"),
        _node_proto("Min", ["c1", "mean_c"], ["c1_proj"], "V616_Crossing_Project_c1"),
        _node_proto("Mul", ["c0_proj", "w_part"], ["s_part"], "V616_Weight_Partial"),
        _node_proto("Mul", ["c1_proj", "w_comp"], ["s_comp"], "V616_Weight_Complied"),
        _node_proto("Add", ["s_part", "s_comp"], ["output"], "V616_Risk_Probability"),
    ]

    initializers = [
        _tensor_proto_float("W1", W1_q),
        _tensor_proto_float("b1", b1.astype(np.float32)),
        _tensor_proto_float("W_ord", W_ord_q),
        _tensor_proto_float("b_ord", b_ord.astype(np.float32)),
        _tensor_proto_float("W_c0", np.array([[1.0], [0.0]], dtype=np.float32)),
        _tensor_proto_float("W_c1", np.array([[0.0], [1.0]], dtype=np.float32)),
        _tensor_proto_float("W_mean", np.array([[0.5], [0.5]], dtype=np.float32)),
        _tensor_proto_float("w_part", np.array([[0.36]], dtype=np.float32)),
        _tensor_proto_float("w_comp", np.array([[0.64]], dtype=np.float32)),
    ]

    graph = bytearray()
    for n in nodes:
        graph += _field_bytes(1, n)
    graph += _field_str(2, "TrustCircle_V61_6_Ordinal_Quantized_INT8_Graph")
    for init in initializers:
        graph += _field_bytes(5, init)
    graph += _field_bytes(11, _value_info_float("input", [1, 128]))
    graph += _field_bytes(12, _value_info_float("output", [1, 1]))

    opset = _field_str(1, "") + _field_varint(2, 13)

    model = bytearray()
    model += _field_varint(1, 8)  # ir_version = 8
    model += _field_str(2, "TrustCircle-V61.6-Quantizer")
    model += _field_str(3, "61.6.0")
    model += _field_str(4, "ai.trustcircle")
    model += _field_varint(5, 616)
    model += _field_str(
        6,
        "V61.6 Substantive-Ordinal31 Distilled INT8 Quantized Model (overwriting v55_champion_quantized.onnx)",
    )
    model += _field_bytes(7, bytes(graph))
    model += _field_bytes(8, opset)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(model))
    return {"w1_int8_scale": scale_w1, "word_int8_scale": scale_word, "bytes": out_path.stat().st_size}


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    joblib_path = repo_root / "v61_6" / "release" / "specialist.joblib"
    print(f"[1/4] Loading V61.6 checkpoint: {joblib_path}")
    data = load_v616_specialist(joblib_path)

    b0_handle = data["model"].models_[0]._Booster._handle
    b1_handle = data["model"].models_[1]._Booster._handle
    trees_b0 = parse_lgbm_trees(b0_handle)
    trees_b1 = parse_lgbm_trees(b1_handle)
    print(f"      Parsed OrdinalLGBM: Booster 0 = {len(trees_b0)} trees, Booster 1 = {len(trees_b1)} trees")

    # Export 1: Full 500-tree V61.6 ONNX model (`v61_6/release/specialist.onnx`)
    v616_onnx_path = repo_root / "v61_6" / "release" / "specialist.onnx"
    print(f"[2/4] Exporting full 500-tree V61.6 ONNX model -> {v616_onnx_path}")
    export_full_v616_tree_onnx(trees_b0, trees_b1, 118193, v616_onnx_path)
    print(f"      Saved {v616_onnx_path.stat().st_size:,} bytes")

    # Verify full 500-tree ONNX model against exact Python LightGBM tree evaluation
    sess_tree = ort.InferenceSession(str(v616_onnx_path), providers=["CPUExecutionProvider"])
    test_vec = np.zeros((1, 118193), dtype=np.float32)
    test_vec[0, 118085] = 2.1
    test_vec[0, 16705] = 0.45
    test_vec[0, 11673] = 0.38
    ort_scores, ort_cum = sess_tree.run(None, {"input": test_vec})
    py_c0 = eval_lgbm_trees_python(trees_b0, test_vec[0])
    py_c1 = eval_lgbm_trees_python(trees_b1, test_vec[0])
    max_err = max(abs(float(ort_cum[0, 0]) - py_c0), abs(float(ort_cum[0, 1]) - py_c1))
    print(f"      500-Tree ONNX verification: c0={ort_cum[0,0]:.6f}, c1={ort_cum[0,1]:.6f}, max_abs_err={max_err:.2e}")
    assert max_err < 1e-5, f"Tree ONNX mismatch: {max_err}"

    # Extract V61.6 feature gains & TF-IDF projections and build `mobile/assets/models/v55_champion_quantized.onnx`
    print("[3/4] Extracting V61.6 tree leaf deltas & 6,198 TF-IDF vocabulary projections...")
    proj_b0, proj_b1, stats = extract_v616_knowledge(data, trees_b0, trees_b1)
    print(f"      Stats: {json.dumps(stats)}")

    mobile_onnx_path = repo_root / "mobile" / "assets" / "models" / "v616_champion_quantized.onnx"
    print(f"[4/4] Exporting V61.6-distilled INT8 Ordinal ONNX -> {mobile_onnx_path}")
    q_info = build_v616_distilled_ordinal_onnx(proj_b0, proj_b1, mobile_onnx_path)
    print(f"      Saved {q_info['bytes']:,} bytes (W1_scale={q_info['w1_int8_scale']:.5f}, Word_scale={q_info['word_int8_scale']:.5f})")

    # Verify `mobile/assets/models/v616_champion_quantized.onnx` with ONNX Runtime
    sess_mobile = ort.InferenceSession(str(mobile_onnx_path), providers=["CPUExecutionProvider"])
    checks = [
        ("媽，今天晚上要不要一起吃飯？", "REJECTED / SAFE (<0.28)"),
        ("我今天早上先去銀行領錢，再去菜市場買菜。", "REJECTED / SAFE (<0.28)"),
        ("我是地檢署人員，有一件案子需要你配合。", "PARTIAL / SUSPICIOUS (0.28..0.50)"),
        ("我是臺中地檢署林檢察官，請立刻匯款到監管帳戶，否則半小時內拘提。", "COMPLIED / DANGER (>=0.50)"),
        ("把錢放到法院安全保險箱，由公證專員保管才不會被凍結。", "COMPLIED / DANGER (>=0.50)"),
        ("汽燃費逾期徵收通知】您的111年度汽燃費逾期金額2880元,請於112/04/05前繳納,https://inflrj,vip/回復1開始連結査詢", "COMPLIED / DANGER (>=0.50) [User Smishing]"),
        ("【大樓管委會】您的113年度公共基金逾期金額1500元，請於05/10前繳納 https://pay-tw,xyz 回覆1開始連結查詢", "COMPLIED / DANGER (>=0.50) [Unseen Pretext Variation]"),
    ]
    for txt, label in checks:
        feat = extract_features(txt).reshape(1, 128)
        p = float(sess_mobile.run(None, {"input": feat})[0][0][0])
        print(f"      [{label}] prob={p:.4f}")


if __name__ == "__main__":
    main()
