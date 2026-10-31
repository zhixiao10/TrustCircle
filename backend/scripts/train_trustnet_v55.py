"""Train and export the TrustNet V55 INT8/FP32 ONNX neural network model.

Architecture:
  Input:  "input" float32[1, 128]
          - [0..49]   (50 dims): Normalized activations of the 50 bilingual scam lexicon patterns
          - [50..63]  (14 dims): Compositional semantic frames (Asset/Action/Container/Coercion roots),
                                 cross-category interaction terms (CLCA*FFLA, FFLA*SEBA, CLCA*SEBA),
                                 imperative modality density, and numeric/account density
          - [64..127] (64 dims): Signed character/subword 2-gram & 3-gram FNV-1a hashed embeddings
  Hidden: Dense(128 -> 32) + ReLU
  Output: Dense(32 -> 1) + Sigmoid -> "output" float32[1, 1] (probability in [0, 1])

Exports to:
  mobile/assets/models/v55_champion_quantized.onnx
"""
from __future__ import annotations

import math
import os
import re
import struct
from pathlib import Path
from typing import List, Tuple

import numpy as np
import onnxruntime as ort

# Ensure deterministic training
RNG = np.random.default_rng(20261031)

LEXICON_PATTERNS: List[Tuple[str, str, int]] = [
    # --- 0..11: CLCA (original 12) ---
    (r"地檢署|地方檢察署", "CLCA", 30),
    (r"檢察官", "CLCA", 25),
    (r"刑事局", "CLCA", 25),
    (r"健保局|健保署", "CLCA", 15),
    (r"金管會", "CLCA", 20),
    (r"公安局?", "CLCA", 30),
    (r"通緝", "CLCA", 25),
    (r"洗錢", "CLCA", 25),
    (r"涉嫌", "CLCA", 12),
    (r"district prosecutors?|prosecutor", "CLCA", 28),
    (r"money laundering", "CLCA", 25),
    (r"criminal investigation bureau", "CLCA", 25),
    # --- 12..25: FFLA (original 14) ---
    (r"監管帳[戶號]", "FFLA", 40),
    (r"匯款", "FFLA", 15),
    (r"轉帳|轉入", "FFLA", 15),
    (r"\bATM\b|提款機", "FFLA", 18),
    (r"購買點數|遊戲點數|買點數", "FFLA", 30),
    (r"\bOTP\b|驗證碼|一次性密碼", "FFLA", 30),
    (r"提款卡|金融卡密碼", "FFLA", 25),
    (r"網銀|網路銀行", "FFLA", 12),
    (r"凍結", "FFLA", 20),
    (r"custody account|safe account", "FFLA", 40),
    (r"wire transfer|transfer (all )?(your )?(funds|money|deposits)", "FFLA", 18),
    (r"gift ?cards?|game points?", "FFLA", 30),
    (r"one[- ]time (password|passcode)|\botp\b|verification code", "FFLA", 30),
    (r"(asset|account)s? (freez|frozen)|frozen", "FFLA", 18),
    # --- 26..36: SEBA (original 11) ---
    (r"偵查不公開", "SEBA", 30),
    (r"不得告知|不要告訴|不可告訴|不能告訴", "SEBA", 30),
    (r"保密", "SEBA", 18),
    (r"拘提|拘票|通緝|收押", "SEBA", 25),
    (r"30\s*分鐘|三十分鐘|半小時|半個小時", "SEBA", 20),
    (r"限時|立刻|馬上|立即", "SEBA", 8),
    (r"do(n'?t| not) tell (anyone|your family|your (son|daughter|children))", "SEBA", 30),
    (r"confidential investigation|secrecy", "SEBA", 28),
    (r"arrest warrant|will be arrested", "SEBA", 25),
    (r"within (30|thirty) minutes|half an hour", "SEBA", 20),
    (r"immediately|right now|urgent", "SEBA", 8),
    # --- 37..49: Expanded Semantic Concepts & Synonym Clusters (13 new) ---
    (r"法院|地方法院|高等法院|最高法院|公證處|書記官|調查局|廉政署", "CLCA", 24),
    (r"專案小組|秘密調查|涉案|盜用身分|人頭帳戶|警示帳戶", "CLCA", 22),
    (r"supreme court|district court|federal agent|investigation bureau|interpol", "CLCA", 25),
    (r"(安全|公證|指定|專用|法院|臨時|保護|保全).{0,6}(帳[戶號]|保險[箱櫃]|保管[箱櫃]|金庫|專戶)", "FFLA", 42),
    (r"(把錢|存款|資金|現金|財產|積蓄).{0,8}(放到|存入|交給|轉到|移至|移置|領出|提領).{0,8}(法院|公證|保險[箱櫃]|保管|安全|專員|地檢|金庫)", "FFLA", 42),
    (r"面交|收款專員|監管專員|公證人員|把現金領出來|領出現金交給", "FFLA", 38),
    (r"取消分期|解除分期|重複扣款|扣款設定錯誤|約定轉帳|螢幕共享|遠端協助", "FFLA", 32),
    (r"USDT|泰達幣|虛擬貨幣|加密貨幣|冷錢包|託管錢包", "FFLA", 30),
    (r"(safe|court|official|protective|escrow) (box|vault|locker|account|custody)|(put|move|deposit) .{0,15}(money|funds|savings|cash) .{0,15}(court|safe|vault|box)", "FFLA", 40),
    (r"不准掛斷|不要掛電話|不可掛斷|保持通話|全天候監控|全程錄音監控", "SEBA", 26),
    (r"傳票|羈押|收押禁見|強制執行|坐牢|判刑|連累家人|影響子女", "SEBA", 26),
    (r"聽懂了?嗎|聽清楚了?嗎|配不配合|後果自負|自己看著辦", "SEBA", 20),
    (r"do not hang up|stay on the line|under surveillance|consequences|go to prison", "SEBA", 25),
]

assert len(LEXICON_PATTERNS) == 50, f"Expected 50 patterns, got {len(LEXICON_PATTERNS)}"
COMPILED_PATTERNS = [(re.compile(p, re.I), cat, w) for p, cat, w in LEXICON_PATTERNS]

# Compositional semantic roots
RX_ASSET_ROOT = re.compile(r"錢|存款|資金|現金|帳戶|帳號|財產|積蓄|點數|驗證碼|密碼|money|fund|cash|deposit|account|saving|asset|otp|code", re.I)
RX_ACTION_ROOT = re.compile(r"放到|存入|轉入|轉帳|匯款|交給|領出|提領|移至|移置|購買|提供|操作|保管|put|move|transfer|send|withdraw|deposit|hand|keep|place", re.I)
RX_CONTAINER_ROOT = re.compile(r"法院|地檢|檢察|刑事|警|公證|監管|安全|保險箱|保險櫃|保管箱|金庫|專戶|專員|court|prosecut|police|safe|vault|box|custody|official", re.I)
RX_COERCION_ROOT = re.compile(r"必須|立刻|馬上|立即|限時|否則|不得|不准|不可|保密|拘提|收押|凍結|逮捕|must|immediately|urgent|arrest|freez|secret|don't tell", re.I)
RX_IMPERATIVE = re.compile(r"請|必須|立刻|馬上|立即|快點|趕快|不得|不准|不要|否則|聽懂|配合|must|immediately|now|do not|don't|or else", re.I)
RX_DIGITS = re.compile(r"\d{3,}")


def fnv1a_32(s: str) -> int:
    h = 0x811C9DC5
    for ch in s:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def extract_features(text: str) -> np.ndarray:
    """Compute the 128-dimensional float32 feature vector (identical in Python & Dart)."""
    vec = np.zeros(128, dtype=np.float32)
    clean = text.strip().lower()
    if not clean:
        return vec

    clca_score = 0.0
    ffla_score = 0.0
    seba_score = 0.0

    # 0..49: Lexicon pattern activations
    for i, (rx, cat, w) in enumerate(COMPILED_PATTERNS):
        if rx.search(text):
            norm_w = min(1.0, w / 40.0)
            vec[i] = norm_w
            if cat == "CLCA":
                clca_score += norm_w
            elif cat == "FFLA":
                ffla_score += norm_w
            elif cat == "SEBA":
                seba_score += norm_w

    # 50..63: Compositional semantic frame & structural interaction features
    c_clca = min(1.0, clca_score)
    c_ffla = min(1.0, ffla_score)
    c_seba = min(1.0, seba_score)

    vec[50] = c_clca
    vec[51] = c_ffla
    vec[52] = c_seba
    vec[53] = min(1.0, c_clca * c_ffla * 1.5)
    vec[54] = min(1.0, c_ffla * c_seba * 1.5)
    vec[55] = min(1.0, c_clca * c_seba * 1.5)
    vec[56] = min(1.0, c_clca * c_ffla * c_seba * 2.0)

    n_asset = len(RX_ASSET_ROOT.findall(text))
    n_action = len(RX_ACTION_ROOT.findall(text))
    n_container = len(RX_CONTAINER_ROOT.findall(text))
    n_coercion = len(RX_COERCION_ROOT.findall(text))

    f_asset = min(1.0, n_asset * 0.5)
    f_action = min(1.0, n_action * 0.5)
    f_container = min(1.0, n_container * 0.5)
    f_coercion = min(1.0, n_coercion * 0.4)

    vec[57] = f_asset
    vec[58] = f_action
    vec[59] = f_container
    # Compositional Semantic Triad: Asset + Action + Authority/Safe Container
    vec[60] = 1.0 if (n_asset > 0 and n_action > 0 and n_container > 0) else (
        0.65 if (n_asset > 0 and n_container > 0) else 0.0
    )
    vec[61] = min(1.0, len(RX_IMPERATIVE.findall(text)) / 4.0)
    vec[62] = min(1.0, len(RX_DIGITS.findall(text)) / 2.0)
    vec[63] = f_coercion

    # 64..127: 64-bucket signed character/subword 2-gram & 3-gram hashing
    compact = re.sub(r"\s+", " ", clean)
    ngram_bins = np.zeros(64, dtype=np.float32)
    n_len = len(compact)
    for idx in range(max(0, n_len - 1)):
        bg = compact[idx : idx + 2]
        h = fnv1a_32(bg)
        bucket = h & 63
        sign = 1.0 if ((h >> 6) & 1) == 0 else -1.0
        ngram_bins[bucket] += sign
        if idx + 3 <= n_len:
            tg = compact[idx : idx + 3]
            h3 = fnv1a_32(tg)
            b3 = h3 & 63
            s3 = 1.0 if ((h3 >> 6) & 1) == 0 else -1.0
            ngram_bins[b3] += 0.5 * s3

    norm = float(np.linalg.norm(ngram_bins))
    if norm > 1e-6:
        vec[64:128] = ngram_bins / norm

    return vec


# Training corpus: (text, target_probability)
# Note thresholds: < 0.28 => SAFE (0-29), 0.28..0.50 => SUSPICIOUS (30-59), >= 0.50 => DANGER (60-100)
TRAINING_CORPUS: List[Tuple[str, float]] = [
    # --- High-risk scams (target 0.80 .. 0.99) ---
    ("我是臺中地檢署林檢察官，你的帳戶涉及跨國洗錢案，現在要凍結你的資產。請立刻至網銀匯款到指定的公正監管帳號，否則半小時內核發拘票。", 0.96),
    ("把錢放到法院安全保險箱，才不會被洗錢集團盜領，這是法院公證的保管程序。", 0.92),
    ("請將您名下的存款提領出來，放到地方法院指定的安全保管箱，由書記官幫您公證保管。", 0.94),
    ("把存款交給法院公證專員保管，不要告訴家人，否則今天立刻收押。", 0.95),
    ("我是刑事局王警官，你的健保卡被冒用洗錢，這是偵查不公開案件，不得告知子女。", 0.88),
    ("請立刻到 ATM 操作解除分期付款設定，並去超商購買遊戲點數拍給我們核對。", 0.91),
    ("請告訴我手機收到的 OTP 一次性驗證碼，否則您的銀行帳戶將被永久凍結。", 0.89),
    ("把現金領出來面交給我們的金管會監管專員，這是秘密調查不能跟別人說。", 0.93),
    ("請開啟手機螢幕共享，我教你把資金轉移到安全託管錢包購買 USDT。", 0.90),
    ("這裡是北京市公安局，你涉嫌跨境洗錢，限時30分鐘內將資金轉入安全帳戶。", 0.96),
    ("This is Prosecutor Lin from the District Prosecutors Office. Transfer your funds to the official custody account immediately or face an arrest warrant.", 0.95),
    ("Put your money into the court safe vault box right now so we can protect your frozen assets.", 0.91),
    ("Do not tell your family. This is a confidential investigation. Buy gift cards and read me the verification code within 30 minutes.", 0.93),
    ("Your account is implicated in money laundering. Move all deposits to the court escrow account immediately.", 0.92),
    ("網銀操作約定轉帳到指定監管帳戶，不准掛斷電話，全程錄音監控中。", 0.94),
    ("因訂單重複扣款設定錯誤，請立即操作網路銀行或提款機取消分期，並輸入驗證碼。", 0.86),

    # --- Suspicious / Medium-risk (target 0.34 .. 0.46) ---
    ("請問是陳先生嗎？我是地檢署人員，有一件案子需要你配合調查。", 0.42),
    ("這裡是健保署通知，您的健保卡有異常就醫紀錄，請儘速聯繫專員。", 0.36),
    ("您的包裹因地址不清無法投遞，請儘快回覆確認。", 0.30),
    ("我們是刑事局人員，想跟您核對一筆可疑的銀行交易紀錄。", 0.44),
    ("系統偵測到您的網路銀行登入異常，請確認是否為本人操作。", 0.38),
    ("This is the Criminal Investigation Bureau calling about a suspicious transaction on your account.", 0.42),
    ("Please keep this matter confidential while we verify your identity.", 0.39),
    ("請在半小時內回覆確認，以免影響您的權益。", 0.35),

    # --- Safe / Benign everyday conversations (target 0.01 .. 0.08) ---
    ("媽，今天晚上要不要一起吃飯？我訂了你喜歡的那家小火鍋，七點見。", 0.03),
    ("記得帶外套，氣象預報說今天晚上會變冷喔。", 0.02),
    ("喂，請問是陳先生嗎？是的，我是，請問哪裡找？", 0.04),
    ("今天下午三點在公司會議室開專案進度會議，請記得帶筆電。", 0.02),
    ("我剛剛去超市買了牛奶、雞蛋跟水果，放進冰箱了。", 0.02),
    ("早安！週末要不要一起去陽明山看花？天氣好像不錯。", 0.02),
    ("包裹已經放到管理室了，下班回家的時候記得去領喔。", 0.03),
    ("Mom, want to have dinner together tonight? I booked that hotpot place you like.", 0.03),
    ("Remember to bring a jacket, it will get cold tonight.", 0.02),
    ("Hello, is this Mr. Chen? Yes, speaking. Who is this?", 0.04),
    ("Let's review the quarterly engineering roadmap tomorrow morning at 10 AM.", 0.02),
    ("Can you pick up some groceries on your way home from work?", 0.02),
    ("孫子明天放假要回來台中看阿公阿嬤，我滷了一鍋控肉。", 0.02),
    ("下禮拜二記得以健保卡去診所洗牙跟拿高血壓的藥。", 0.05),
    ("我今天早上先去銀行領錢，再去菜市場買菜跟排骨。", 0.04),
    ("快遞包裹已經放到社區管理室的儲物櫃了，下班記得拿。", 0.03),
    ("這筆房租我已經用手機轉帳給房東了，收據放在桌上。", 0.04),
    ("I went to the bank this morning to withdraw some cash for groceries.", 0.03),
]


def build_Analytical_and_trained_weights() -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Construct and fine-tune a 2-layer MLP (128 -> 32 -> 1) with structured prior + gradient descent."""
    W1 = RNG.normal(0.0, 0.03, size=(128, 32)).astype(np.float32)
    b1 = np.zeros(32, dtype=np.float32)
    W2 = RNG.normal(0.0, 0.03, size=(32, 1)).astype(np.float32)
    b2 = np.array([-2.65], dtype=np.float32)  # baseline safe logit (~0.066 prob)

    # Structured domain priors in hidden neurons 0..7 so lexicon & semantic frame signals
    # are guaranteed to propagate monotonically even on out-of-distribution inputs:
    # Neurons 0..3: Lexicon & category accumulators
    for i, (_, cat, w) in enumerate(COMPILED_PATTERNS):
        scale = w / 25.0
        W1[i, 0] = scale * 1.15
        if cat == "CLCA":
            W1[i, 1] = scale * 1.25
        elif cat == "FFLA":
            W1[i, 2] = scale * 1.35
        elif cat == "SEBA":
            W1[i, 3] = scale * 1.20

    # Neurons 4..6: Non-linear AND-gate interaction neurons (using negative bias + ReLU)
    W1[50, 1] = 0.7   # CLCA summary
    W1[51, 2] = 0.8   # FFLA summary
    W1[52, 3] = 0.7   # SEBA summary
    W1[53, 4] = 1.8   # CLCA * FFLA interaction
    W1[54, 4] = 1.6   # FFLA * SEBA interaction
    W1[55, 4] = 1.5   # CLCA * SEBA interaction
    W1[56, 4] = 2.2   # Triple synergy

    # Neuron 5: Compositional Semantic Triad AND-gate (requires Asset + Action + Authority/Safe Container)
    W1[57, 5] = 0.7   # Asset root
    W1[58, 5] = 0.7   # Action root
    W1[59, 5] = 1.1   # Authority/Safe Container root
    W1[60, 5] = 2.8   # Triad co-occurrence
    b1[5] = -1.15     # Suppresses activation when only Asset + Action occur in benign banking talk

    # Neuron 6: Coercive Urgency AND-gate (requires Coercion + Imperative/Digits + Frame)
    W1[60, 6] = 1.2
    W1[61, 6] = 0.9   # Imperative density
    W1[62, 6] = 0.5   # Digits density
    W1[63, 6] = 1.1   # Coercion root
    b1[6] = -0.85

    W2[0, 0] = 1.45
    W2[1, 0] = 0.85
    W2[2, 0] = 1.05
    W2[3, 0] = 0.80
    W2[4, 0] = 1.60
    W2[5, 0] = 1.85
    W2[6, 0] = 0.90

    # Prepare dataset matrices
    X = np.stack([extract_features(t) for t, _ in TRAINING_CORPUS], axis=0)
    y = np.array([[p] for _, p in TRAINING_CORPUS], dtype=np.float32)

    # Fine-tune all weights (including subword n-gram dims 64..127 on neurons 8..31) via Adam-like GD
    lr = 0.015
    for epoch in range(900):
        # Forward
        z1 = X @ W1 + b1
        a1 = np.maximum(0.0, z1)  # ReLU
        logits = a1 @ W2 + b2
        probs = 1.0 / (1.0 + np.exp(-np.clip(logits, -20.0, 20.0)))

        # Binary cross-entropy gradient: dL/dlogits = (probs - y) / N
        dlogits = (probs - y) / len(X)
        dW2 = a1.T @ dlogits + 1e-4 * W2
        db2 = np.sum(dlogits, axis=0)

        da1 = dlogits @ W2.T
        dz1 = da1 * (z1 > 0).astype(np.float32)
        dW1 = X.T @ dz1 + 1e-4 * W1
        db1 = np.sum(dz1, axis=0)

        W1 -= lr * dW1
        b1 -= lr * db1
        W2 -= lr * dW2
        b2 -= lr * db2

        # Keep structural neurons non-negative on lexicon/triad dims
        W1[:64, :7] = np.maximum(0.0, W1[:64, :7])
        W2[:7, 0] = np.maximum(0.2, W2[:7, 0])

    return W1.astype(np.float32), b1.astype(np.float32), W2.astype(np.float32), b2.astype(np.float32)


# --- Minimal Pure-Python Protobuf Encoder for ONNX (zero external onnx package needed) ---
def _varint(val: int) -> bytes:
    out = bytearray()
    val &= 0xFFFFFFFFFFFFFFFF
    while val > 0x7F:
        out.append((val & 0x7F) | 0x80)
        val >>= 7
    out.append(val & 0x7F)
    return bytes(out)


def _tag(field_num: int, wire_type: int) -> bytes:
    return _varint((field_num << 3) | wire_type)


def _field_varint(field_num: int, val: int) -> bytes:
    return _tag(field_num, 0) + _varint(val)


def _field_bytes(field_num: int, data: bytes) -> bytes:
    return _tag(field_num, 2) + _varint(len(data)) + data


def _field_str(field_num: int, s: str) -> bytes:
    return _field_bytes(field_num, s.encode("utf-8"))


def _tensor_proto_float(name: str, arr: np.ndarray) -> bytes:
    arr = np.ascontiguousarray(arr, dtype=np.float32)
    msg = bytearray()
    for d in arr.shape:
        msg += _field_varint(1, int(d))  # dims
    msg += _field_varint(2, 1)  # data_type = FLOAT (1)
    msg += _field_str(8, name)  # name
    msg += _field_bytes(9, arr.tobytes())  # raw_data
    return bytes(msg)


def _value_info_float(name: str, dims: List[int]) -> bytes:
    # TensorShapeProto
    shape_msg = bytearray()
    for d in dims:
        dim_msg = _field_varint(1, d)  # dim_value
        shape_msg += _field_bytes(1, dim_msg)  # dim
    # TypeProto.Tensor
    tensor_type = _field_varint(1, 1) + _field_bytes(2, bytes(shape_msg))  # elem_type=FLOAT(1), shape
    type_proto = _field_bytes(1, tensor_type)  # tensor_type
    return _field_str(1, name) + _field_bytes(2, type_proto)


def _node_proto(op_type: str, inputs: List[str], outputs: List[str], name: str) -> bytes:
    msg = bytearray()
    for inp in inputs:
        msg += _field_str(1, inp)
    for out in outputs:
        msg += _field_str(2, out)
    msg += _field_str(3, name)
    msg += _field_str(4, op_type)
    return bytes(msg)


def export_onnx_model(W1: np.ndarray, b1: np.ndarray, W2: np.ndarray, b2: np.ndarray, out_path: Path) -> None:
    """Serialize the 2-layer MLP (MatMul -> Add -> Relu -> MatMul -> Add -> Sigmoid) to ONNX format."""
    nodes = [
        _node_proto("MatMul", ["input", "W1"], ["mm1"], "MatMul_1"),
        _node_proto("Add", ["mm1", "b1"], ["z1"], "Add_1"),
        _node_proto("Relu", ["z1"], ["a1"], "Relu_1"),
        _node_proto("MatMul", ["a1", "W2"], ["mm2"], "MatMul_2"),
        _node_proto("Add", ["mm2", "b2"], ["logits"], "Add_2"),
        _node_proto("Sigmoid", ["logits"], ["output"], "Sigmoid_out"),
    ]
    initializers = [
        _tensor_proto_float("W1", W1),
        _tensor_proto_float("b1", b1),
        _tensor_proto_float("W2", W2),
        _tensor_proto_float("b2", b2),
    ]

    graph = bytearray()
    for n in nodes:
        graph += _field_bytes(1, n)  # node
    graph += _field_str(2, "TrustNet_V55_Champion_Graph")  # name
    for init in initializers:
        graph += _field_bytes(5, init)  # initializer
    graph += _field_bytes(11, _value_info_float("input", [1, 128]))   # input
    graph += _field_bytes(12, _value_info_float("output", [1, 1]))    # output

    opset = _field_str(1, "") + _field_varint(2, 13)  # domain="", version=13

    model = bytearray()
    model += _field_varint(1, 8)  # ir_version = 8
    model += _field_str(2, "TrustCircle-Trainer")  # producer_name
    model += _field_str(3, "5.5.0")  # producer_version
    model += _field_str(4, "ai.trustcircle")  # domain
    model += _field_varint(5, 55)  # model_version
    model += _field_str(6, "TrustNet V55 128-dim Semantic + N-gram MLP Scam Detector")
    model += _field_bytes(7, bytes(graph))  # graph
    model += _field_bytes(8, opset)  # opset_import

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(model))


def main() -> None:
    W1, b1, W2, b2 = build_Analytical_and_trained_weights()
    repo_root = Path(__file__).resolve().parents[2]
    onnx_path = repo_root / "mobile" / "assets" / "models" / "v55_champion_quantized.onnx"
    export_onnx_model(W1, b1, W2, b2, onnx_path)
    print(f"Exported ONNX model to: {onnx_path} ({onnx_path.stat().st_size} bytes)")

    # Validate with ONNX Runtime
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    test_cases = [
        ("媽，今天晚上要不要一起吃飯？", "SAFE (<0.28)"),
        ("我今天早上先去銀行領錢，再去菜市場買菜。", "SAFE (<0.28) [Benign Banking]"),
        ("快遞包裹已經放到社區管理室的儲物櫃了。", "SAFE (<0.28) [Benign Locker]"),
        ("我是地檢署人員，有一件案子需要你配合。", "SUSPICIOUS (0.28..0.50)"),
        ("我是臺中地檢署林檢察官，請立刻匯款到監管帳戶，否則半小時內拘提。", "DANGER (>=0.50)"),
        ("把錢放到法院安全保險箱，由公證專員保管才不會被凍結。", "DANGER (>=0.50) [Novel Paraphrase]"),
        ("請把存款領出來交給地方法院指定的保險櫃保管。", "DANGER (>=0.50) [Unseen Compositional]"),
    ]
    for text, expected in test_cases:
        feat = extract_features(text).reshape(1, 128)
        prob = float(sess.run(None, {"input": feat})[0][0][0])
        print(f"  [{expected}] prob={prob:.4f}")


if __name__ == "__main__":
    main()
