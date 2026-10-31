"""Fast-path scam risk engine (V61.6 -> v55_champion_quantized.onnx + Compositional Semantic & Smishing Analyzer).

Combines:
1. Adversarial Text & Obfuscated URL Canonicalization (normalizing variant CJK chars like `査->查`, `回復1->回覆1`,
   and comma-obfuscated URLs like `https://inflrj,vip/` -> `https://inflrj.vip/`)
2. 50 bilingual scam lexicon, paraphrase & structural smishing patterns (CLCA / FFLA / SEBA)
3. Compositional Semantic Frame Triads:
   - Judicial Custody Triad: `[Asset] + [Relocation Action] + [Official/Safe Container]`
   - Structural Smishing Triad: `[Overdue/Fee/Amount/Deadline] + [Non-.gov.tw/Obfuscated URL or Link-Unlock Trick]`
4. 128-dimensional feature vector evaluated by `v55_champion_quantized.onnx` (distilled from V61.6 Ordinal31).
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .. import config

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
    "检": "檢",
    "处": "處",
    "罚": "罰",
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

    def _fix_url(m: re.Match) -> str:
        return re.sub(r"\s*[,，．。、]\s*", ".", m.group(0))

    return _RX_OBFUSCATED_URL_RAW.sub(_fix_url, out)


# (regex, category, weight, English gloss, Traditional-Chinese gloss)
# Strictly 50 patterns aligned with dims [0..49] of `v55_champion_quantized.onnx`.
_LEXICON = [
    # --- 0..11: CLCA: authority impersonation ------------------------------------------
    (r"地檢署|地方檢察署", "CLCA", 30, "District Prosecutors Office", "地檢署"),
    (r"檢察官", "CLCA", 25, "Prosecutor", "檢察官"),
    (r"刑事局", "CLCA", 25, "Criminal Investigation Bureau", "刑事局"),
    (r"健保局|健保署", "CLCA", 15, "National Health Insurance Administration", "健保局"),
    (r"金管會", "CLCA", 20, "Financial Supervisory Commission", "金管會"),
    (r"公安局?", "CLCA", 30, "Mainland-style Public Security (not a Taiwan agency)", "公安"),
    (r"通緝", "CLCA", 25, "Wanted notice", "通緝"),
    (r"洗錢", "CLCA", 25, "Money laundering accusation", "洗錢"),
    (r"涉嫌", "CLCA", 12, "Suspect accusation", "涉嫌"),
    (r"district prosecutors?|prosecutor", "CLCA", 28, "Prosecutor", "檢察官"),
    (r"money laundering", "CLCA", 25, "Money laundering accusation", "洗錢"),
    (r"criminal investigation bureau", "CLCA", 25, "Criminal Investigation Bureau", "刑事局"),
    # --- 12..25: FFLA: financial demands -----------------------------------------------
    (r"監管帳[戶號]", "FFLA", 40, "Asset custody account", "監管帳戶"),
    (r"匯款", "FFLA", 15, "Wire transfer demand", "匯款"),
    (r"轉帳|轉入", "FFLA", 15, "Fund transfer demand", "轉帳"),
    (r"\bATM\b|提款機", "FFLA", 18, "ATM operation instruction", "ATM"),
    (r"購買點數|遊戲點數|買點數", "FFLA", 30, "Point-card purchase demand", "購買點數"),
    (r"\bOTP\b|驗證碼|一次性密碼", "FFLA", 30, "OTP / verification-code demand", "OTP"),
    (r"提款卡|金融卡密碼", "FFLA", 25, "Bank card disclosure demand", "提款卡"),
    (r"網銀|網路銀行", "FFLA", 12, "Online banking instruction", "網銀"),
    (r"凍結", "FFLA", 20, "Asset freeze threat", "凍結"),
    (r"custody account|safe account", "FFLA", 40, "Asset custody account", "監管帳戶"),
    (r"wire transfer|transfer (all )?(your )?(funds|money|deposits)", "FFLA", 18, "Wire transfer demand", "匯款"),
    (r"gift ?cards?|game points?", "FFLA", 30, "Point-card purchase demand", "購買點數"),
    (r"one[- ]time (password|passcode)|\botp\b|verification code", "FFLA", 30, "OTP / verification-code demand", "OTP"),
    (r"(asset|account)s? (freez|frozen)|frozen", "FFLA", 18, "Asset freeze threat", "凍結"),
    # --- 26..36: SEBA: psychological manipulation --------------------------------------
    (r"偵查不公開", "SEBA", 30, "Confidential-investigation secrecy order (CCP Art. 245)", "偵查不公開"),
    (r"不得告知|不要告訴|不可告訴|不能告訴", "SEBA", 30, "Isolation: do not tell family", "不得告知"),
    (r"保密", "SEBA", 18, "Secrecy demand", "保密"),
    (r"拘提|拘票|通緝|收押", "SEBA", 25, "Arrest / coercive-summons threat", "拘提"),
    (r"30\s*分鐘|三十分鐘|半小時|半個小時", "SEBA", 20, "Artificial 30-minute deadline", "限時 30 分鐘"),
    (r"限時|立刻|馬上|立即", "SEBA", 8, "Urgency pressure", "限時"),
    (r"do(n'?t| not) tell (anyone|your family|your (son|daughter|children))", "SEBA", 30, "Isolation: do not tell family", "不得告知"),
    (r"confidential investigation|secrecy", "SEBA", 28, "Confidential-investigation secrecy order (CCP Art. 245)", "偵查不公開"),
    (r"arrest warrant|will be arrested", "SEBA", 25, "Arrest / coercive-summons threat", "拘提"),
    (r"within (30|thirty) minutes|half an hour", "SEBA", 20, "Artificial 30-minute deadline", "限時 30 分鐘"),
    (r"immediately|right now|urgent", "SEBA", 8, "Urgency pressure", "限時"),
    # --- 37..49: Expanded Semantic Concepts, Paraphrase Clusters & Smishing Invariants -
    (r"法院|地方法院|高等法院|最高法院|公證處|書記官|調查局|廉政署", "CLCA", 24, "Court / Judicial investigator impersonation", "法院/司法機關"),
    (r"專案小組|秘密調查|涉案|盜用身分|人頭帳戶|警示帳戶", "CLCA", 22, "Criminal case / mule-account accusation", "涉案與警示帳戶指控"),
    (r"supreme court|district court|federal agent|investigation bureau|interpol", "CLCA", 25, "Court / Investigation agency impersonation", "法院/司法機關"),
    (r"(安全|公證|指定|專用|法院|臨時|保護|保全).{0,6}(帳[戶號]|保險[箱櫃]|保管[箱櫃]|金庫|專戶)", "FFLA", 42, "Disguised safe-custody vault / account demand", "安全保管箱/公證專戶"),
    (r"(把錢|存款|資金|現金|財產|積蓄).{0,8}(放到|存入|交給|轉到|移至|移置|領出|提領).{0,8}(法院|公證|保險[箱櫃]|保管|安全|專員|地檢|金庫)", "FFLA", 42, "Semantic frame: moving assets to judicial safe/custody", "將資金移交司法保管/保險箱"),
    (r"面交|收款專員|監管專員|公證人員|把現金領出來|領出現金交給", "FFLA", 38, "Cash withdrawal & courier handover demand", "提領現金面交專員"),
    (r"取消分期|解除分期|重複扣款|扣款設定錯誤|約定轉帳|螢幕共享|遠端協助", "FFLA", 32, "Installment cancellation / screen-sharing scam", "解除分期/遠端操作詐騙"),
    (r"USDT|泰達幣|虛擬貨幣|加密貨幣|冷錢包|託管錢包", "FFLA", 30, "Cryptocurrency / virtual asset transfer demand", "虛擬貨幣轉移要求"),
    (r"(safe|court|official|protective|escrow) (box|vault|locker|account|custody)|(put|move|deposit) .{0,15}(money|funds|savings|cash) .{0,15}(court|safe|vault|box)", "FFLA", 40, "Semantic frame: moving assets to safe vault/custody", "將資金移交司法保管/保險箱"),
    (r"不准掛斷|不要掛電話|不可掛斷|保持通話|全天候監控|全程錄音監控|傳票|羈押|收押禁見|強制執行|坐牢|判刑|連累家人|聽懂了?嗎|後果自負|do not hang up|stay on the line|under surveillance", "SEBA", 26, "Call-lock, detention threat & verbal intimidation", "強制保持通話與羈押恐嚇"),
    (r"https?://[^\s，。]*(?:[,，．][a-z]{2,}|\.(?:vip|top|xyz|icu|cc|club|fun|ink|buzz|wang|loan|click|work|shop|site|online|live|pw)\b)|(?:bit\.ly|tinyurl\.com|reurl\.cc|pse\.is|t\.cn)/[a-z0-9]+", "FFLA", 38, "Obfuscated URL or disposable phishing domain (.vip/.top/.xyz)", "混淆釣魚網址或可疑高風險網域"),
    (r"(?:回[覆復]|輸入|傳送)\s*[0-9a-zA-Z]+\s*(?:開始|啟用|激活|開啟|即可)?\s*(?:連結|網址|查[詢訊])|(?:開始|啟用|激活|點擊)\s*(?:連結|網址)\s*(?:查[詢訊]|繳[納費]|驗證|領取)?|複製(?:網址|連結)至瀏覽器", "SEBA", 36, "SMS link-unlock trick (reply 1 to activate phishing link)", "誘騙回覆數字啟用釣魚連結"),
    (r"(?:汽燃費|燃料費|牌照稅|通行費|遠通|eTag|ETC|停車費|水電費|自來水|台電|罰單|罰鍰|交通違規|稅單|健保費|包裹|快遞|海關|發票|載具|普發).{0,14}(?:逾期|欠費|未繳|徵收|催繳|補繳|扣款|異常|退費|到期|中[獎獎]|無法投遞)|(?:逾期|欠費|未繳)(?:徵收|催繳)?通知|(?:逾期|應繳)金額\s*\d+\s*元", "CLCA", 30, "Public fee / bill / parcel overdue smishing pretext", "假冒民生規費或包裹逾期催繳"),
]
_COMPILED = [(re.compile(p, re.I), c, w, en, zh) for p, c, w, en, zh in _LEXICON]

# Compositional Semantic Frame Roots (catches unseen synonym combinations & smishing structures)
_RX_ASSET_ROOT = re.compile(
    r"錢|存款|資金|現金|帳戶|帳號|財產|積蓄|點數|驗證碼|密碼|金額|\d+\s*元|費|稅|罰鍰|帳單|money|fund|cash|deposit|account|saving|asset|otp|code|fee|bill|tax",
    re.I,
)
_RX_ACTION_ROOT = re.compile(
    r"放到|存入|轉入|轉帳|匯款|交給|領出|提領|移至|移置|購買|提供|操作|保管|繳納|繳費|補繳|支付|點擊|連結|查詢|回覆|輸入|put|move|transfer|send|withdraw|deposit|hand|keep|place|pay|click|reply",
    re.I,
)
_RX_CONTAINER_ROOT = re.compile(
    r"法院|地檢|檢察|刑事|警|公證|監管|安全|保險箱|保險櫃|保管箱|金庫|專戶|專員|https?://|[a-z0-9-]+\.(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com)|court|prosecut|police|safe|vault|box|custody|official",
    re.I,
)
_RX_COERCION_ROOT = re.compile(
    r"必須|立刻|馬上|立即|限時|否則|不得|不准|不可|保密|拘提|收押|凍結|逮捕|逾期|欠費|未繳|徵收|催繳|罰鍰|註銷|停水|停電|前繳納|must|immediately|urgent|arrest|freez|secret|don't tell|overdue|unpaid|expire",
    re.I,
)
_RX_IMPERATIVE = re.compile(
    r"請|必須|立刻|馬上|立即|快點|趕快|不得|不准|不要|否則|聽懂|配合|回覆|輸入|點擊|前繳納|must|immediately|now|do not|don't|or else|reply|click",
    re.I,
)
_RX_DIGITS = re.compile(r"\d{3,}")

_RX_SMISH_PRETEXT = re.compile(
    r"逾期|欠費|未繳|催繳|徵收|補繳|應繳|罰單|罰鍰|費用|費|稅|帳單|扣款|停水|停電|註銷|異常|包裹|快遞|載具|發票|退費|補助|到期|\d+\s*元|overdue|unpaid|bill|fee|tax|parcel|expire",
    re.I,
)
_RX_ANY_URL = re.compile(
    r"https?://[^\s，。]+|[a-z0-9]{3,}\s*[,，．.]\s*(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com|net|org)\b",
    re.I,
)
_RX_OFFICIAL_GOV_URL = re.compile(r"https?://[a-z0-9.-]+\.gov\.tw\b", re.I)
_RX_LINK_TRICK = re.compile(
    r"(?:回[覆復]|輸入|傳送)\s*[0-9a-zA-Z]+|(?:開始|啟用|激活|點擊|開啟|複製)\s*(?:連結|網址)|連結查[詢訊]",
    re.I,
)

_SNIPPETS = {
    "CUSTODY": ("Demanding fund transfer to custody account", "假冒地檢署要求資金監管"),
    "SMISHING": ("Phishing SMS with obfuscated URL & overdue fee pretext", "假冒規費/帳單催繳之釣魚簡訊"),
    "FFLA": ("Requesting money, codes or point cards", "要求匯款、驗證碼或購買點數"),
    "CLCA": ("Impersonating a government authority", "疑似冒充公務機關"),
    "SEBA": ("Applying secrecy and time pressure", "以保密與限時施壓"),
    "SAFE": ("No scam indicators detected", "未偵測到詐騙特徵"),
}

_REASONS = {
    "CUSTODY": ("The caller demands a transfer to a 'custody account' - this is 100% a scam script.",
                "對方要求轉帳至監管帳戶，此為 100% 詐騙話術"),
    "SMISHING": ("This SMS combines an overdue fee/bill pretext with a non-.gov.tw/obfuscated URL or reply-to-unlock link trick.",
                 "簡訊結合「逾期催繳」與「非政府混淆網址／回覆數字啟用連結」，為典型釣魚簡訊"),
    "FFLA": ("The caller is asking for money, OTP codes or point cards.",
             "對方要求匯款、提供驗證碼或購買點數，極可能為詐騙"),
    "CLCA": ("The caller claims to be a prosecutor or police officer.",
             "對方自稱檢警人員，請提高警覺"),
    "SEBA": ("The caller imposes secrecy and an artificial deadline.",
             "對方以保密與限時施壓，為典型詐騙手法"),
    "SAFE": ("No scam indicators.", "未偵測到詐騙特徵"),
}

# Lazy ONNX Runtime session for `v55_champion_quantized.onnx`
_ORT_SESSION = None
_ORT_LOADED = False


def _get_ort_session():
    global _ORT_SESSION, _ORT_LOADED
    if _ORT_LOADED:
        return _ORT_SESSION
    _ORT_LOADED = True
    try:
        import onnxruntime as ort
        repo_root = Path(__file__).resolve().parents[3]
        onnx_path = repo_root / "mobile" / "assets" / "models" / "v616_champion_quantized.onnx"
        if onnx_path.exists():
            _ORT_SESSION = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    except Exception:
        _ORT_SESSION = None
    return _ORT_SESSION


def _fnv1a_32(s: str) -> int:
    h = 0x811C9DC5
    for ch in s:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def extract_feature_vector(raw_text: str) -> List[float]:
    """Compute the 128-dim feature vector shared between Dart and Python for `v55_champion_quantized.onnx`."""
    vec = [0.0] * 128
    text = normalize_adversarial_text(raw_text)
    clean = text.strip().lower()
    if not clean:
        return vec

    clca_score = 0.0
    ffla_score = 0.0
    seba_score = 0.0

    has_raw_obf_url = bool(_RX_OBFUSCATED_URL_RAW.search(raw_text))

    for i, (rx, cat, weight, _, _) in enumerate(_COMPILED):
        if i >= 50:
            break
        matched = bool(rx.search(text)) or bool(rx.search(raw_text)) or (i == 47 and has_raw_obf_url)
        if matched:
            norm_w = min(1.0, weight / 40.0)
            vec[i] = norm_w
            if cat == "CLCA":
                clca_score += norm_w
            elif cat == "FFLA":
                ffla_score += norm_w
            elif cat == "SEBA":
                seba_score += norm_w

    has_smish_pretext = bool(_RX_SMISH_PRETEXT.search(text))
    has_any_url = bool(_RX_ANY_URL.search(text)) or has_raw_obf_url
    has_gov_url = bool(_RX_OFFICIAL_GOV_URL.search(text)) and not has_raw_obf_url
    has_non_gov_url = has_any_url and not has_gov_url
    has_link_trick = bool(_RX_LINK_TRICK.search(text))

    if has_smish_pretext and (has_non_gov_url or has_link_trick):
        clca_score += 0.65
        ffla_score += 0.85
        if has_link_trick or has_raw_obf_url:
            seba_score += 0.75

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

    n_asset = len(_RX_ASSET_ROOT.findall(text))
    n_action = len(_RX_ACTION_ROOT.findall(text))
    n_container = len(_RX_CONTAINER_ROOT.findall(text)) + (1 if has_non_gov_url else 0)
    n_coercion = len(_RX_COERCION_ROOT.findall(text)) + (1 if has_link_trick else 0)

    vec[57] = min(1.0, n_asset * 0.5)
    vec[58] = min(1.0, n_action * 0.5)
    vec[59] = min(1.0, n_container * 0.5)
    triad_judicial = 1.0 if (n_asset > 0 and n_action > 0 and n_container > 0) else (
        0.65 if (n_asset > 0 and n_container > 0) else 0.0
    )
    triad_smishing = 1.0 if (has_smish_pretext and (has_non_gov_url or has_link_trick)) else 0.0
    vec[60] = max(triad_judicial, triad_smishing)
    vec[61] = min(1.0, len(_RX_IMPERATIVE.findall(text)) / 4.0)
    vec[62] = min(1.0, len(_RX_DIGITS.findall(text)) / 2.0)
    vec[63] = min(1.0, n_coercion * 0.4)

    compact = re.sub(r"\s+", " ", clean)
    bins = [0.0] * 64
    n_len = len(compact)
    for idx in range(max(0, n_len - 1)):
        bg = compact[idx : idx + 2]
        h = _fnv1a_32(bg)
        bucket = h & 63
        sign = 1.0 if ((h >> 6) & 1) == 0 else -1.0
        bins[bucket] += sign
        if idx + 3 <= n_len:
            tg = compact[idx : idx + 3]
            h3 = _fnv1a_32(tg)
            b3 = h3 & 63
            s3 = 1.0 if ((h3 >> 6) & 1) == 0 else -1.0
            bins[b3] += 0.5 * s3

    norm = math.sqrt(sum(v * v for v in bins))
    if norm > 1e-6:
        for j in range(64):
            vec[64 + j] = bins[j] / norm

    return vec


def score_from_probability(p: float) -> float:
    """Piecewise-linear mapping of V55/V61.6 probability [0, 1] to UI [0, 100] scale (spec Section II)."""
    p = max(0.0, min(1.0, p))
    if p < 0.28:
        return p / 0.28 * 29.9
    if p < 0.50:
        return 30.0 + (p - 0.28) / (0.50 - 0.28) * 29.9
    return 60.0 + (p - 0.50) / (1.0 - 0.50) * 40.0


@dataclass
class RiskResult:
    risk_score: float
    risk_level: str            # SAFE | SUSPICIOUS | HIGH_RISK_DANGER
    disposition: str           # REJECTED | PARTIAL | COMPLIED
    ui_color: str
    categories: Dict[str, List[str]] = field(default_factory=dict)
    matches: List[dict] = field(default_factory=list)
    quick_snippet: Dict[str, str] = field(default_factory=dict)
    reason: Dict[str, str] = field(default_factory=dict)
    inference_latency_ms: float = 0.0
    model_probability: Optional[float] = None
    engine: str = "V61.6-Ordinal31-INT8 (v616_champion_quantized.onnx)"

    def to_dict(self) -> dict:
        return {
            "overall_risk_score": self.risk_score,
            "ui_risk_level": self.risk_level,
            "disposition": self.disposition,
            "ui_color_code": self.ui_color,
            "inference_latency_ms": self.inference_latency_ms,
            "quick_snippet": self.quick_snippet,
            "reason": self.reason,
            "categories": self.categories,
            "engine": self.engine,
            "model_probability": self.model_probability,
        }


def classify(score: float) -> tuple[str, str, str]:
    if score >= config.DANGER_THRESHOLD:
        return "HIGH_RISK_DANGER", "COMPLIED", "#FF1744"
    if score >= config.SUSPICIOUS_THRESHOLD:
        return "SUSPICIOUS", "PARTIAL", "#FFC400"
    return "SAFE", "REJECTED", "#00E676"


def analyze_text(raw_text: str) -> RiskResult:
    """Score a transcript/SMS/URL snippet on the 0-100 UI scale using V61.6 ONNX + Semantic/Smishing Frames."""
    start = time.perf_counter()
    text = normalize_adversarial_text(raw_text)
    categories: Dict[str, List[str]] = {}
    matches: List[dict] = []
    seen_gloss = set()
    total = 0.0

    for rx, cat, weight, en, zh in _COMPILED:
        m = rx.search(raw_text) or rx.search(text)
        if not m:
            continue
        key = (cat, zh)
        if key in seen_gloss:
            continue
        seen_gloss.add(key)
        total += weight
        categories.setdefault(cat, []).append(m.group(0))
        matches.append({"category": cat, "term": m.group(0), "weight": weight,
                        "gloss_en": en, "gloss_zh": zh})

    # Structural Smishing Triad fallback (catches unseen fee/bill names + obfuscated/non-gov link or reply trick)
    m_pretext = _RX_SMISH_PRETEXT.search(text)
    m_raw_obf = _RX_OBFUSCATED_URL_RAW.search(raw_text)
    m_any_url = m_raw_obf or _RX_ANY_URL.search(text)
    is_gov_url = bool(_RX_OFFICIAL_GOV_URL.search(text)) and m_raw_obf is None
    m_link_trick = _RX_LINK_TRICK.search(text)

    if m_pretext and ((m_any_url and not is_gov_url) or m_link_trick):
        if m_raw_obf and ("FFLA", "混淆釣魚網址或可疑高風險網域") not in seen_gloss:
            seen_gloss.add(("FFLA", "混淆釣魚網址或可疑高風險網域"))
            total += 38
            categories.setdefault("FFLA", []).append(m_raw_obf.group(0))
            matches.append({
                "category": "FFLA",
                "term": m_raw_obf.group(0),
                "weight": 38,
                "gloss_en": "Adversarial comma-obfuscated phishing URL",
                "gloss_zh": "混淆釣魚網址（以逗號偽裝網域）",
            })
        if ("FFLA", "結構化釣魚框架") not in seen_gloss:
            seen_gloss.add(("FFLA", "結構化釣魚框架"))
            anchor = m_any_url or m_link_trick
            term_str = f"{m_pretext.group(0)}…{anchor.group(0)}"
            total += 36
            categories.setdefault("FFLA", []).append(term_str)
            matches.append({
                "category": "FFLA",
                "term": term_str,
                "weight": 36,
                "gloss_en": "Structural smishing frame: overdue fee/bill pretext + external link/unlock trick",
                "gloss_zh": "結構化釣魚框架：催繳通知結合非官方連結",
            })

    # Compositional Semantic Triad fallback for unseen synonym paraphrases:
    if "FFLA" not in categories:
        m_asset = _RX_ASSET_ROOT.search(text)
        m_action = _RX_ACTION_ROOT.search(text)
        m_container = _RX_CONTAINER_ROOT.search(text)
        if m_asset and m_action and m_container:
            term_str = f"{m_action.group(0)}…{m_asset.group(0)}…{m_container.group(0)}"
            total += 38
            categories.setdefault("FFLA", []).append(term_str)
            matches.append({
                "category": "FFLA",
                "term": term_str,
                "weight": 38,
                "gloss_en": "Compositional semantic frame: relocating assets to official/safe container",
                "gloss_zh": "語義框架偵測：要求將資產移轉至司法/安全容器",
            })

    if len(categories) > 1:
        total += 8 * (len(categories) - 1)
    heuristic_score = round(min(100.0, total), 1) if total else 4.0

    # Evaluate ONNX Neural Network on the 128-dim feature vector when available
    ort_sess = _get_ort_session()
    model_prob: Optional[float] = None
    engine_name = "TrustNet-V61.6-Semantic-Hybrid"
    if ort_sess is not None:
        try:
            import numpy as np
            feat = np.array([extract_feature_vector(raw_text)], dtype=np.float32)
            raw_p = float(ort_sess.run(None, {"input": feat})[0][0][0])
            model_prob = round(raw_p, 4)
            onnx_score = score_from_probability(raw_p)
            blended = onnx_score * 0.65 + heuristic_score * 0.35
            score = round(min(100.0, max(heuristic_score, blended)), 1) if matches else round(min(28.0, onnx_score), 1)
            engine_name = "V61.6-Ordinal31-INT8 (v616_champion_quantized.onnx)"
        except Exception:
            score = heuristic_score
    else:
        score = heuristic_score

    is_smishing = bool(m_pretext and ((m_any_url and not is_gov_url) or m_link_trick))
    if is_smishing and score >= config.SUSPICIOUS_THRESHOLD:
        key = "SMISHING"
    elif "CLCA" in categories and "FFLA" in categories:
        key = "CUSTODY"
    elif score < config.SUSPICIOUS_THRESHOLD and not categories:
        key = "SAFE"
    else:
        key = max(categories, key=lambda c: sum(m["weight"] for m in matches if m["category"] == c)) \
            if categories else "SAFE"

    level, disposition, color = classify(score)
    latency = round((time.perf_counter() - start) * 1000, 3)
    return RiskResult(
        risk_score=score,
        risk_level=level,
        disposition=disposition,
        ui_color=color,
        categories=categories,
        matches=matches,
        quick_snippet={"en_US": _SNIPPETS[key][0], "zh_TW": _SNIPPETS[key][1]},
        reason={"en_US": _REASONS[key][0], "zh_TW": _REASONS[key][1]},
        inference_latency_ms=latency,
        model_probability=model_prob,
        engine=engine_name,
    )
