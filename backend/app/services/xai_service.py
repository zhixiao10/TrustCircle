"""Multi-agent XAI forensics (CLCA / FFLA / SEBA / TILA).

Primary path: Llama-3-Taiwan-70B on a Hugging Face Dedicated Inference Endpoint.
Fallback path: deterministic semantic + acoustic/psycholinguistic multi-agent analyzer
emitting the identical JSON schema built strictly from the actual evidence in the input.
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
1. CLCA: Authority / Institution Impersonation (地檢署, 檢察官, 刑事局, 健保局, 金管會, 法院, 監理機關, 公用事業).
2. FFLA: Financial Risk & Fund/URL Demands (監管帳戶, 安全保險箱, 匯款, ATM, 購買點數, 提供 OTP, 釣魚連結).
3. SEBA: Psychological Manipulation (偵查不公開, 恐嚇收押, 限時催繳, 隔離家屬, 誘騙回覆數字啟用連結).
4. TILA: Acoustic prosody, coercive voice tone, threat escalation slope, and urgency rating (0.0 to 1.0).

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
  "red_flag_timeline": [{"time": "#1", "speaker": "string",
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
    (r"汽燃費|燃料費|牌照稅|監理", "Motor Vehicles Office / Tax Authority", "公路監理／稅務機關（汽燃費／牌照稅）"),
    (r"遠通|eTag|ETC|通行費|停車費|罰單|罰鍰|交通違規", "Highway Toll / Traffic Violation Agency", "交通通行費／違規裁決機關"),
    (r"台電|自來水|水電費|電費|水費", "Public Utility (Power / Water Corp.)", "公用事業機構（台電／自來水）"),
    (r"包裹|快遞|郵政|海關", "Postal / Customs / Courier Service", "郵政／海關／物流快遞機構"),
    (r"發票|載具|財政部|普發", "Ministry of Finance / E-Invoice Platform", "財政稅務／電子發票平台"),
]
_BRACKET_HEADER_RX = re.compile(r"^\s*【?([^】\n]{2,14})】")
BANK_PATTERN = (r"(?:臺灣|台灣|第一|華南|彰化|兆豐|合作金庫|土地|玉山|台新|富邦|國泰世華|中國信託|永豐|聯邦|元大)"
                r"(?:商業)?(?:銀行)?|中華郵政|郵局|Bank of [A-Za-z]+")
_ACCOUNT_RX = re.compile(
    rf"(?:(?P<bank>{BANK_PATTERN})\s*)?"
    r"(?:\(?(?P<code>\d{3})\)?[\s:：-]*)?(?P<acct>\d{4}(?:-\d{3,5}){1,4}|\d{10,16})")
_URL_RX = re.compile(
    r"https?://[^\s，。]+|[a-z0-9]{3,}\s*[,，．.]\s*(?:vip|top|xyz|icu|cc|club|fun|ink|tw|com|net|org)\b",
    re.I,
)
_CATEGORY_KEYS = {"CLCA": "CLCA_IMPERSONATION", "FFLA": "FFLA_FINANCIAL", "SEBA": "SEBA_ISOLATION"}

# --- TILA Psycholinguistic & Prosodic Coercion Patterns ---
_TILA_HIGH_COERCION = re.compile(
    r"立刻|馬上|立即|現在就|必須|不准|不得|不可|禁止|否則|後果自負|聽懂了?嗎|聽清楚了?嗎|配不配合|"
    r"前繳納|前完成|逾期|欠費|未繳|停水|停電|註銷|回復\s*\d|回覆\s*\d|輸入\s*[0-9a-zA-Z]|"
    r"immediately|right now|must|do not|don't|or else|consequences|overdue",
    re.I,
)
_TILA_DIRECTIVES = re.compile(
    r"請|去|到|把|將|轉入|匯款|轉帳|提供|操作|打開|輸入|告訴|領出|提領|交給|放到|繳納|點擊|連結|查詢|回覆|回復|"
    r"transfer|send|open|enter|tell|withdraw|put|move|pay|click|reply",
    re.I,
)
_TILA_TIME_PRESSURE = re.compile(
    r"30\s*分鐘|三十分鐘|半小時|半個小時|今天內|限時|馬上|立刻|來不及|\d{2,4}[/年.-]\d{1,2}[/月.-]\d{1,2}前|前繳納|"
    r"within (30|thirty) minutes|half an hour|today|urgent|immediately",
    re.I,
)
_TILA_THREAT_AROUSAL = re.compile(
    r"拘提|拘票|收押|羈押|通緝|凍結|坐牢|判刑|洗錢|逮捕|強制執行|連累|逾期|罰鍰|徵收|停水|停電|"
    r"arrest|warrant|frozen|freeze|prison|laundering|detention|overdue|penalty",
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


def extract_bank_account(text: str) -> Optional[str]:
    m = _ACCOUNT_RX.search(text)
    if m:
        bank = (m.group("bank") or "").strip()
        code = f" ({m.group('code')})" if m.group("code") else ""
        return f"{bank}{code} {m.group('acct')}".strip()
    u = _URL_RX.search(text)
    if u:
        return u.group(0)
    return None


def analyze_tila_coercion(
    transcript: str,
    audio_telemetry: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Multi-modal TILA agent: analyzes acoustic prosody telemetry & psycholinguistic coercion."""
    clauses = _split_clauses(transcript)
    sentences = _split_sentences(transcript)
    n_clauses = max(1, len(clauses))

    coercion_hits = _TILA_HIGH_COERCION.findall(transcript)
    directive_hits = _TILA_DIRECTIVES.findall(transcript)
    time_hits = _TILA_TIME_PRESSURE.findall(transcript)
    arousal_hits = _TILA_THREAT_AROUSAL.findall(transcript)

    raw_imperative = (len(coercion_hits) * 0.34 + len(directive_hits) * 0.16) / max(1.0, n_clauses * 0.45)
    if coercion_hits:
        raw_imperative += 0.25
    imperative_coercion = round(min(1.0, raw_imperative), 2)

    staccato_clauses = sum(1 for c in clauses if 3 <= len(c) <= 14)
    staccato_ratio = staccato_clauses / n_clauses
    exclam_count = transcript.count("！") + transcript.count("!") + transcript.count("？") + transcript.count("?")

    if audio_telemetry and "speaking_rate_cps" in audio_telemetry:
        cps = float(audio_telemetry.get("speaking_rate_cps", 3.6))
        pause_ratio = float(audio_telemetry.get("pause_ratio", 0.25))
        pitch_hz = float(audio_telemetry.get("pitch_hz", 185.0))
        energy_db = float(audio_telemetry.get("energy_db", -14.0))
        analysis_mode = "acoustic_telemetry+psycholinguistic"
        has_audio = True
    else:
        cadence_boost = min(2.4, len(coercion_hits) * 0.42 + len(time_hits) * 0.55 + len(arousal_hits) * 0.30)
        cps = round(3.4 + cadence_boost + (0.35 if staccato_ratio > 0.5 and (coercion_hits or arousal_hits) else 0.0), 2)
        pause_ratio = round(max(0.08, 0.30 - cadence_boost * 0.07), 2)
        pitch_hz = round(168.0 + min(85.0, (len(arousal_hits) * 18.0 + len(coercion_hits) * 14.0)), 1)
        energy_db = round(-16.5 + min(13.5, (len(arousal_hits) * 2.8 + len(coercion_hits) * 2.2)), 1)
        analysis_mode = "psycholinguistic_prosody_model"
        has_audio = False

    cps_norm = max(0.0, min(1.0, (cps - 3.3) / 2.6))
    pause_compression = max(0.0, min(1.0, (0.30 - pause_ratio) / 0.22))
    speech_pace_pressure = round(
        min(1.0, cps_norm * 0.50 + pause_compression * 0.30 + min(0.4, len(time_hits) * 0.20)),
        2,
    )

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

    pitch_norm = max(0.0, min(1.0, (pitch_hz - 170.0) / 80.0))
    energy_norm = max(0.0, min(1.0, (energy_db - (-16.0)) / 13.0))
    lexical_arousal = min(1.0, len(arousal_hits) * 0.38 + exclam_count * 0.12)
    vocal_arousal = round(min(1.0, pitch_norm * 0.35 + energy_norm * 0.30 + lexical_arousal * 0.45), 2)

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
            "has_audio_telemetry": has_audio,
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
    """Deterministic multi-agent forensic analyzer built strictly from the actual evidence in transcript."""
    risk = risk or analyze_text(transcript)
    cats = risk.categories
    gloss = {c: [m for m in risk.matches if m["category"] == c] for c in ("CLCA", "FFLA", "SEBA")}

    target_en, target_zh = "None detected", "未偵測到"
    for rx, en, zh in _TARGETS:
        if re.search(rx, transcript, re.I):
            target_en, target_zh = en, zh
            break
    if target_zh == "未偵測到":
        header_m = _BRACKET_HEADER_RX.search(transcript)
        if header_m:
            h = header_m.group(1).strip()
            target_en, target_zh = h, h
        elif cats.get("CLCA"):
            target_en, target_zh = cats["CLCA"][0], cats["CLCA"][0]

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
        "mitigation_guidance": mitigation_guidance(transcript),
    }
    return report


def _timeline(transcript: str) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    segments = _split_sentences(transcript)
    if len(segments) <= 1 and re.search(r"[，,]", transcript):
        segments = [s.strip() for s in re.split(r"[，,]+", transcript) if s.strip()]
    seg_idx = 1
    for seg in segments:
        res = analyze_text(seg)
        if not res.matches:
            continue
        top = max(res.matches, key=lambda m: m["weight"])
        out.append({
            "time": f"#{seg_idx}",
            "speaker": top["gloss_zh"],
            "original_chinese_transcript": seg,
            "original_quote": f"{top['gloss_en']} (\"{top['term']}\")",
            "category": _CATEGORY_KEYS[top["category"]],
        })
        seg_idx += 1
    return out


def mitigation_guidance(transcript: str = "") -> Dict[str, List[str]]:
    zh: List[str] = []
    en: List[str] = []

    url_m = _URL_RX.search(transcript)
    has_link_trick = bool(re.search(r"回[覆復]\s*[0-9a-zA-Z]|輸入\s*[0-9a-zA-Z]|開始連結|啟用連結|激活連結", transcript))
    has_judicial = bool(re.search(r"地檢|檢察|法院|書記官|刑事|公安|監管|保險箱|保管箱|偵查不公開|拘提|收押", transcript))
    has_otp_or_atm = bool(re.search(r"OTP|驗證碼|密碼|點數|ATM|提款機|分期|螢幕共享", transcript, re.I))

    if url_m or has_link_trick:
        u_str = url_m.group(0) if url_m else ""
        note_zh = f"（如本訊息中的 {u_str}）" if u_str else ""
        note_en = f" (such as {u_str})" if u_str else ""
        zh.append(f"切勿點擊訊息中之非官方網址{note_zh}，亦不要依指示「回覆 1 或 Y」啟用超連結。")
        en.append(f"Do NOT click non-official links{note_en} or reply '1' / 'Y' to unlock hyperlinks in SMS.")
        zh.append("臺灣政府機關規費與稅務通知網址結尾必為「.gov.tw」（官方短碼為 111），絕不會使用 .vip、.top、.xyz 或逗號混淆網址。")
        en.append("Official Taiwan government URLs always end with '.gov.tw' (sender code 111) and never use .vip/.top/.xyz or comma-obfuscated links.")

    if has_judicial or not (url_m or has_link_trick):
        zh.append("檢警或法院絕不會透過電話、簡訊要求將存款移至「監管帳戶」、「安全保險箱」，或以「偵查不公開」要求對家屬保密。")
        en.append("Real prosecutors or courts never demand moving funds to a 'custody account' / 'safe box' or order secrecy from family.")

    if has_otp_or_atm or not (url_m or has_link_trick):
        zh.append("切勿輸入網銀帳密、提供 OTP 一次性驗證碼，或依指示匯款至不明帳戶。")
        en.append("Never enter banking credentials, share OTP verification codes, or wire funds to unknown accounts.")

    zh.append("請直接撥打 165 反詐騙諮詢專線，或自行透過官方網站／App 查證帳單與案件真偽。")
    en.append("Call the 165 Anti-Fraud Hotline or independently verify via the official government/utility app.")

    return {"en_US": en, "zh_TW": zh}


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
        from openai import AsyncOpenAI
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
        if isinstance(result.get("tila_agent"), dict):
            result["tila_agent"].setdefault("analysis_mode", "llm+acoustic_psycholinguistic")
            result["tila_agent"].setdefault("acoustic_metrics", local_tila["acoustic_metrics"])
            result["tila_agent"].setdefault("coercion_metrics", local_tila["coercion_metrics"])
            result["tila_agent"].setdefault("detected_markers", local_tila["detected_markers"])
        result.setdefault("mitigation_guidance", mitigation_guidance(transcript))
        return result
    except Exception as exc:  # noqa: BLE001
        print(f"[XAI] LLM unavailable ({exc!r}); using rule-based forensics")
        return build_rule_based_report(transcript, risk, audio_telemetry=audio_telemetry)
