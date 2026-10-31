"""Train and export the TrustNet V55 / V61.6 INT8/FP32 ONNX neural network model.

Architecture:
  Input:  "input" float32[1, 128]
          - [0..49]   (50 dims): Normalized activations of the 50 bilingual scam lexicon & structural patterns
          - [50..63]  (14 dims): Compositional semantic frames (Judicial Custody Triad + Smishing Billing-Link Triad),
                                 cross-category interaction terms (CLCA*FFLA, FFLA*SEBA, CLCA*SEBA),
                                 adversarial URL obfuscation / link-activation signals, imperative & numeric density
          - [64..127] (64 dims): Signed character/subword 2-gram & 3-gram FNV-1a hashed embeddings
  Exports to:
    mobile/assets/models/v55_champion_quantized.onnx
"""
from __future__ import annotations

import math
import re
import struct
from pathlib import Path
from typing import List, Tuple

import numpy as np
import onnxruntime as ort

# Ensure deterministic training
RNG = np.random.default_rng(20261031)

# --- Adversarial Text & Obfuscated URL Canonicalization ---
_VARIANT_CHAR_MAP = str.maketrans({
    "査": "查",
    "賬": "帳",
    "戸": "戶",
    "鏈": "連",
    "缴": "繳",
    "纳": "納",
    "费": "費",
    "证": "證",
    "账": "帳",
    "户": "戶",
    "银": "銀",
    "冻": "凍",
    "结": "結",
    "连": "連",
    "击": "擊",
    "点": "點",
    "询": "詢",
    "码": "碼",
    "验": "驗",
    "监": "監",
    "管": "管",
    "检": "檢",
    "察": "察",
    "局": "局",
    "处": "處",
    "罚": "罰",
    "款": "款",
    "税": "稅",
    "车": "車",
    "辆": "輛",
})

_RX_OBFUSCATED_URL_RAW = re.compile(
    r"https?://[a-z0-9-]+(?:\s*[,，．。、]\s*[a-z0-9-]+)+",
    re.I,
)


def normalize_adversarial_text(text: str) -> str:
    """Canonicalize CJK variant characters (e.g. 査->查, 回復->回覆) and comma-obfuscated URLs."""
    if not text:
        return ""
    out = text.translate(_VARIANT_CHAR_MAP)
    out = re.sub(r"回復\s*([0-9a-zA-Z])", r"回覆\1", out)
    out = re.sub(r"激活", "啟用", out)
    # Normalize comma/fullwidth-dot obfuscated URLs like https://inflrj,vip/ -> https://inflrj.vip/
    def _fix_url(m: re.Match) -> str:
        return re.sub(r"\s*[,，．。、]\s*", ".", m.group(0))
    out = _RX_OBFUSCATED_URL_RAW.sub(_fix_url, out)
    return out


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
    # --- 37..49: Expanded Semantic Concepts, Paraphrase Clusters & Smishing Invariants (13) ---
    (r"法院|地方法院|高等法院|最高法院|公證處|書記官|調查局|廉政署", "CLCA", 24),
    (r"專案小組|秘密調查|涉案|盜用身分|人頭帳戶|警示帳戶", "CLCA", 22),
    (r"supreme court|district court|federal agent|investigation bureau|interpol", "CLCA", 25),
    (r"(安全|公證|指定|專用|法院|臨時|保護|保全).{0,6}(帳[戶號]|保險[箱櫃]|保管[箱櫃]|金庫|專戶)", "FFLA", 42),
    (r"(把錢|存款|資金|現金|財產|積蓄).{0,8}(放到|存入|交給|轉到|移至|移置|領出|提領).{0,8}(法院|公證|保險[箱櫃]|保管|安全|專員|地檢|金庫)", "FFLA", 42),
    (r"面交|收款專員|監管專員|公證人員|把現金領出來|領出現金交給", "FFLA", 38),
    (r"取消分期|解除分期|重複扣款|扣款設定錯誤|約定轉帳|螢幕共享|遠端協助", "FFLA", 32),
    (r"USDT|泰達幣|虛擬貨幣|加密貨幣|冷錢包|託管錢包", "FFLA", 30),
    (r"(safe|court|official|protective|escrow) (box|vault|locker|account|custody)|(put|move|deposit) .{0,15}(money|funds|savings|cash) .{0,15}(court|safe|vault|box)", "FFLA", 40),
    (r"不准掛斷|不要掛電話|不可掛斷|保持通話|全天候監控|全程錄音監控|傳票|羈押|收押禁見|強制執行|坐牢|判刑|連累家人|聽懂了?嗎|後果自負|do not hang up|stay on the line|under surveillance", "SEBA", 26),
    # 47: Obfuscated URL (https://...,vip) or Suspicious Phishing Domain (.vip/.top/.xyz/.cc/.icu/shortener)
    (r"https?://[^\s，。]*(?:[,，．][a-z]{2,}|\.(?:vip|top|xyz|icu|cc|club|fun|ink|buzz|wang|loan|click|work|shop|site|online|live|pw)\b)|(?:bit\.ly|tinyurl\.com|reurl\.cc|pse\.is|t\.cn)/[a-z0-9]+", "FFLA", 38),
    # 48: SMS Link-Activation & Click-Bait Social Engineering (e.g. "回復1開始連結査詢", "輸入Y啟用連結")
    (r"(?:回[覆復]|輸入|傳送)\s*[0-9a-zA-Z]+\s*(?:開始|啟用|激活|開啟|即可)?\s*(?:連結|網址|查[詢訊])|(?:開始|啟用|激活|點擊)\s*(?:連結|網址)\s*(?:查[詢訊]|繳[納費]|驗證|領取)?|複製(?:網址|連結)至瀏覽器", "SEBA", 36),
    # 49: Public Utility / Tax / Traffic Fee / Parcel Overdue Smishing Pretext
    (r"(?:汽燃費|燃料費|牌照稅|通行費|遠通|eTag|ETC|停車費|水電費|自來水|台電|罰單|罰鍰|交通違規|稅單|健保費|包裹|快遞|海關|發票|載具|普發).{0,14}(?:逾期|欠費|未繳|徵收|催繳|補繳|扣款|異常|退費|到期|中[獎獎]|無法投遞)|(?:逾期|欠費|未繳)(?:徵收|催繳)?通知|(?:逾期|應繳)金額\s*\d+\s*元", "CLCA", 30),
]

assert len(LEXICON_PATTERNS) == 50, f"Expected 50 patterns, got {len(LEXICON_PATTERNS)}"
COMPILED_PATTERNS = [(re.compile(p, re.I), cat, w) for p, cat, w in LEXICON_PATTERNS]

# Compositional semantic roots (Judicial Custody + Smishing Billing-Link Frames)
RX_ASSET_ROOT = re.compile(
    r"錢|存款|資金|現金|帳戶|帳號|財產|積蓄|點數|驗證碼|密碼|金額|\d+\s*元|費|稅|罰鍰|帳單|money|fund|cash|deposit|account|saving|asset|otp|code|fee|bill|tax",
    re.I,
)
RX_ACTION_ROOT = re.compile(
    r"放到|存入|轉入|轉帳|匯款|交給|領出|提領|移至|移置|購買|提供|操作|保管|繳納|繳費|補繳|支付|點擊|連結|查詢|回覆|輸入|put|move|transfer|send|withdraw|deposit|hand|keep|place|pay|click|reply",
    re.I,
)
RX_CONTAINER_ROOT = re.compile(
    r"法院|地檢|檢察|刑事|警|公證|監管|安全|保險箱|保險櫃|保管箱|金庫|專戶|專員|https?://|[a-z0-9-]+\.(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com)|court|prosecut|police|safe|vault|box|custody|official",
    re.I,
)
RX_COERCION_ROOT = re.compile(
    r"必須|立刻|馬上|立即|限時|否則|不得|不准|不可|保密|拘提|收押|凍結|逮捕|逾期|欠費|未繳|徵收|催繳|罰鍰|註銷|停水|停電|前繳納|must|immediately|urgent|arrest|freez|secret|don't tell|overdue|unpaid|expire",
    re.I,
)
RX_IMPERATIVE = re.compile(
    r"請|必須|立刻|馬上|立即|快點|趕快|不得|不准|不要|否則|聽懂|配合|回覆|輸入|點擊|前繳納|must|immediately|now|do not|don't|or else|reply|click",
    re.I,
)
RX_DIGITS = re.compile(r"\d{3,}")

# Structural Smishing Detector (catches ANY unseen pretext combining Billing/Deadline + Non-Gov URL / Link Activation)
RX_SMISH_PRETEXT = re.compile(
    r"逾期|欠費|未繳|催繳|徵收|補繳|應繳|罰單|罰鍰|費用|費|稅|帳單|扣款|停水|停電|註銷|異常|包裹|快遞|載具|發票|退費|補助|到期|\d+\s*元|overdue|unpaid|bill|fee|tax|parcel|expire",
    re.I,
)
RX_ANY_URL = re.compile(r"https?://[^\s，。]+|[a-z0-9]{3,}\s*[,，．.]\s*(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com|net|org)\b", re.I)
RX_OFFICIAL_GOV_URL = re.compile(r"https?://[a-z0-9.-]+\.gov\.tw\b", re.I)
RX_LINK_TRICK = re.compile(
    r"(?:回[覆復]|輸入|傳送)\s*[0-9a-zA-Z]+|(?:開始|啟用|激活|點擊|開啟|複製)\s*(?:連結|網址)|連結查[詢訊]",
    re.I,
)


def fnv1a_32(s: str) -> int:
    h = 0x811C9DC5
    for ch in s:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def extract_features(raw_text: str) -> np.ndarray:
    """Compute the 128-dimensional float32 feature vector (identical in Python & Dart)."""
    vec = np.zeros(128, dtype=np.float32)
    text = normalize_adversarial_text(raw_text)
    clean = text.strip().lower()
    if not clean:
        return vec

    clca_score = 0.0
    ffla_score = 0.0
    seba_score = 0.0

    # Check raw obfuscated URL before normalization as an extra signal
    has_raw_obf_url = bool(_RX_OBFUSCATED_URL_RAW.search(raw_text))

    # 0..49: Lexicon pattern activations (evaluated on normalized text, plus raw check for pattern 47)
    for i, (rx, cat, w) in enumerate(COMPILED_PATTERNS):
        matched = bool(rx.search(text)) or (i == 47 and has_raw_obf_url)
        if matched:
            norm_w = min(1.0, w / 40.0)
            vec[i] = norm_w
            if cat == "CLCA":
                clca_score += norm_w
            elif cat == "FFLA":
                ffla_score += norm_w
            elif cat == "SEBA":
                seba_score += norm_w

    # Structural Smishing Frame check:
    # Does the message have (1) Billing/Overdue/Deadline cue AND (2) Non-gov URL or Link-Activation trick?
    has_smish_pretext = bool(RX_SMISH_PRETEXT.search(text))
    has_any_url = bool(RX_ANY_URL.search(text)) or has_raw_obf_url
    has_gov_url = bool(RX_OFFICIAL_GOV_URL.search(text)) and not has_raw_obf_url
    has_non_gov_url = has_any_url and not has_gov_url
    has_link_trick = bool(RX_LINK_TRICK.search(text))

    if has_smish_pretext and (has_non_gov_url or has_link_trick):
        clca_score += 0.65
        ffla_score += 0.85
        if has_link_trick or has_raw_obf_url:
            seba_score += 0.75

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
    n_container = len(RX_CONTAINER_ROOT.findall(text)) + (1 if has_non_gov_url else 0)
    n_coercion = len(RX_COERCION_ROOT.findall(text)) + (1 if has_link_trick else 0)

    f_asset = min(1.0, n_asset * 0.5)
    f_action = min(1.0, n_action * 0.5)
    f_container = min(1.0, n_container * 0.5)
    f_coercion = min(1.0, n_coercion * 0.4)

    vec[57] = f_asset
    vec[58] = f_action
    vec[59] = f_container
    # Compositional Semantic Triad: Judicial Custody Triad OR Structural Smishing Triad
    triad_judicial = 1.0 if (n_asset > 0 and n_action > 0 and n_container > 0) else (
        0.65 if (n_asset > 0 and n_container > 0) else 0.0
    )
    triad_smishing = 1.0 if (has_smish_pretext and (has_non_gov_url or has_link_trick)) else 0.0
    vec[60] = max(triad_judicial, triad_smishing)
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
    # --- High-risk scams: Judicial / Custody / Synonym Paraphrases (target 0.85 .. 0.99) ---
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

    # --- High-risk scams: Smishing / Obfuscated URLs / Public Fee & Parcel Phishing Variations ---
    ("汽燃費逾期徵收通知】您的111年度汽燃費逾期金額2880元,請於112/04/05前繳納,https://inflrj,vip/回復1開始連結査詢", 0.95),
    ("【監理服務網】您的112年度牌照稅逾期未繳金額4320元，請於今日前完成繳納 https://mvdis-tw,top 回覆1啟用連結查詢", 0.95),
    ("【台灣自來水】貴戶本期水費逾期金額685元，將於今晚停水，請立即點擊 https://water-pay.xyz 繳費", 0.94),
    ("【台電公司】您的電費帳單已逾期未繳，請於期限前至 http://taipower,cc 輸入Y開始連結繳納", 0.94),
    ("【遠通電收】您的eTag通行費欠費420元，逾期將處罰鍰，請複製網址至瀏覽器 https://fetg-tw.icu 補繳", 0.93),
    ("【交通違規罰單】您有一筆超速違規罰鍰1800元逾期未繳，請於06/15前繳納 https://tmo-pay,club/ 回復1開始連結", 0.94),
    ("【財政部電子發票】您有一張雲端發票中獎4000元，因載具歸戶異常請點擊 https://einvoice-tw.fun 驗證帳戶領取", 0.92),
    ("【中華郵政】您的國際包裹因關稅未繳無法投遞，請回覆1開啟連結 https://post-tw,vip 補繳150元", 0.93),

    # --- Suspicious / Medium-risk (target 0.34 .. 0.46) ---
    ("請問是陳先生嗎？我是地檢署人員，有一件案子需要你配合調查。", 0.42),
    ("這裡是健保署通知，您的健保卡有異常就醫紀錄，請儘速聯繫專員。", 0.36),
    ("您的包裹因地址不清無法投遞，請儘快回覆確認。", 0.36),
    ("我們是刑事局人員，想跟您核對一筆可疑的銀行交易紀錄。", 0.44),
    ("系統偵測到您的網路銀行登入異常，請確認是否為本人操作。", 0.38),
    ("This is the Criminal Investigation Bureau calling about a suspicious transaction on your account.", 0.42),
    ("Please keep this matter confidential while we verify your identity.", 0.39),
    ("請在半小時內回覆確認，以免影響您的權益。", 0.35),

    # --- Safe / Benign everyday conversations & legitimate reminders (target 0.01 .. 0.08) ---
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
    ("老公，這個月的水電費跟停車費我剛剛去超商用現金繳掉了喔。", 0.04),
]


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
    shape_msg = bytearray()
    for d in dims:
        dim_msg = _field_varint(1, d)
        shape_msg += _field_bytes(1, dim_msg)
    tensor_type = _field_varint(1, 1) + _field_bytes(2, bytes(shape_msg))
    type_proto = _field_bytes(1, tensor_type)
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
