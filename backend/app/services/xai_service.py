"""Multi-agent XAI forensics (CLCA / FFLA / SEBA / TILA).

Primary path: Llama-3-Taiwan-70B on a Hugging Face Dedicated Inference Endpoint.
Fallback path: deterministic rule-based agents emitting the identical JSON schema, so the
product keeps working offline / without an HF token.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from .. import config
from .risk_engine import RiskResult, analyze_text

XAI_SYSTEM_PROMPT = """
You are the TrustCircle Multi-Agent Forensic Investigation Engine powered by Llama-3-Taiwan-70B.
Analyze the transcript and produce evidence categorized into 4 sub-agents:
1. CLCA: Authority Impersonation (地檢署, 檢察官, 刑事局, 健保局, 金管會).
2. FFLA: Financial Risk & Fund Demands (監管帳戶, 匯款, ATM, 購買點數, 提供 OTP).
3. SEBA: Psychological Manipulation (偵查不公開, 恐嚇收押, 限時 30 分鐘, 隔離家屬).
4. TILA: Coercive voice tone, threat level, and urgency rating (0.0 to 1.0).

Enforce Taiwan Traditional Chinese (zh-TW) judicial terminology
(地檢署 = District Prosecutors Office, never 公安局; 監管帳戶 = Asset Custody Account;
偵查不公開 = Principle of Confidential Criminal Investigation, CCP Art. 245;
拘提 = Judicial Arrest / Coercive Summons).
Output MUST strictly be a JSON object conforming to this schema:
{
  "clca_agent": {"status": "CRITICAL" | "HIGH_RISK" | "SAFE",
                 "impersonation_target": {"en_US": "string", "zh_TW": "string"},
                 "detected_terms": ["string"]},
  "ffla_agent": {"status": "CRITICAL" | "HIGH_RISK" | "SAFE",
                 "requested_actions": {"en_US": ["string"], "zh_TW": ["string"]},
                 "detected_bank_account": "string"},
  "seba_agent": {"status": "CRITICAL" | "HIGH_RISK" | "SAFE",
                 "tactics_used": {"en_US": ["string"], "zh_TW": ["string"]}},
  "tila_agent": {"urgency_rating": float, "tone": {"en_US": "string", "zh_TW": "string"}},
  "red_flag_timeline": [{"time": "00:00", "speaker": "Scammer",
                         "original_chinese_transcript": "string", "original_quote": "string",
                         "category": "CLCA_IMPERSONATION" | "FFLA_FINANCIAL" | "SEBA_ISOLATION"}]
}
"""

_REQUIRED_KEYS = ("clca_agent", "ffla_agent", "seba_agent", "tila_agent", "red_flag_timeline")

_TARGETS = [
    (r"地檢署|地方檢察署|檢察官|prosecutor", "District Prosecutors Office", "地方檢察署"),
    (r"刑事局|criminal investigation bureau", "Criminal Investigation Bureau", "內政部警政署刑事警察局"),
    (r"健保局|健保署", "National Health Insurance Administration", "衛生福利部中央健康保險署"),
    (r"金管會", "Financial Supervisory Commission", "金融監督管理委員會"),
    (r"公安", "A 'Public Security Bureau' (a mainland term - not a Taiwan agency)",
     "「公安局」（非臺灣機關，屬境外詐騙用語）"),
]
BANK_PATTERN = (r"(?:臺灣|台灣|第一|華南|彰化|兆豐|合作金庫|土地|玉山|台新|富邦|國泰世華|中國信託|永豐|聯邦|元大)"
                r"(?:商業)?(?:銀行)?|中華郵政|郵局|Bank of [A-Za-z]+")
_ACCOUNT_RX = re.compile(
    rf"(?:(?P<bank>{BANK_PATTERN})\s*)?"
    r"(?:\(?(?P<code>\d{3})\)?[\s:：-]*)?(?P<acct>\d{4}(?:-\d{3,5}){1,4}|\d{10,16})")
_CATEGORY_KEYS = {"CLCA": "CLCA_IMPERSONATION", "FFLA": "FFLA_FINANCIAL", "SEBA": "SEBA_ISOLATION"}


def _status(count: int) -> str:
    return "SAFE" if count == 0 else ("HIGH_RISK" if count == 1 else "CRITICAL")


def _split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[。！？!?；;\n])", text)
    return [p.strip() for p in parts if p.strip()]


def _fmt_time(seconds: int) -> str:
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def extract_bank_account(text: str) -> Optional[str]:
    m = _ACCOUNT_RX.search(text)
    if not m:
        return None
    bank = (m.group("bank") or "").strip()
    code = f" ({m.group('code')})" if m.group("code") else ""
    return f"{bank}{code} {m.group('acct')}".strip()


def build_rule_based_report(transcript: str, risk: Optional[RiskResult] = None) -> Dict[str, Any]:
    """Deterministic fallback that mirrors the LLM output schema."""
    risk = risk or analyze_text(transcript)
    cats = risk.categories
    gloss = {c: [m for m in risk.matches if m["category"] == c] for c in ("CLCA", "FFLA", "SEBA")}

    target_en, target_zh = "Unknown authority", "未知單位"
    for rx, en, zh in _TARGETS:
        if re.search(rx, transcript, re.I):
            target_en, target_zh = en, zh
            break
    if not cats.get("CLCA"):
        target_en, target_zh = "None detected", "未偵測到"

    report = {
        "engine": "rule-based-offline",
        "clca_agent": {
            "status": _status(len(cats.get("CLCA", []))),
            "impersonation_target": {"en_US": target_en, "zh_TW": target_zh},
            "detected_terms": cats.get("CLCA", []),
        },
        "ffla_agent": {
            "status": _status(len(cats.get("FFLA", []))),
            "requested_actions": {
                "en_US": [m["gloss_en"] for m in gloss["FFLA"]],
                "zh_TW": [m["gloss_zh"] for m in gloss["FFLA"]],
            },
            "detected_bank_account": extract_bank_account(transcript) or "",
        },
        "seba_agent": {
            "status": _status(len(cats.get("SEBA", []))),
            "tactics_used": {
                "en_US": [m["gloss_en"] for m in gloss["SEBA"]],
                "zh_TW": [m["gloss_zh"] for m in gloss["SEBA"]],
            },
        },
        "tila_agent": _tila(risk, gloss["SEBA"]),
        "red_flag_timeline": _timeline(transcript),
        "mitigation_guidance": mitigation_guidance(),
    }
    return report


def _tila(risk: RiskResult, seba_matches: List[dict]) -> Dict[str, Any]:
    urgency = min(1.0, risk.risk_score / 100.0 * 0.85 + 0.04 * len(seba_matches))
    urgency = round(urgency if risk.matches else 0.05, 2)
    if urgency >= 0.8:
        tone = {"en_US": "Highly aggressive & coercive", "zh_TW": "高度高壓且具威脅性"}
    elif urgency >= 0.5:
        tone = {"en_US": "Pressuring and insistent", "zh_TW": "施壓且具催促性"}
    elif urgency >= 0.25:
        tone = {"en_US": "Mildly urgent", "zh_TW": "略帶急迫"}
    else:
        tone = {"en_US": "Calm / conversational", "zh_TW": "平穩、一般對話"}
    return {"urgency_rating": urgency, "tone": tone}


def _timeline(transcript: str) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for i, sentence in enumerate(_split_sentences(transcript)):
        res = analyze_text(sentence)
        if not res.matches:
            continue
        top = max(res.matches, key=lambda m: m["weight"])
        out.append({
            "time": _fmt_time(42 + i * 43),
            "speaker": "Scammer",
            "original_chinese_transcript": sentence,
            "original_quote": f"{top['gloss_en']} (flagged term: \"{top['term']}\")",
            "category": _CATEGORY_KEYS[top["category"]],
        })
    return out


def mitigation_guidance() -> Dict[str, List[str]]:
    return {
        "en_US": [
            "Hang up now. Real prosecutors never ask you to move money to a 'custody account'.",
            "Call the 165 Anti-Fraud Hotline to verify and report.",
            "Do not share OTP codes, ATM card details or buy point cards.",
            "Tell your family immediately - secrecy orders by phone are a scam tactic.",
        ],
        "zh_TW": [
            "請立即掛斷電話。檢察官絕不會要求民眾將款項轉入「監管帳戶」。",
            "撥打 165 反詐騙專線查證並通報。",
            "切勿提供 OTP 驗證碼、提款卡資料，或購買遊戲點數。",
            "立即告知家人 — 電話中要求「偵查不公開」保密為詐騙手法。",
        ],
    }


async def run_llm_forensics(transcript: str, risk: Optional[RiskResult] = None) -> Dict[str, Any]:
    """Llama-3-Taiwan-70B forensics via Hugging Face; falls back to rule-based agents."""
    if not config.HF_API_TOKEN:
        return build_rule_based_report(transcript, risk)
    try:
        from openai import AsyncOpenAI  # imported lazily so offline mode needs no network stack
        client = AsyncOpenAI(base_url=config.HF_INFERENCE_ENDPOINT_URL, api_key=config.HF_API_TOKEN,
                             timeout=20.0)
        response = await client.chat.completions.create(
            model=config.HF_MODEL,
            messages=[
                {"role": "system", "content": XAI_SYSTEM_PROMPT},
                {"role": "user", "content": f"Transcript to analyze:\n{transcript}"},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=1500,
        )
        result = json.loads(response.choices[0].message.content)
        if not all(k in result for k in _REQUIRED_KEYS):
            raise ValueError("LLM response missing required agent keys")
        result["engine"] = "llama-3-taiwan-70b"
        result.setdefault("mitigation_guidance", mitigation_guidance())
        return result
    except Exception as exc:  # noqa: BLE001 - never let forensics crash the live stream
        print(f"[XAI] LLM unavailable ({exc!r}); using rule-based forensics")
        return build_rule_based_report(transcript, risk)
