# TrustCircle API Reference

> **Base URL:** `http://localhost:8000`
> **API Version:** v5.5.0
> **Interactive Docs:** `/docs` (Swagger UI) or `/redoc` (ReDoc)

---

## Table of Contents

- [Authentication](#authentication)
- [Health Check](#health-check)
- [Scam Analysis](#scam-analysis)
- [Sessions & Reports](#sessions--reports)
- [Metrics](#metrics)
- [Family Shield](#family-shield)
- [Users](#users)
- [Scambaiting](#scambaiting)
- [Configuration](#configuration)
- [WebSocket: Real-Time Stream Detection](#websocket-real-time-stream-detection)

---

## Authentication

Currently the API does not enforce authentication. In production, add a bearer token
middleware or API-key header check in `app/main.py`.

---

## Health Check

### `GET /health`

Returns server status and version.

**Response:**
```json
{
  "status": "ok",
  "version": "5.5.0"
}
```

---

## Scam Analysis

### `POST /api/v1/analyze`

Fast-path scam risk evaluation of a transcript, SMS, or URL text.

**Request Body:**
```json
{
  "transcript": "你好，我是地檢署的檢察官，你的帳戶涉嫌洗錢",
  "channel": "VOICE_CALL",
  "user_id": "uuid (optional)",
  "session_code": "string (optional)",
  "persist": false
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `transcript` | string | ✅ | Text to analyze (1–20,000 chars) |
| `channel` | string | ❌ | `VOICE_CALL`, `SMS`, or `WEB_LINK` (default: `VOICE_CALL`) |
| `user_id` | UUID | ❌ | User ID for persistence |
| `session_code` | string | ❌ | Custom session code |
| `persist` | boolean | ❌ | Whether to save to database (default: `false`) |

**Response:**
```json
{
  "session_code": "TC-20261012-4821",
  "fast_path_evaluation": {
    "overall_risk_score": 100.0,
    "ui_risk_level": "HIGH_RISK_DANGER",
    "disposition": "COMPLIED",
    "ui_color_code": "#FF1744",
    "inference_latency_ms": 0.041,
    "quick_snippet": {
      "en_US": "Demanding fund transfer to custody account",
      "zh_TW": "假冒地檢署要求資金監管"
    },
    "reason": {
      "en_US": "The caller demands a transfer to a 'custody account' - this is 100% a scam script.",
      "zh_TW": "對方要求轉帳至監管帳戶，此為 100% 詐騙話術"
    },
    "categories": {
      "CLCA": ["地檢署", "檢察官", "洗錢"],
      "FFLA": ["監管帳戶"]
    }
  }
}
```

### Risk Score Interpretation

| Score Range | Risk Level | Disposition | Color | Action |
|-------------|-----------|-------------|-------|--------|
| 0–29 | `SAFE` | `REJECTED` | `#00E676` | Silent monitoring |
| 30–59 | `SUSPICIOUS` | `PARTIAL` | `#FFC400` | Warning toast |
| 60–100 | `HIGH_RISK_DANGER` | `COMPLIED` | `#FF1744` | Overlay HUD + 165 CTA |

---

## Sessions & Reports

### `POST /api/v1/sessions/{code}/forensics`

Run multi-agent XAI forensic analysis on a session.

**Path Parameters:**
- `code` — Session code (e.g., `TC-20261012-4821`)

**Request Body:**
```json
{
  "transcript": "Full call transcript text..."
}
```

**Response:** Full standardized payload (see [Payload Contract](#standardized-payload-contract)).

### `GET /api/v1/sessions/{code}/report`

Retrieve a previously stored session report.

**Response:** Full standardized payload.

### `GET /api/v1/sessions`

List sessions for a user.

**Query Parameters:**
- `user_id` (UUID, required) — User to query
- `limit` (int, optional) — Max results (default: 50, max: 200)

**Response:**
```json
[
  {
    "session_code": "TC-20261012-4821",
    "channel": "VOICE_CALL",
    "risk_score": 92.4,
    "risk_level": "HIGH_RISK_DANGER",
    "quick_snippet": {"en_US": "...", "zh_TW": "..."},
    "is_intercepted": true,
    "created_at": "2026-10-12T15:54:08Z"
  }
]
```

---

## Metrics

### `GET /api/v1/metrics/24h`

Get 24-hour detection metrics aggregated by channel.

**Query Parameters:**
- `user_id` (UUID, required)

**Response:**
```json
{
  "total": 7,
  "intercepted": 2,
  "by_channel": {
    "VOICE_CALL": 3,
    "SMS": 2,
    "WEB_LINK": 2
  }
}
```

---

## Family Shield

### `GET /api/v1/family/{guardian_id}`

Get family overview for a guardian user.

**Response:**
```json
[
  {
    "ward_id": "uuid",
    "display_name": "媽媽的手機",
    "relationship": "MOTHER",
    "alert_on_danger": true,
    "latest_score": 12.0,
    "latest_level": "SAFE",
    "latest_snippet": {"en_US": "...", "zh_TW": "..."},
    "total_sessions_24h": 3
  }
]
```

---

## Users

### `GET /api/v1/users/{user_id}`

Get user details.

**Response:**
```json
{
  "id": "uuid",
  "display_name": "守護者",
  "phone_number": "+886 912 345 678",
  "preferred_language": "zh-TW"
}
```

### `PATCH /api/v1/users/{user_id}/language`

Update user's preferred language.

**Request Body:**
```json
{
  "preferred_language": "en-US"
}
```

---

## Scambaiting

### `POST /api/v1/scambaiting/start`

Initialize a scambaiting session.

**Request Body:**
```json
{
  "user_id": "uuid",
  "caller_number": "+886 2 2345 6789",
  "session_code": "string (optional)"
}
```

**Response:**
```json
{
  "session_code": "TC-20261012-4821",
  "opening": {
    "zh_TW": "喔喔，檢察官你說什麼？我耳朵不太好，可以再說一次嗎？",
    "en_US": "Oh, Prosecutor, what did you say? My hearing is poor - could you repeat that?"
  }
}
```

### `POST /api/v1/scambaiting/{code}/turn`

Submit a scammer message and get the AI's elderly-persona reply.

**Request Body:**
```json
{
  "scammer_text": "你必須立刻到台灣銀行 (004) 9920-1123-4567 轉帳",
  "elapsed_seconds": 45
}
```

**Response:**
```json
{
  "ai_reply": {
    "zh_TW": "我要找老花眼鏡，等我一下喔⋯⋯你剛剛說要轉去哪個帳戶？",
    "en_US": "Let me find my reading glasses... which account did you say to transfer to?"
  },
  "intel": {
    "stalled_seconds": 45,
    "turns": 1,
    "bank": "台灣銀行",
    "account": "(004) 9920-1123-4567",
    "url": null,
    "reported": false
  }
}
```

### `GET /api/v1/scambaiting/{code}/summary`

Get intelligence summary for a completed scambaiting session.

### `POST /api/v1/scambaiting/{code}/report-165`

Mark the session as reported to the 165 Anti-Fraud Hotline.

---

## Configuration

### `GET /api/v1/config`

Get server configuration (public, no secrets).

**Response:**
```json
{
  "version": "5.5.0",
  "danger_threshold": 60.0,
  "suspicious_threshold": 30.0,
  "xai_engine": "rule-based-offline"
}
```

### `GET /api/v1/demo/context`

Get demo seed user IDs for testing.

**Response:**
```json
{
  "guardian_id": "uuid",
  "mom_id": "uuid",
  "dad_id": "uuid"
}
```

---

## WebSocket: Real-Time Stream Detection

### `WS /ws/v1/stream-detect`

Real-time bidirectional stream for live call monitoring. The server accumulates transcript chunks into a growing buffer so that each scored frame has full conversation context.

#### Client → Server Frame

```json
{
  "transcript": "你好，我是地檢署的檢察官",
  "user_id": "uuid (optional)",
  "channel": "VOICE_CALL",
  "session_code": "string (optional)",
  "reset": false
}
```

| Field | Type | Description |
|-------|------|-------------|
| `transcript` | string | New transcript chunk to append to buffer |
| `user_id` | UUID | User ID for persistence (optional) |
| `channel` | string | Channel type (default: `VOICE_CALL`) |
| `session_code` | string | Session identifier (auto-generated if omitted) |
| `reset` | boolean | If `true`, clears the accumulated buffer |

#### Server → Client: Fast-Path Signal

Sent immediately after every client frame:

```json
{
  "type": "FAST_PATH_SIGNAL",
  "session_code": "TC-20261012-4821",
  "data": {
    "risk_score": 88.5,
    "risk_level": "HIGH_RISK_DANGER",
    "ui_color": "#FF1744",
    "quick_snippet": {
      "en_US": "Demanding fund transfer to custody account",
      "zh_TW": "假冒地檢署要求資金監管"
    },
    "reason": {
      "en_US": "...",
      "zh_TW": "..."
    },
    "inference_latency_ms": 0.05
  }
}
```

#### Server → Client: XAI Report

Sent asynchronously when a danger-level transcript triggers full forensic analysis (throttled to at most one every 10 seconds):

```json
{
  "type": "XAI_REPORT",
  "session_code": "TC-20261012-4821",
  "data": {
    "engine": "rule-based-offline",
    "clca_agent": { "..." },
    "ffla_agent": { "..." },
    "seba_agent": { "..." },
    "tila_agent": { "..." },
    "red_flag_timeline": [ "..." ],
    "mitigation_guidance": { "..." }
  }
}
```

#### Connection Lifecycle

```
Client                         Server
  |--- WebSocket CONNECT ------->|
  |<-- 101 Upgrade --------------|
  |                              |
  |--- transcript chunk 1 ------>|
  |<-- FAST_PATH_SIGNAL ---------|
  |                              |
  |--- transcript chunk 2 ------>|
  |<-- FAST_PATH_SIGNAL ---------|
  |<-- XAI_REPORT (async) -------|  (if score >= 60)
  |                              |
  |--- {reset: true} ----------->|  (clear buffer)
  |                              |
  |--- CLOSE ------------------->|
```

---

## Standardized Payload Contract

The full session report payload follows the spec Section VII format:

```json
{
  "app_metadata": {
    "app_name": "TrustCircle",
    "version": "v5.5.0",
    "mobile_framework": "Flutter 3.24+ (Dart 3.5+)",
    "edge_model": "TrustNet-V55-Quantized-INT8",
    "cloud_xai_model": "yentinglin/Llama-3-Taiwan-70B-Instruct (HuggingFace)",
    "active_language": "zh_TW"
  },
  "session_payload": {
    "session_id": "TC-20261012-4821",
    "channel": "VOICE_CALL",
    "timestamp": "2026-10-12T15:54:08Z",
    "user_id": "uuid",
    "risk_score": 92.4,
    "risk_level": "HIGH_RISK_DANGER",
    "is_intercepted": true,
    "scambaiting_activated": false
  },
  "fast_path_evaluation": {
    "overall_risk_score": 92.4,
    "ui_risk_level": "HIGH_RISK_DANGER",
    "ui_color_code": "#FF1744",
    "quick_snippet": {
      "en_US": "Demanding fund transfer to custody account",
      "zh_TW": "假冒地檢署要求資金監管"
    }
  },
  "multi_agent_xai_report": {
    "clca_agent": {
      "status": "CRITICAL",
      "impersonation_target": {
        "en_US": "District Prosecutors Office",
        "zh_TW": "地方檢察署"
      },
      "detected_terms": ["地檢署", "檢察官"]
    },
    "ffla_agent": {
      "status": "HIGH_RISK",
      "requested_actions": {
        "en_US": ["Wire transfer demand"],
        "zh_TW": ["匯款"]
      },
      "detected_bank_account": "Bank of Taiwan (004) 9920-1123-4567"
    },
    "seba_agent": {
      "status": "HIGH_RISK",
      "tactics_used": {
        "en_US": ["Confidential-investigation secrecy order"],
        "zh_TW": ["偵查不公開"]
      }
    },
    "tila_agent": {
      "urgency_rating": 0.92,
      "tone": {
        "en_US": "Highly aggressive & coercive",
        "zh_TW": "高度高壓且具威脅性"
      }
    },
    "red_flag_timeline": [
      {
        "time": "00:42",
        "speaker": "Scammer",
        "original_chinese_transcript": "...",
        "original_quote": "...",
        "category": "CLCA_IMPERSONATION"
      }
    ],
    "mitigation_guidance": {
      "en_US": ["Hang up now...", "Call 165...", "..."],
      "zh_TW": ["請立即掛斷電話...", "撥打 165...", "..."]
    }
  }
}
```

---

## XAI Agent Reference

### CLCA — Authority Impersonation Agent (公權力冒充偵測)

Detects impersonation of government agencies. Key terms monitored:

| Term | Weight | English |
|------|--------|---------|
| 地檢署 / 地方檢察署 | 30 | District Prosecutors Office |
| 檢察官 | 25 | Prosecutor |
| 刑事局 | 25 | Criminal Investigation Bureau |
| 健保局 / 健保署 | 15 | National Health Insurance Admin |
| 金管會 | 20 | Financial Supervisory Commission |
| 公安局 | 30 | Mainland-style (non-Taiwan) |
| 洗錢 | 25 | Money laundering |
| 通緝 | 25 | Wanted notice |

### FFLA — Financial Risk Agent (金流風險偵測)

Detects financial demands and fund transfer instructions:

| Term | Weight | English |
|------|--------|---------|
| 監管帳戶 | 40 | Asset custody account |
| OTP / 驗證碼 | 30 | One-time password demand |
| 購買點數 | 30 | Point-card purchase |
| 提款卡 / 金融卡密碼 | 25 | Bank card disclosure |
| 凍結 | 20 | Asset freeze threat |
| ATM / 提款機 | 18 | ATM operation |
| 匯款 / 轉帳 | 15 | Wire/fund transfer |

### SEBA — Psychological Manipulation Agent (心理操控偵測)

Detects social engineering and coercion tactics:

| Term | Weight | English |
|------|--------|---------|
| 偵查不公開 | 30 | CCP Art. 245 secrecy order |
| 不得告知 / 不要告訴 | 30 | Family isolation |
| 拘提 / 拘票 / 收押 | 25 | Arrest threat |
| 30分鐘 / 半小時 | 20 | Artificial deadline |
| 保密 | 18 | Secrecy demand |
| 限時 / 立即 | 8 | Urgency pressure |

### TILA — Linguistic Anomaly Agent (語言異常偵測)

Computes urgency rating (0.0–1.0) and classifies tone:

| Urgency | Tone (zh-TW) | Tone (en-US) |
|---------|-------------|-------------|
| ≥ 0.80 | 高度高壓且具威脅性 | Highly aggressive & coercive |
| ≥ 0.50 | 施壓且具催促性 | Pressuring and insistent |
| ≥ 0.25 | 略帶急迫 | Mildly urgent |
| < 0.25 | 平穩、一般對話 | Calm / conversational |

---

## Error Responses

All error responses follow this format:

```json
{
  "detail": "Error message string"
}
```

| Status | Meaning |
|--------|---------|
| 404 | Resource not found (session, user) |
| 409 | Conflict (e.g., scambaiting not started) |
| 422 | Validation error (invalid request body) |
