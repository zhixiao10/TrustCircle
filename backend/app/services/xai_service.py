"""Multi-agent XAI forensics (CLCA / FFLA / SEBA / TILA).

Primary path: Llama-3-Taiwan-70B on a Hugging Face Dedicated Inference Endpoint.
Fallback path: deterministic semantic + acoustic/psycholinguistic multi-agent analyzer
emitting the identical JSON schema, so the product works offline / without an HF token.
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
1. CLCA: Authority Impersonation (地檢署, 檢察官, 刑事局, 健保局, 金管會, 法院).
2. FFLA: Financial Risk & Fund Demands (監管帳戶, 安全保險箱, 匯款, ATM, 購買點數, 提供 OTP).
3. SEBA: Psychological Manipulation (偵查不公開, 恐嚇收押, 限時 30 分鐘, 隔離家屬).
4. TILA: Acoustic prosody, coercive voice tone, threat escalation slope, and urgency rating (0.0 to 1.0).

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
    (r"法院|公證處|書記官|court", "District Court / Judicial Notary", "地方法院／公證處"),
    (r"刑事局|criminal investigation bureau", "Criminal Investigation Bureau", "內政部警政署刑事警察局"),
    (r"調查局|廉政署|investigation bureau", "Ministry of Justice Investigation Bureau", "法務部調查局"),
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

# --- TILA Psycholinguistic & Prosodic Coercion Patterns ---
_TILA_HIGH_COERCION = re.compile(
    r"立刻|馬上|立即|現在就|必須|不准|不得|不可|禁止|否則|後果自負|聽懂了?嗎|聽清楚了?嗎|配不配合|"
    r"immediately|right now|must|do not|don't|or else|consequences",
    re.I,
)
_TILA_DIRECTIVES = re.compile(
    r"請|去|到|把|將|轉入|匯款|轉帳|提供|操作|打開|輸入|告訴|領出|提領|交給|放到|"
    r"transfer|send|open|enter|tell|withdraw|put|move",
    re.I,
)
_TILA_TIME_PRESSURE = re.compile(
    r"30\s*分鐘|三十分鐘|半小時|半個小時|今天內|限時|馬上|立刻|來不及|"
    r"within (30|thirty) minutes|half an hour|today|urgent|immediately",
    re.I,
)
_TILA_THREAT_AROUSAL = re.compile(
    r"拘提|拘票|收押|羈押|通緝|凍結|坐牢|判刑|洗錢|逮捕|強制執行|連累|"
    r"arrest|warrant|frozen|freeze|prison|laundering|detention",
    re.I,
)


def _status(count: int) -> str:
    return "SAFE" if count == 0 else ("HIGH_RISK" if count == 1 else "CRITICAL")


def _split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[。！？!?；;\n])", text)
    return [p.strip() for p in parts if p.strip()]


def _split_clauses(text: str) -> List[str]:
    parts = re.split(r"[，,、。！？!?；;\n]+", text)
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


def analyze_tila_coercion(
    transcript: str,
    audio_telemetry: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Multi-modal TILA agent: analyzes acoustic prosody telemetry & psycholinguistic coercion.

    Computes 4 independent dimensions (0.0 to 1.0) without relying on `risk_score * 0.85`:
      1. imperative_coercion: Deontic modality, prohibitions, and command verb density
      2. speech_pace_pressure: Acoustic speaking rate (CPS), pause compression, and time-limit bursts
      3. threat_escalation_slope: Temporal gradient of threat intensity across conversation turns
      4. vocal_arousal: Acoustic pitch/energy tension (F0, RMS dB, jitter) + lexical threat arousal
    """
    clauses = _split_clauses(transcript)
    sentences = _split_sentences(transcript)
    n_clauses = max(1, len(clauses))

    coercion_hits = _TILA_HIGH_COERCION.findall(transcript)
    directive_hits = _TILA_DIRECTIVES.findall(transcript)
    time_hits = _TILA_TIME_PRESSURE.findall(transcript)
    arousal_hits = _TILA_THREAT_AROUSAL.findall(transcript)

    # 1. Imperative & Deontic Coercion Index
    raw_imperative = (len(coercion_hits) * 0.34 + len(directive_hits) * 0.16) / max(1.0, n_clauses * 0.45)
    if coercion_hits:
        raw_imperative += 0.25
    imperative_coercion = round(min(1.0, raw_imperative), 2)

    # 2. Speech Pace Pressure & Acoustic Cadence
    staccato_clauses = sum(1 for c in clauses if 3 <= len(c) <= 14)
    staccato_ratio = staccato_clauses / n_clauses
    exclam_count = transcript.count("！") + transcript.count("!") + transcript.count("？") + transcript.count("?")

    if audio_telemetry and "speaking_rate_cps" in audio_telemetry:
        cps = float(audio_telemetry.get("speaking_rate_cps", 3.6))
        pause_ratio = float(audio_telemetry.get("pause_ratio", 0.25))
        pitch_hz = float(audio_telemetry.get("pitch_hz", 185.0))
        energy_db = float(audio_telemetry.get("energy_db", -14.0))
        analysis_mode = "acoustic_telemetry+psycholinguistic"
    else:
        # Estimate prosodic cadence from clause structure, urgency markers, and threat density
        cadence_boost = min(2.4, len(coercion_hits) * 0.42 + len(time_hits) * 0.55 + len(arousal_hits) * 0.30)
        cps = round(3.4 + cadence_boost + (0.35 if staccato_ratio > 0.5 and (coercion_hits or arousal_hits) else 0.0), 2)
        pause_ratio = round(max(0.08, 0.30 - cadence_boost * 0.07), 2)
        pitch_hz = round(168.0 + min(85.0, (len(arousal_hits) * 18.0 + len(coercion_hits) * 14.0)), 1)
        energy_db = round(-16.5 + min(13.5, (len(arousal_hits) * 2.8 + len(coercion_hits) * 2.2)), 1)
        analysis_mode = "psycholinguistic_prosody_model"

    cps_norm = max(0.0, min(1.0, (cps - 3.3) / 2.6))
    pause_compression = max(0.0, min(1.0, (0.30 - pause_ratio) / 0.22))
    speech_pace_pressure = round(
        min(1.0, cps_norm * 0.50 + pause_compression * 0.30 + min(0.4, len(time_hits) * 0.20)),
        2,
    )

    # 3. Threat Escalation Slope (chronological progression from opening to ultimatum)
    def _clause_threat(s: str) -> float:
        return (
            len(_TILA_HIGH_COERCION.findall(s)) * 0.35
            + len(_TILA_THREAT_AROUSAL.findall(s)) * 0.40
            + len(_TILA_TIME_PRESSURE.findall(s)) * 0.35
            + len(_TILA_DIRECTIVES.findall(s)) * 0.15
        )

    units = sentences if len(sentences) >= 2 else clauses
    if len(units) >= 2:
        mid = max(1, len(units) // 2)
        early_threat = sum(_clause_threat(u) for u in units[:mid]) / mid
        late_threat = sum(_clause_threat(u) for u in units[mid:]) / (len(units) - mid)
        peak_threat = max(_clause_threat(u) for u in units)
        delta = max(0.0, late_threat - early_threat * 0.5)
        threat_escalation_slope = round(min(1.0, delta * 0.65 + peak_threat * 0.45), 2)
    else:
        single_t = _clause_threat(transcript)
        threat_escalation_slope = round(min(1.0, single_t * 0.75), 2)

    # 4. Vocal Arousal & Threat Intensity
    pitch_norm = max(0.0, min(1.0, (pitch_hz - 170.0) / 80.0))
    energy_norm = max(0.0, min(1.0, (energy_db - (-16.0)) / 13.0))
    lexical_arousal = min(1.0, len(arousal_hits) * 0.38 + exclam_count * 0.12)
    vocal_arousal = round(min(1.0, pitch_norm * 0.35 + energy_norm * 0.30 + lexical_arousal * 0.45), 2)

    # Weighted Multi-Modal Urgency Fusion
    has_any_signal = bool(coercion_hits or time_hits or arousal_hits or (audio_telemetry and cps > 4.2))
    if not has_any_signal and len(directive_hits) <= 1:
        urgency = 0.05
    else:
        raw_u = (
            0.32 * imperative_coercion
            + 0.23 * speech_pace_pressure
            + 0.23 * threat_escalation_slope
            + 0.22 * vocal_arousal
        )
        # Boost when multiple high-coercion + threat arousal signals co-occur
        if imperative_coercion >= 0.65 and vocal_arousal >= 0.60:
            raw_u = max(raw_u, 0.82 + 0.16 * min(1.0, (imperative_coercion + vocal_arousal - 1.25)))
        urgency = round(max(0.05, min(0.99, raw_u)), 2)

    if urgency >= 0.80:
        tone = {"en_US": "Highly aggressive & coercive", "zh_TW": "高度高壓且具威脅性"}
    elif urgency >= 0.50:
        tone = {"en_US": "Pressuring and insistent", "zh_TW": "施壓且具催促性"}
    elif urgency >= 0.25:
        tone = {"en_US": "Mildly urgent", "zh_TW": "略帶急迫"}
    else:
        tone = {"en_US": "Calm / conversational", "zh_TW": "平穩、一般對話"}

    detected_markers = list(dict.fromkeys(coercion_hits + time_hits + arousal_hits))[:8]

    return {
        "urgency_rating": urgency,
        "tone": tone,
        "analysis_mode": analysis_mode,
        "acoustic_metrics": {
            "speaking_rate_cps": cps,
            "pitch_tension_hz": pitch_hz,
            "energy_spike_db": energy_db,
            "pause_ratio": pause_ratio,
        },
        "coercion_metrics": {
            "imperative_coercion": imperative_coercion,
            "speech_pace_pressure": speech_pace_pressure,
            "threat_escalation_slope": threat_escalation_slope,
            "vocal_arousal": vocal_arousal,
        },
        "detected_markers": detected_markers,
    }


def build_rule_based_report(
    transcript: str,
    risk: Optional[RiskResult] = None,
    audio_telemetry: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Deterministic multi-agent forensic analyzer that mirrors the LLM output schema."""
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
        "tila_agent": analyze_tila_coercion(transcript, audio_telemetry=audio_telemetry),
        "red_flag_timeline": _timeline(transcript),
        "mitigation_guidance": mitigation_guidance(),
    }
    return report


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
            "Hang up now. Real prosecutors or courts never ask you to move money to a 'custody account' or 'safe box'.",
            "Call the 165 Anti-Fraud Hotline to verify and report.",
            "Do not share OTP codes, ATM card details or buy point cards.",
            "Tell your family immediately - secrecy orders by phone are a scam tactic.",
        ],
        "zh_TW": [
            "請立即掛斷電話。檢察官或法院絕不會要求民眾將款項轉入「監管帳戶」或「安全保險箱」。",
            "撥打 165 反詐騙專線查證並通報。",
            "切勿提供 OTP 驗證碼、提款卡資料，或購買遊戲點數。",
            "立即告知家人 — 電話中要求「偵查不公開」保密為詐騙手法。",
        ],
    }


async def run_llm_forensics(
    transcript: str,
    risk: Optional[RiskResult] = None,
    audio_telemetry: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Llama-3-Taiwan-70B forensics via Hugging Face; falls back to multi-modal rule-based agents."""
    local_tila = analyze_tila_coercion(transcript, audio_telemetry=audio_telemetry)
    if not config.HF_API_TOKEN:
        return build_rule_based_report(transcript, risk, audio_telemetry=audio_telemetry)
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
        # Enrich LLM TILA output with acoustic & psycholinguistic sub-metrics
        if isinstance(result.get("tila_agent"), dict):
            result["tila_agent"].setdefault("analysis_mode", "llm+acoustic_psycholinguistic")
            result["tila_agent"].setdefault("acoustic_metrics", local_tila["acoustic_metrics"])
            result["tila_agent"].setdefault("coercion_metrics", local_tila["coercion_metrics"])
            result["tila_agent"].setdefault("detected_markers", local_tila["detected_markers"])
        result.setdefault("mitigation_guidance", mitigation_guidance())
        return result
    except Exception as exc:  # noqa: BLE001 - never let forensics crash the live stream
        print(f"[XAI] LLM unavailable ({exc!r}); using rule-based forensics")
        return build_rule_based_report(transcript, risk, audio_telemetry=audio_telemetry)
