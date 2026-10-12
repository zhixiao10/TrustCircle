"""Fast-path scam risk engine (server-side mirror of the on-device TrustNet fast path).

The production edge model is the TrustNet V55 INT8 ONNX network. This module is a
deterministic, explainable lexicon scorer that exposes the same interface and the same
thresholds (spec Section II) and is used as the server fallback signal.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Dict, List

from .. import config

# (regex, category, weight, English gloss, Traditional-Chinese gloss)
_LEXICON = [
    # --- CLCA: authority impersonation -------------------------------------------------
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
    # --- FFLA: financial demands -------------------------------------------------------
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
    # --- SEBA: psychological manipulation ----------------------------------------------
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
]
_COMPILED = [(re.compile(p, re.I), c, w, en, zh) for p, c, w, en, zh in _LEXICON]

_SNIPPETS = {
    "CUSTODY": ("Demanding fund transfer to custody account", "假冒地檢署要求資金監管"),
    "FFLA": ("Requesting money, codes or point cards", "要求匯款、驗證碼或購買點數"),
    "CLCA": ("Impersonating a government authority", "疑似冒充公務機關"),
    "SEBA": ("Applying secrecy and time pressure", "以保密與限時施壓"),
    "SAFE": ("No scam indicators detected", "未偵測到詐騙特徵"),
}

_REASONS = {
    "CUSTODY": ("The caller demands a transfer to a 'custody account' - this is 100% a scam script.",
                "對方要求轉帳至監管帳戶，此為 100% 詐騙話術"),
    "FFLA": ("The caller is asking for money, OTP codes or point cards.",
             "對方要求匯款、提供驗證碼或購買點數，極可能為詐騙"),
    "CLCA": ("The caller claims to be a prosecutor or police officer.",
             "對方自稱檢警人員，請提高警覺"),
    "SEBA": ("The caller imposes secrecy and an artificial deadline.",
             "對方以保密與限時施壓，為典型詐騙手法"),
    "SAFE": ("No scam indicators.", "未偵測到詐騙特徵"),
}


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
        }


def classify(score: float) -> tuple[str, str, str]:
    if score >= config.DANGER_THRESHOLD:
        return "HIGH_RISK_DANGER", "COMPLIED", "#FF1744"
    if score >= config.SUSPICIOUS_THRESHOLD:
        return "SUSPICIOUS", "PARTIAL", "#FFC400"
    return "SAFE", "REJECTED", "#00E676"


def analyze_text(text: str) -> RiskResult:
    """Score a transcript/SMS/URL snippet on the 0-100 UI scale."""
    start = time.perf_counter()
    categories: Dict[str, List[str]] = {}
    matches: List[dict] = []
    seen_gloss = set()
    total = 0.0
    for rx, cat, weight, en, zh in _COMPILED:
        m = rx.search(text)
        if not m:
            continue
        key = (cat, zh)
        if key in seen_gloss:  # zh/en variants of the same concept count once
            continue
        seen_gloss.add(key)
        total += weight
        categories.setdefault(cat, []).append(m.group(0))
        matches.append({"category": cat, "term": m.group(0), "weight": weight,
                        "gloss_en": en, "gloss_zh": zh})
    if len(categories) > 1:  # cross-category corroboration bonus
        total += 8 * (len(categories) - 1)
    score = round(min(100.0, total), 1) if total else 4.0

    if "CLCA" in categories and "FFLA" in categories:
        key = "CUSTODY"
    elif score < config.SUSPICIOUS_THRESHOLD and not categories:
        key = "SAFE"
    else:
        key = max(categories, key=lambda c: sum(m["weight"] for m in matches if m["category"] == c)) \
            if categories else "SAFE"
    level, disposition, color = classify(score)
    latency = round((time.perf_counter() - start) * 1000, 3)
    return RiskResult(
        risk_score=score, risk_level=level, disposition=disposition, ui_color=color,
        categories=categories, matches=matches,
        quick_snippet={"en_US": _SNIPPETS[key][0], "zh_TW": _SNIPPETS[key][1]},
        reason={"en_US": _REASONS[key][0], "zh_TW": _REASONS[key][1]},
        inference_latency_ms=latency,
    )
