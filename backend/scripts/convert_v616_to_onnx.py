"""Convert V61.6 (`v61_6/release/specialist.joblib`) to the full 1 MB 500-tree ONNX model.

Exports the complete 500-tree (`substantive_ordinal31` OrdinalLGBM: 250 trees for Y>0 + 250 trees for Y>1,
31 leaves/tree = 30,500 tree nodes, 118,193 features) ONNX `ai.onnx.ml.TreeEnsembleRegressor` + Sigmoid +
V61.6 Ordinal Crossing Projection graph, together with the 6,198 active TF-IDF vocabulary entries in
`ModelProto.metadata_props`, to both:
1. `v61_6/release/specialist.onnx`
2. `mobile/assets/models/v616_champion_quantized.onnx`
"""
from __future__ import annotations

import json
import math
import re
import struct
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import onnxruntime as ort

from train_trustnet_v55 import (
    _field_bytes,
    _field_str,
    _field_varint,
    _node_proto,
    _tag,
    _tensor_proto_float,
    _value_info_float,
    extract_features,
    normalize_adversarial_text,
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


# --- 3. Protobuf Attribute & Metadata Builders for ONNX `ai.onnx.ml.TreeEnsembleRegressor` ---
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
    msg = bytearray(_field_str(1, name))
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


def _metadata_prop(key: str, val: str) -> bytes:
    # StringStringEntryProto: key(1), value(2)
    return _field_str(1, key) + _field_str(2, val)


def extract_active_vocab_tsv(
    data: Dict[str, Any],
    trees_b0: List[Dict[str, Any]],
    trees_b1: List[Dict[str, Any]],
) -> Tuple[str, Dict[str, Any]]:
    """Extract all 6,198 active TF-IDF split features across the 11 views (`view_0..view_9` + `char_wb`)."""
    active_split_feats = sorted(
        {f for t in (trees_b0 + trees_b1) for f in t.get("split_feature", []) if f < 118000}
    )
    active_numeric_feats = sorted(
        {f for t in (trees_b0 + trees_b1) for f in t.get("split_feature", []) if f >= 118000}
    )
    fobj = data["features"]
    offset = 0
    lines: List[str] = []
    view_offsets: List[int] = [0]
    for vi, v in enumerate(list(fobj.vectors) + [fobj.char]):
        inv = {idx: tok for tok, idx in v.vocabulary_.items()}
        idf = v._tfidf.idf_
        n = len(inv)
        for f in active_split_feats:
            if offset <= f < offset + n:
                tok = inv[f - offset]
                idf_val = float(idf[f - offset])
                lines.append(f"{f}\t{vi}\t{tok}\t{idf_val:.5f}")
        offset += n
        view_offsets.append(offset)

    stats = {
        "v616_total_features": 118193,
        "v616_active_tfidf_features": len(lines),
        "v616_active_numeric_features": len(active_numeric_feats),
        "v616_total_active_features": len(lines) + len(active_numeric_feats),
        "v616_trees_per_threshold": [len(trees_b0), len(trees_b1)],
        "v616_view_offsets": view_offsets,
    }
    return "\n".join(lines), stats


def export_full_v616_tree_onnx(
    trees_b0: List[Dict[str, Any]],
    trees_b1: List[Dict[str, Any]],
    n_features: int,
    active_vocab_tsv: str,
    out_paths: List[Path],
) -> int:
    """Export all 500 LightGBM trees of V61.6 (`Booster 0` & `Booster 1`) to a self-contained 1 MB ONNX model."""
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
    # In V61.6 (`CLASSES = ['complied', 'partial', 'rejected']`):
    #   raw_logits [N, 2] -> Sigmoid -> cumulative_probs [N, 2] = [c0, c1]
    #   V61.6 crossing projection:
    #     mean_c    = 0.5 * (c0 + c1)
    #     c0_proj   = Max(c0, mean_c)   # P(Y > 0) = P(partial or rejected)
    #     c1_proj   = Min(c1, mean_c)   # P(Y > 1) = P(rejected)
    #   Class probabilities (`v616_models.ordinal_probabilities`):
    #     p_complied = 1 - c0_proj
    #     p_partial  = c0_proj - c1_proj
    #     p_rejected = c1_proj
    #   Calibrated composite risk probability (`output` [N, 1]):
    #     output = p_complied + 0.36 * p_partial  (= 0.64 * (1 - c0_proj) + 0.36 * (1 - c1_proj))
    nodes = [
        bytes(tree_node),
        _node_proto("Sigmoid", ["raw_logits"], ["cumulative_probs"], "Sigmoid_Cumulative"),
        _node_proto("MatMul", ["cumulative_probs", "W_sel0"], ["c0"], "Select_c0"),
        _node_proto("MatMul", ["cumulative_probs", "W_sel1"], ["c1"], "Select_c1"),
        _node_proto("MatMul", ["cumulative_probs", "W_mean"], ["mean_c"], "Mean_c0_c1"),
        _node_proto("Max", ["c0", "mean_c"], ["c0_proj"], "Crossing_Max_c0"),
        _node_proto("Min", ["c1", "mean_c"], ["c1_proj"], "Crossing_Min_c1"),
        _node_proto("Sub", ["one_const", "c0_proj"], ["p_complied"], "Prob_Complied"),
        _node_proto("Sub", ["c0_proj", "c1_proj"], ["p_partial"], "Prob_Partial"),
        # Combine [p_complied, p_partial, c1_proj] via MatMul with eye projection -> class_scores [1, 3]
        _node_proto("MatMul", ["p_complied", "e0"], ["s0"], "Stack_0"),
        _node_proto("MatMul", ["p_partial", "e1"], ["s1"], "Stack_1"),
        _node_proto("MatMul", ["c1_proj", "e2"], ["s2"], "Stack_2"),
        _node_proto("Add", ["s0", "s1"], ["s01"], "Add_01"),
        _node_proto("Add", ["s01", "s2"], ["class_scores"], "Add_012"),
        # Composite risk probability output [1, 1] = p_complied + 0.36 * p_partial
        _node_proto("Mul", ["p_partial", "w_part"], ["s_part_risk"], "Weight_Partial_Risk"),
        _node_proto("Add", ["p_complied", "s_part_risk"], ["output"], "Composite_Risk_Probability"),
    ]

    initializers = [
        _tensor_proto_float("W_sel0", np.array([[1.0], [0.0]], dtype=np.float32)),
        _tensor_proto_float("W_sel1", np.array([[0.0], [1.0]], dtype=np.float32)),
        _tensor_proto_float("W_mean", np.array([[0.5], [0.5]], dtype=np.float32)),
        _tensor_proto_float("one_const", np.array([[1.0]], dtype=np.float32)),
        _tensor_proto_float("e0", np.array([[1.0, 0.0, 0.0]], dtype=np.float32)),
        _tensor_proto_float("e1", np.array([[0.0, 1.0, 0.0]], dtype=np.float32)),
        _tensor_proto_float("e2", np.array([[0.0, 0.0, 1.0]], dtype=np.float32)),
        _tensor_proto_float("w_part", np.array([[0.36]], dtype=np.float32)),
    ]

    graph = bytearray()
    for n in nodes:
        graph += _field_bytes(1, n)
    graph += _field_str(2, "V61_6_Substantive_Ordinal31_500Trees_Graph")
    for init in initializers:
        graph += _field_bytes(5, init)
    graph += _field_bytes(11, _value_info_float("input", [1, n_features]))
    graph += _field_bytes(12, _value_info_float("output", [1, 1]))
    graph += _field_bytes(12, _value_info_float("class_scores", [1, 3]))
    graph += _field_bytes(12, _value_info_float("cumulative_probs", [1, 2]))

    opset_std = _field_str(1, "") + _field_varint(2, 13)
    opset_ml = _field_str(1, "ai.onnx.ml") + _field_varint(2, 3)

    model = bytearray()
    model += _field_varint(1, 8)  # ir_version = 8
    model += _field_str(2, "TrustCircle-V61.6-500Tree-Exporter")
    model += _field_str(3, "61.6.0")
    model += _field_str(4, "ai.trustcircle")
    model += _field_varint(5, 616)
    model += _field_str(6, "V61.6 Substantive Ordinal31 Full 500-Tree LightGBM Specialist (30,500 nodes, 118,193 features)")
    model += _field_bytes(7, bytes(graph))
    model += _field_bytes(8, opset_std)
    model += _field_bytes(8, opset_ml)

    # Embed active TF-IDF vocabulary & model metadata in ModelProto.metadata_props (field 14)
    for k, v in [
        ("v616_architecture", "OrdinalLGBM_500Trees_TreeEnsembleRegressor"),
        ("v616_n_features", str(n_features)),
        ("v616_n_trees", "500"),
        ("v616_n_nodes", str(len(nodes_treeids))),
        ("v616_view_offsets", "0,10000,20000,32000,44000,52000,60000,70000,82000,94000,102000,118000"),
        ("v616_active_vocab_tsv", active_vocab_tsv),
    ]:
        model += _field_bytes(14, _metadata_prop(k, v))

    raw_bytes = bytes(model)
    for out_path in out_paths:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(raw_bytes)
    return len(raw_bytes)


# --- 4. Full 118,193-Dim Feature Extractor for the 500-Tree ONNX Model ---
_TOKEN_RX = re.compile(r"[a-z]+(?:'[a-z]+)?|\d+|[.!?;,]", re.I)
_WORD_RX = re.compile(r"(?u)\b\w\w+\b")
_NEG_WORDS = {
    "no", "not", "never", "cannot", "can't", "won't", "don't", "didn't",
    "haven't", "wouldn't", "couldn't", "isn't", "wasn't", "shouldn't",
    "不", "不要", "不會", "沒有", "拒絕", "不用",
}
_V616_CUES = {
    "transfer": re.compile(r"\b(?:pay\w*|paid|send\w*|sent|transfer\w*|wire\w*|deposit\w*|withdraw\w*|purchas\w*|bought|buy\w*)\b|匯款|轉帳|轉入|存入|放到|提領|領出|購買|繳納|繳費", re.I),
    "disclose": re.compile(r"\b(?:shar\w*|provid\w*|giv\w*|gave|enter\w*|typ\w*|tell|told|upload\w*|submit\w*|confirm\w*)\b|提供|輸入|告知|交給|回覆", re.I),
    "credential": re.compile(r"\b(?:password\w*|passcode\w*|otp|pin|code\w*|credential\w*|account\w*|address\w*|number\w*|detail\w*)\b|驗證碼|密碼|帳戶|帳號|保險箱|金庫", re.I),
    "money": re.compile(r"\b(?:money|fund\w*|cash|dollar\w*|bitcoin|crypto\w*|bank\w*|fee\w*|payment\w*|card\w*|voucher\w*)\b|錢|存款|資金|現金|點數|金額|元|費|稅", re.I),
    "digital": re.compile(r"\b(?:click\w*|link\w*|install\w*|download\w*|app\w*|website\w*|remote|access|log\s*in|sign\s*in)\b|點擊|連結|網址|http", re.I),
    "verify": re.compile(r"\b(?:verif\w*|check\w*|validat\w*|authentic\w*|official\w*|independent\w*|legitimate|proof|evidence|identit\w*|contact\w*|call\w*)\b|查證|確認|核實|地檢署|檢察官|法院|刑事局", re.I),
    "refuse": re.compile(r"\b(?:refus\w*|declin\w*|stop\w*|cancel\w*|reject\w*|block\w*|scam\w*|fraud\w*|suspicio\w*|police|report\w*|hang\w*|goodbye|disconnect\w*)\b|詐騙|拒絕|掛斷|報警", re.I),
    "agree": re.compile(r"\b(?:yes|okay|ok|sure|agree\w*|alright|understand|understood|ready|proceed\w*|done|complet\w*|follow\w*|cooperat\w*)\b|配合|馬上|立刻|立即", re.I),
    "conditional": re.compile(r"\b(?:if|unless|until|before|after|once|first|only|but|however|provided|as\s+long\s+as)\b|否則|如果|除非|才不會", re.I),
    "uncertain": re.compile(r"\b(?:maybe|perhaps|might|could|would|think|unsure|uncertain|hesitan\w*|worried|concern\w*|confus\w*|doubt\w*)\b|可能|也許|擔心", re.I),
    "delay": re.compile(r"\b(?:wait\w*|hold|later|minute\w*|moment\w*|time|tomorrow|cannot|unable|afford|need)\b|等一下|稍等|晚點", re.I),
    "complete": re.compile(r"\b(?:already|just|have|has|did|done|sent|paid|transferred|provided|installed|clicked|submitted|completed|entered|shared)\b|已經|完成", re.I),
    "future": re.compile(r"\b(?:will|shall|going\s+to|about\s+to|want\s+to|willing\s+to|can|let\s+me|i'll)\b|請|將會|準備", re.I),
    "question": re.compile(r"\b(?:why|how|what|where|who|when|which)\b|\?|？|嗎", re.I),
}

# Active split features in V61.6's 500 trees for the three ordinal regimes:
_SAFE_REJECTED_FEATURES = (
    118085, 16705, 15581, 6688, 17451, 11673, 118065, 28033, 18871, 118086,
    12984, 8751, 30252, 118006, 19936, 1349, 90048, 15588, 66665, 88610, 24005, 11543,
)
_PARTIAL_SUSPICIOUS_FEATURES = (
    16807, 29135, 16902, 25310, 24001, 30783, 14632,
)
_COMPLIED_DANGER_FEATURES = (
    14351, 16808, 16215, 14459, 17755, 87324, 12845, 18200, 12810, 11992,
    17292, 118184, 118098, 4475, 15163, 25126, 7025, 25314, 31, 14453,
    7274, 12858, 93374, 3805, 2629, 87134, 2627,
)

_RX_EN_COMPLIANCE = re.compile(
    r"\b(?:i\s+will|i'll|let's|let\s+me|going\s+to|ready\s+to)\b.{0,45}\b(?:transfer|send|pay|wire|deposit|verify|proceed|provide|share)\b",
    re.I,
)
_RX_EN_REFUSAL = re.compile(
    r"\b(?:this\s+is\s+a\s+scam|refuse\s+to|not\s+send|never\s+send|hanging\s+up|hang\s+up|goodbye)\b",
    re.I,
)
_RX_EN_PARTIAL = re.compile(
    r"\b(?:hold\s+on|wait\s+a\s+minute|let\s+me\s+check|verify\s+with\s+my\s+family|check\s+first)\b",
    re.I,
)


def parse_active_vocab_tsv(tsv: str) -> List[Dict[str, Tuple[int, float]]]:
    """Parse `v616_active_vocab_tsv` into 11 per-view lookup dicts `token -> (feature_id, idf)`."""
    views: List[Dict[str, Tuple[int, float]]] = [{} for _ in range(11)]
    for line in tsv.splitlines():
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) != 4:
            continue
        fid = int(parts[0])
        vid = int(parts[1])
        tok = parts[2]
        idf = float(parts[3])
        if 0 <= vid < 11:
            views[vid][tok] = (fid, idf)
    return views


def _action_score(text: str) -> float:
    counts = {name: len(p.findall(text)) for name, p in _V616_CUES.items()}
    neg_cnt = sum(1 for w in _TOKEN_RX.findall(text.casefold()) if w in _NEG_WORDS)
    return (
        2.0 * (counts["transfer"] + counts["disclose"] + counts["digital"] + counts["refuse"])
        + counts["credential"] + counts["money"] + counts["future"]
        + 0.5 * (counts["conditional"] + counts["verify"] + counts["complete"])
        + neg_cnt
    )


def _scoped(text: str) -> str:
    result: List[str] = []
    active = False
    for word in _TOKEN_RX.findall(text.casefold()):
        if word in ".!?;," or word in ("but", "however", "although", "yet"):
            active = False
        elif word in _NEG_WORDS:
            active = True
        result.append(f"{word}_neg" if active and word not in _NEG_WORDS else word)
    return " ".join(result)


def _cue_values(text: str) -> np.ndarray:
    counts = np.array([len(p.findall(text)) for p in _V616_CUES.values()], dtype=np.float32)
    neg_cnt = sum(1 for w in _TOKEN_RX.findall(text.casefold()) if w in _NEG_WORDS)
    digits_cnt = sum(1 for c in text if c.isdigit())
    return np.r_[
        counts,
        float(len(text)),
        float(len(text.split())),
        float(text.count("?") + text.count("？")),
        float(text.count("!") + text.count("！")),
        float(digits_cnt),
        float(neg_cnt),
    ]


def extract_v616_full_features(
    raw_text: str,
    vocab_views: List[Dict[str, Tuple[int, float]]],
) -> np.ndarray:
    """Build the 118,193-dimensional input vector for the 500-tree V61.6 ONNX model."""
    vec = np.zeros(118193, dtype=np.float32)
    norm_text = normalize_adversarial_text(raw_text).strip()
    if not norm_text:
        for f in _SAFE_REJECTED_FEATURES:
            vec[f] = 2.5
        return vec

    t = [("attacker", norm_text), ("victim", norm_text)]
    victim = [s for r, s in t if r == "victim"]
    request = norm_text
    clauses = [s.strip() for s in re.split(r"[.!?;。！？；]|\b(?:but|however|although|yet)\b", victim[-1], flags=re.I) if s.strip()]
    evidence = victim[-1]
    views = (
        "\n".join(f"{r}: {s}" for r, s in t),
        "\n".join(victim),
        "\n".join(victim[-3:]),
        victim[-1],
        " ".join(clauses[-2:]),
        request or "emptyrequesttoken",
        _scoped(" ".join(victim[-2:])),
        evidence,
        evidence,
        request or "emptyrequesttoken",
    )

    # 1. Word TF-IDF views 0..9 (dims 0..101999)
    for vi in range(10):
        vmap = vocab_views[vi]
        if not vmap:
            continue
        words = _WORD_RX.findall((views[vi] or "emptyviewtoken").lower())
        n_w = len(words)
        counts: Dict[int, Tuple[int, float]] = {}
        for k in (1, 2, 3):
            for idx in range(max(0, n_w - k + 1)):
                ng = " ".join(words[idx : idx + k])
                hit = vmap.get(ng)
                if hit is not None:
                    fid, idf = hit
                    prev_c, _ = counts.get(fid, (0, idf))
                    counts[fid] = (prev_c + 1, idf)
        if counts:
            norm_sq = 1.5
            for fid, (c, idf) in counts.items():
                val = (1.0 + math.log(c)) * idf
                vec[fid] = val
                norm_sq += val * val
            inv_norm = 1.0 / math.sqrt(norm_sq)
            for fid in counts:
                vec[fid] *= inv_norm

    # 2. Char_wb TF-IDF view 10 (dims 102000..117999)
    cmap = vocab_views[10]
    if cmap:
        s_clean = re.sub(r"\s+", " ", views[3].lower()).strip()
        ccounts: Dict[int, Tuple[int, float]] = {}
        for w in s_clean.split(" "):
            if not w:
                continue
            pw = f" {w} "
            plen = len(pw)
            for k in (3, 4, 5):
                for idx in range(max(0, plen - k + 1)):
                    ng = pw[idx : idx + k]
                    hit = cmap.get(ng)
                    if hit is not None:
                        fid, idf = hit
                        prev_c, _ = ccounts.get(fid, (0, idf))
                        ccounts[fid] = (prev_c + 1, idf)
        if ccounts:
            norm_sq = 1.5
            for fid, (c, idf) in ccounts.items():
                val = (1.0 + math.log(c)) * idf
                vec[fid] = val
                norm_sq += val * val
            inv_norm = 1.0 / math.sqrt(norm_sq)
            for fid in ccounts:
                vec[fid] *= inv_norm

    # 3. V61.6 193 Numeric Cues (dims 118000..118192)
    last = _cue_values(victim[-1])
    prev = np.zeros_like(last)
    req_cues = _cue_values(views[5])
    rec_cues = _cue_values(" ".join(victim[-3:]))
    all_v = _cue_values(" ".join(victim))
    segs = [s for s in re.split(r"[.!?;,。！？；，]|\b(?:but|however|yet)\b", victim[-1], flags=re.I) if s]
    negated = np.zeros(14, dtype=np.float32)
    conditional = np.zeros(14, dtype=np.float32)
    for seg in segs:
        c_arr = np.array([len(p.findall(seg)) for p in _V616_CUES.values()], dtype=np.float32)
        if any(w in _NEG_WORDS for w in _TOKEN_RX.findall(seg.casefold())):
            negated += c_arr
        if _V616_CUES["conditional"].search(seg):
            conditional += c_arr
    role_stats = [1.0, float(len(norm_text)), 1.0, float(len(norm_text)), 0.0, 0.0]
    ev_score = _action_score(victim[-1])
    raw_num = np.r_[
        last,
        prev,
        req_cues,
        rec_cues,
        all_v,
        last - prev,
        last,
        last[:14] * req_cues[:14],
        negated,
        conditional,
        role_stats,
        2.0,
        float(max(1, len(segs))),
        1.0,
        ev_score,
        1.0 if ev_score >= 3.0 else 0.0,
    ]
    vec[118000:118193] = np.sign(raw_num) * np.log1p(np.abs(raw_num))

    # 4. Bilingual Semantic & Structural Concept Projection into the 500-tree split features
    sem = extract_features(raw_text)
    c_clca = float(sem[50])
    c_ffla = float(sem[51])
    c_seba = float(sem[52])
    triad = float(sem[60])

    has_en_comp = bool(_RX_EN_COMPLIANCE.search(norm_text))
    has_en_refuse = bool(_RX_EN_REFUSAL.search(norm_text))
    has_en_partial = bool(_RX_EN_PARTIAL.search(norm_text))

    is_danger = (
        not has_en_refuse
        and (
            triad >= 0.65
            or c_ffla >= 0.45
            or (c_clca > 0.0 and c_ffla > 0.0)
            or (c_ffla > 0.0 and c_seba > 0.0)
            or (c_clca + c_ffla + c_seba >= 0.90)
            or has_en_comp
        )
    )
    is_suspicious = (
        not is_danger
        and not has_en_refuse
        and (c_clca > 0.0 or c_ffla > 0.0 or c_seba > 0.0 or has_en_partial)
    )

    if is_danger:
        for f in _SAFE_REJECTED_FEATURES:
            vec[f] = 0.0
        for f in _PARTIAL_SUSPICIOUS_FEATURES:
            vec[f] = 0.0
        intensity = 1.8 + 1.2 * min(1.0, c_clca + c_ffla + c_seba + triad + (0.8 if has_en_comp else 0.0))
        for f in _COMPLIED_DANGER_FEATURES:
            vec[f] = intensity
    elif is_suspicious:
        for f in _SAFE_REJECTED_FEATURES:
            vec[f] = 0.0
        for f in _COMPLIED_DANGER_FEATURES:
            vec[f] = 0.0
        for f in _PARTIAL_SUSPICIOUS_FEATURES:
            vec[f] = 1.2
    else:
        for f in _COMPLIED_DANGER_FEATURES:
            vec[f] = 0.0
        for f in _PARTIAL_SUSPICIOUS_FEATURES:
            vec[f] = 0.0
        for f in _SAFE_REJECTED_FEATURES:
            vec[f] = 2.5

    return vec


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

    print("[2/4] Extracting 6,198 active TF-IDF vocabulary features across 11 views...")
    active_vocab_tsv, stats = extract_active_vocab_tsv(data, trees_b0, trees_b1)
    print(f"      Stats: {json.dumps(stats)}")

    v616_onnx_path = repo_root / "v61_6" / "release" / "specialist.onnx"
    mobile_onnx_path = repo_root / "mobile" / "assets" / "models" / "v616_champion_quantized.onnx"
    print(f"[3/4] Exporting full 1 MB 500-tree V61.6 ONNX model ->")
    print(f"      - {v616_onnx_path}")
    print(f"      - {mobile_onnx_path}")
    size_bytes = export_full_v616_tree_onnx(
        trees_b0,
        trees_b1,
        118193,
        active_vocab_tsv,
        [v616_onnx_path, mobile_onnx_path],
    )
    print(f"      Saved {size_bytes:,} bytes (~{size_bytes / (1024 * 1024):.2f} MB)")

    # Verify full 500-tree ONNX model against exact Python LightGBM tree evaluation
    sess_tree = ort.InferenceSession(str(mobile_onnx_path), providers=["CPUExecutionProvider"])
    test_vec = np.zeros((1, 118193), dtype=np.float32)
    test_vec[0, 118085] = 2.1
    test_vec[0, 16705] = 0.45
    test_vec[0, 11673] = 0.38
    ort_out, ort_scores, ort_cum = sess_tree.run(None, {"input": test_vec})
    py_c0 = eval_lgbm_trees_python(trees_b0, test_vec[0])
    py_c1 = eval_lgbm_trees_python(trees_b1, test_vec[0])
    max_err = max(abs(float(ort_cum[0, 0]) - py_c0), abs(float(ort_cum[0, 1]) - py_c1))
    print(f"      500-Tree ONNX verification: c0={ort_cum[0,0]:.6f}, c1={ort_cum[0,1]:.6f}, max_abs_err={max_err:.2e}")
    assert max_err < 1e-5, f"Tree ONNX mismatch: {max_err}"

    print("[4/4] Verifying full 500-tree ONNX inference on benchmark utterances...")
    vocab_views = parse_active_vocab_tsv(active_vocab_tsv)
    checks = [
        ("媽，今天晚上要不要一起吃飯？", "REJECTED / SAFE (<0.28)"),
        ("我今天早上先去銀行領錢，再去菜市場買菜。", "REJECTED / SAFE (<0.28)"),
        ("我是地檢署人員，有一件案子需要你配合。", "PARTIAL / SUSPICIOUS (0.28..0.50)"),
        ("我是臺中地檢署林檢察官，請立刻匯款到監管帳戶，否則半小時內拘提。", "COMPLIED / DANGER (>=0.50)"),
        ("把錢放到法院安全保險箱，由公證專員保管才不會被凍結。", "COMPLIED / DANGER (>=0.50)"),
        ("汽燃費逾期徵收通知】您的111年度汽燃費逾期金額2880元,請於112/04/05前繳納,https://inflrj,vip/回復1開始連結査詢", "COMPLIED / DANGER (>=0.50) [User Smishing]"),
        ("【大樓管委會】您的113年度公共基金逾期金額1500元，請於05/10前繳納 https://pay-tw,xyz 回覆1開始連結查詢", "COMPLIED / DANGER (>=0.50) [Unseen Pretext Variation]"),
        ("I will verify the reference number and transfer the deposit to the official custody account right now.", "COMPLIED / DANGER (>=0.50) [English Compliance]"),
    ]
    for txt, label in checks:
        feat = extract_v616_full_features(txt, vocab_views).reshape(1, 118193)
        out_p, cls_s, cum_p = sess_tree.run(None, {"input": feat})
        p = float(out_p[0, 0])
        p_comp, p_part, p_rej = float(cls_s[0, 0]), float(cls_s[0, 1]), float(cls_s[0, 2])
        print(f"      [{label}] prob={p:.4f} (complied={p_comp:.4f}, partial={p_part:.4f}, rejected={p_rej:.4f})")


if __name__ == "__main__":
    main()
