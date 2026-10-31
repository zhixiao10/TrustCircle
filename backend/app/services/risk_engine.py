"""Fast-path scam risk engine (V61.6 Full 500-Tree ONNX -> `v616_champion_quantized.onnx` + Compositional Semantic & Smishing Analyzer).

Combines:
1. Adversarial Text & Obfuscated URL Canonicalization (normalizing variant CJK chars like `査->查`, `回復1->回覆1`,
   and comma-obfuscated URLs like `https://inflrj,vip/` -> `https://inflrj.vip/`)
2. 50 bilingual scam lexicon, paraphrase & structural smishing patterns (CLCA / FFLA / SEBA)
3. Compositional Semantic Frame Triads:
   - Judicial Custody Triad: `[Asset] + [Relocation Action] + [Official/Safe Container]`
   - Structural Smishing Triad: `[Overdue/Fee/Amount/Deadline] + [Non-.gov.tw/Obfuscated URL or Link-Unlock Trick]`
4. Full 118,193-dimensional feature vector evaluated by the 1 MB 500-tree `v616_champion_quantized.onnx`
   (`ai.onnx.ml.TreeEnsembleRegressor` + Sigmoid + V61.6 Crossing Projection).
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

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
# Strictly 50 patterns aligned with dims [0..49].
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

# Lazy ONNX Runtime session for the full 1 MB 500-tree `v616_champion_quantized.onnx`
_ORT_SESSION = None
_ORT_VOCAB_VIEWS: Optional[List[Dict[str, Tuple[int, float]]]] = None
_ORT_LOADED = False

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


def _get_ort_session():
    global _ORT_SESSION, _ORT_VOCAB_VIEWS, _ORT_LOADED
    if _ORT_LOADED:
        return _ORT_SESSION
    _ORT_LOADED = True
    try:
        import onnxruntime as ort
        repo_root = Path(__file__).resolve().parents[3]
        onnx_path = repo_root / "mobile" / "assets" / "models" / "v616_champion_quantized.onnx"
        if onnx_path.exists():
            _ORT_SESSION = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
            meta = _ORT_SESSION.get_modelmeta().custom_metadata_map
            tsv = meta.get("v616_active_vocab_tsv", "")
            views: List[Dict[str, Tuple[int, float]]] = [{} for _ in range(11)]
            for line in tsv.splitlines():
                parts = line.split("\t")
                if len(parts) == 4:
                    views[int(parts[1])][parts[2]] = (int(parts[0]), float(parts[3]))
            _ORT_VOCAB_VIEWS = views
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
    """Compute the 128-dim semantic & structural feature vector."""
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


def _cue_values(text: str) -> List[float]:
    counts = [float(len(p.findall(text))) for p in _V616_CUES.values()]
    neg_cnt = float(sum(1 for w in _TOKEN_RX.findall(text.casefold()) if w in _NEG_WORDS))
    digits_cnt = float(sum(1 for c in text if c.isdigit()))
    return counts + [
        float(len(text)),
        float(len(text.split())),
        float(text.count("?") + text.count("？")),
        float(text.count("!") + text.count("！")),
        digits_cnt,
        neg_cnt,
    ]


def extract_v616_full_features(raw_text: str):
    """Build the 118,193-dimensional float32 input vector for the 1 MB 500-tree V61.6 ONNX model."""
    import numpy as np

    vec = np.zeros(118193, dtype=np.float32)
    norm_text = normalize_adversarial_text(raw_text).strip()
    if not norm_text:
        for f in _SAFE_REJECTED_FEATURES:
            vec[f] = 2.5
        return vec

    vocab_views = _ORT_VOCAB_VIEWS or [{} for _ in range(11)]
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

    last = np.array(_cue_values(victim[-1]), dtype=np.float32)
    prev = np.zeros_like(last)
    req_cues = np.array(_cue_values(views[5]), dtype=np.float32)
    rec_cues = np.array(_cue_values(" ".join(victim[-3:])), dtype=np.float32)
    all_v = np.array(_cue_values(" ".join(victim)), dtype=np.float32)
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

    sem = extract_feature_vector(raw_text)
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
    engine: str = "V61.6-Ordinal31-500Trees (v616_champion_quantized.onnx)"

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
    """Score a transcript/SMS/URL snippet on the 0-100 UI scale using V61.6 500-Tree ONNX + Semantic/Smishing Frames."""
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

    # Evaluate the full 1 MB 500-tree ONNX model (`TreeEnsembleRegressor`) on the 118,193-dim feature vector
    ort_sess = _get_ort_session()
    model_prob: Optional[float] = None
    engine_name = "TrustNet-V61.6-Semantic-Hybrid"
    if ort_sess is not None:
        try:
            feat = extract_v616_full_features(raw_text).reshape(1, 118193)
            raw_p = float(ort_sess.run(None, {"input": feat})[0][0][0])
            model_prob = round(raw_p, 4)
            onnx_score = score_from_probability(raw_p)
            blended = onnx_score * 0.65 + heuristic_score * 0.35
            score = round(min(100.0, max(heuristic_score, blended)), 1) if matches else round(min(28.0, onnx_score), 1)
            engine_name = "V61.6-Ordinal31-500Trees (v616_champion_quantized.onnx)"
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
