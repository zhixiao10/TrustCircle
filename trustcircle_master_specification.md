# TRUSTCIRCLE SYSTEM COMPREHENSIVE TECHNICAL SPECIFICATION (ALL-IN-ONE MASTER SPECIFICATION)

### TrustCircle — Unified Multi-Agent AI System for Real-Time Omnichannel Scam Detection

* **Application Name:** TrustCircle (B2C Mobile App & Guardian Platform)

* **Mobile Framework:** Flutter 3.24+ / Dart 3.5+ (Feature-First Clean Architecture)

* **Mobile State Management:** `flutter_riverpod` (v2.5+)

* **On-Device Fast-Path Inference:** `onnxruntime_flutter` running TrustNet V55 INT8 Quantized Model (< 0.28ms latency)

* **Floating Call Overlay:** `flutter_overlay_window` (System Alert Window / Picture-in-Picture)

* **Forensic XAI LLM:** `yentinglin/Llama-3-Taiwan-70B-Instruct` served via Hugging Face Dedicated Inference Endpoints

* **Backend Stack:** FastAPI (Python 3.11+), WebSocket Real-Time Streaming, SQLAlchemy ORM

* **Database:** PostgreSQL 15+ with native `JSONB` support

* **Target Localization:** Traditional Chinese (Taiwan, `zh-TW`) & English (`en-US`)

# SECTION I: MULTILINGUAL ARCHITECTURE & LOCALIZATION (i18n)

### 1. Language Switch Touchpoints

* **Global Setting:**

  * Screen 5 (Settings): Dynamic toggle between `Traditional Chinese (Taiwan)` and `English (US)`.

  * Screen 2 (Dashboard Header): Quick switcher `🌐 EN | 繁中` at top-right.

* **Emergency Contextual Switch:**

  * Screen 4 (Multi-Agent XAI Drawer): Instant pill toggle `[ 繁中 | EN ]` allowing guardians or victims to translate forensic rationales without closing the evidence drawer.

### 2. Localization Rules & Taiwan Judicial Terminology

* **Preserving Original Evidence:** For scam interactions conducted in Taiwanese Mandarin, the UI preserves the exact Hanzi text alongside English translations to ensure judicial validity for Taiwan National Police Agency (165 Anti-Scam Hotline).

* **Mandatory Taiwan Legal Terms:**

  * `地檢署` -> Taiwan District Prosecutors Office (Never use Mainland terms like 公安局).

  * `監管帳戶` -> Asset Custody Account.

  * `偵查不公開` -> Principle of Confidential Criminal Investigation (Code of Criminal Procedure Art. 245).

  * `拘提` -> Judicial Arrest / Coercive Summons.

# SECTION II: RISK THRESHOLDS & DECISION MATRIX

| UI Score Scale | V55 Logit Threshold | Risk Disposition | Status Label (`zh-TW`) | Status Label (`en-US`) | Automated App Action | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| **0 – 29** | `< 0.28` | REJECTED | 🟢 安全 | 🟢 Safe | Silent on-device monitoring; zero UI distraction. | 
| **30 – 59** | `0.28 <= x < 0.50` | PARTIAL | 🟡 疑似風險 | 🟡 Suspicious | Warning toast; start background buffer recording & pre-analysis. | 
| **60 – 100** | `>= 0.50` | COMPLIED | 🔴 極高風險 | 🔴 High Risk | Trigger `flutter_overlay_window` HUD; single primary hang-up CTA. | 

# SECTION III: FLUTTER MOBILE ARCHITECTURE & SCREEN SPECIFICATIONS

### 1. Flutter Project Directory Layout (Feature-First Clean Architecture)

```
lib/
├── core/
│   ├── constants/
│   ├── network/ (WebSocketManager via web_socket_channel)
│   ├── theme/
│   └── localization/ (easy_localization or custom i18n)
├── features/
│   ├── on_device_ai/
│   │   ├── engine/ (OnnxInferenceEngine via onnxruntime_flutter)
│   │   └── models/ (v55_champion_quantized.onnx asset loader)
│   ├── overlay_hud/
│   │   ├── presentation/ (FloatingShieldOverlayWidget)
│   │   └── service/ (OverlayController via flutter_overlay_window)
│   ├── call_screening/
│   │   ├── presentation/ (PreCallScreeningWidget)
│   │   └── service/ (CallDetectionService via MethodChannel)
│   ├── family_shield/
│   │   ├── presentation/ (FamilyShieldDashboardView)
│   │   └── providers/ (family_shield_provider.dart)
│   └── xai_drawer/
│       ├── presentation/ (MultiAgentXaiBottomSheet)
│       └── models/ (xai_report_model.dart)
└── main.dart

```

### 2. Critical Flutter Dependencies (`pubspec.yaml`)

```
dependencies:
  flutter:
    sdk: flutter
  flutter_riverpod: ^2.5.1
  onnxruntime_flutter: ^0.2.1
  flutter_overlay_window: ^0.4.5
  web_socket_channel: ^3.0.1
  flutter_local_notifications: ^17.2.1
  audioplayers: ^6.0.0
  shared_preferences: ^2.2.3
  dio: ^5.5.0

```

### 3. Screen Specifications (B2C Experience)

#### Screen 1: Real-Time Floating Shield Overlay (`flutter_overlay_window`)

* **Behavior:** Renders over native phone dialer when Risk Score $\ge 60$.

* **Danger Mode Layout (Score: 60 - 100):**

  * Status Badge: `[ 🔴 即時防護中 / Active Protection ]`

  * Alert Title: `Critical Scam Threat Detected!`

  * Red Flag Extract: *"對方要求轉帳至監管帳戶，此為 100% 詐騙話術"*

  * Primary Button (Crimson Red `#FF1744`, Full-Width): **🛑 斷開通話並封鎖 (Hang Up & Block)**

  * Secondary Action: `[ 🚨 一鍵撥打 165 反詐專線 ]`

#### Screen 2: Omnichannel Defense Hub & Family Shield

* **Header:** Status indicator: `● 聯邦學習本機隱私保護中 (On-Device Privacy Active)` + Switcher `🌐 EN | 繁中`.

* **24h Metric Card:** Total intercepted scams across Voice Calls, SMS, and Web links.

* **Family Shield Widget:**

  * Member: `👵 媽媽的手機: 🟢 安全守護中`

  * Member: `👴 爸爸的手機: 🔴 剛攔截高風險詐騙通話`

  * Rapid Action Buttons: `[ 📞 撥打關心 (Call Dad) ]` | `[ 📢 查看報告 (View Report) ]`

#### Screen 3: Smart Call Screening & Scambaiting Center

* **Incoming Call Screen:** Displays live caller number and caller risk score (e.g. `88/100`).

* **Pre-answering Options:**

  1. `🔴 直接掛斷並封鎖 (Hang Up & Block)`

  2. `🤖 讓 AI 接聽誘捕 (Let AI Answer)`

* **Post-call Intelligence:** Triggers push notifications summarizing wasted scammer time and extracted financial coordinates.

#### Screen 4: Multi-Agent XAI Forensic Drawer

* Pull-up bottom modal displaying multi-agent evidence:

  * 🏛️ **CLCA (Authority Impersonation):** Flags fake prosecutors/police.

  * 💰 **FFLA (Financial Risk):** Identifies wire instructions and mule accounts.

  * 🎭 **SEBA (Psychological Manipulation):** Identifies artificial deadlines and secrecy orders.

  * 🧠 **TILA (Linguistic Anomaly):** Evaluates aggression and coercion metrics.

#### Screen 5: Settings & On-Device Privacy

* Real-time toggling of locale, on-device AI model weights updates, and sensor telemetry configurations.

# SECTION IV: FLUTTER CODE IMPLEMENTATION EXAMPLES

### 1. On-Device Inference Service (`lib/features/on_device_ai/engine/onnx_service.dart`)

```
import 'package:flutter/services.dart';
import 'package:onnxruntime_flutter/onnxruntime_flutter.dart';

class FastPathOnnxService {
  OrtSession? _session;
  bool _isInitialized = false;

  Future<void> initializeModel() async {
    if (_isInitialized) return;
    OrtEnv.instance.init();

    const modelPath = 'assets/models/v55_champion_quantized.onnx';
    final rawAssetFile = await rootBundle.load(modelPath);
    final bytes = rawAssetFile.buffer.asUint8List();

    final sessionOptions = OrtSessionOptions();
    _session = OrtSession.fromBuffer(bytes, sessionOptions);
    _isInitialized = true;
  }

  Future<Map<String, dynamic>> runInference(List<double> featureVector) async {
    if (!_isInitialized || _session == null) {
      throw Exception('ONNX Engine is not initialized.');
    }

    final inputShape = [1, featureVector.length];
    final inputTensor = OrtValueTensor.createTensorWithDataList(
      Float32List.fromList(featureVector),
      inputShape,
    );

    final runOptions = OrtRunOptions();
    final outputs = await _session!.runAsync(runOptions, {'input': inputTensor});
    inputTensor.release();

    final rawOutput = outputs?[0]?.value as List<List<double>>;
    final riskScore = (rawOutput[0][0] * 100).clamp(0.0, 100.0);

    return {
      'risk_score': riskScore,
      'is_danger': riskScore >= 60.0,
      'is_suspicious': riskScore >= 30.0 && riskScore < 60.0,
    };
  }

  void dispose() {
    _session?.release();
    OrtEnv.instance.release();
    _isInitialized = false;
  }
}

```

### 2. Floating Overlay Controller (`lib/features/overlay_hud/service/overlay_controller.dart`)

```
import 'package:flutter_overlay_window/flutter_overlay_window.dart';

class OverlayController {
  static Future<void> requestOverlayPermission() async {
    final isGranted = await FlutterOverlayWindow.isPermissionGranted();
    if (!isGranted) {
      await FlutterOverlayWindow.requestPermission();
    }
  }

  static Future<void> showThreatOverlay({
    required double riskScore,
    required String reasonZh,
    required String reasonEn,
  }) async {
    final isGranted = await FlutterOverlayWindow.isPermissionGranted();
    if (!isGranted) return;

    if (!await FlutterOverlayWindow.isActive()) {
      await FlutterOverlayWindow.showOverlay(
        enableDrag: false,
        overlayTitle: "TrustCircle Guard",
        overlayContent: reasonZh,
        flag: OverlayFlag.defaultFlag,
        visibility: NotificationVisibility.visibilityPublic,
        positionGravity: PositionGravity.auto,
        height: 520,
        width: WindowSize.matchParent,
      );
    }

    await FlutterOverlayWindow.shareData({
      'risk_score': riskScore,
      'reason_zh': reasonZh,
      'reason_en': reasonEn,
    });
  }

  static Future<void> closeOverlay() async {
    if (await FlutterOverlayWindow.isActive()) {
      await FlutterOverlayWindow.closeOverlay();
    }
  }
}

```

# SECTION V: BACKEND FASTAPI & HUGGING FACE FORENSICS (`main.py`)

```
import os
import json
import asyncio
from typing import Dict, Any, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks
from pydantic import BaseModel
from openai import AsyncOpenAI

app = FastAPI(
    title="TrustCircle Scam Detection Core Server",
    version="5.5.0",
    description="Fast-Path Fallback & Llama-3-Taiwan-70B Multi-Agent XAI Forensics"
)

# Hugging Face Dedicated Inference Endpoint configuration
HF_INFERENCE_ENDPOINT_URL = os.getenv(
    "HF_INFERENCE_ENDPOINT_URL",
    "https://api-inference.huggingface.co/models/yentinglin/Llama-3-Taiwan-70B-Instruct/v1"
)
HF_API_TOKEN = os.getenv("HF_API_TOKEN", "hf_default_token_placeholder")

# Hugging Face exposes an OpenAI-compatible /chat/completions route
llm_client = AsyncOpenAI(
    base_url=HF_INFERENCE_ENDPOINT_URL,
    api_key=HF_API_TOKEN
)

XAI_SYSTEM_PROMPT = """
You are the TrustCircle Multi-Agent Forensic Investigation Engine powered by Llama-3-Taiwan-70B.
Analyze the transcript and produce evidence categorized into 4 sub-agents:
1. CLCA: Authority Impersonation (地檢署, 檢察官, 刑事局, 健保局, 金管會).
2. FFLA: Financial Risk & Fund Demands (監管帳戶, 匯款, ATM, 購買點數, 提供 OTP).
3. SEBA: Psychological Manipulation (偵查不公開, 恐嚇收押, 限時 30 分鐘, 隔離家屬).
4. TILA: Coercive voice tone, threat level, and urgency rating (0.0 to 1.0).

Enforce Taiwan Traditional Chinese (zh-TW) judicial terminology.
Output MUST strictly be a JSON object conforming to this schema:
{
  "clca_agent": {
    "status": "CRITICAL" | "HIGH_RISK" | "SAFE",
    "impersonation_target": {"en_US": "string", "zh_TW": "string"},
    "detected_terms": ["string"]
  },
  "ffla_agent": {
    "status": "CRITICAL" | "HIGH_RISK" | "SAFE",
    "requested_actions": {"en_US": ["string"], "zh_TW": ["string"]},
    "detected_bank_account": "string"
  },
  "seba_agent": {
    "status": "CRITICAL" | "HIGH_RISK" | "SAFE",
    "tactics_used": {"en_US": ["string"], "zh_TW": ["string"]}
  },
  "tila_agent": {
    "urgency_rating": float,
    "tone": {"en_US": "string", "zh_TW": "string"}
  },
  "red_flag_timeline": [
    {
      "time": "00:00",
      "speaker": "Scammer",
      "original_chinese_transcript": "string",
      "original_quote": "string",
      "category": "CLCA_IMPERSONATION" | "FFLA_FINANCIAL" | "SEBA_ISOLATION"
    }
  ]
}
"""

async def run_async_multi_agent_forensics(session_code: str, transcript: str):
    """Executes asynchronous forensic inference via Hugging Face Endpoint."""
    try:
        response = await llm_client.chat.completions.create(
            model="yentinglin/Llama-3-Taiwan-70B-Instruct",
            messages=[
                {"role": "system", "content": XAI_SYSTEM_PROMPT},
                {"role": "user", "content": f"Transcript to analyze:\n{transcript}"}
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=1500
        )
        xai_result = json.loads(response.choices[0].message.content)
        print(f"✅ [HuggingFace XAI] Forensic evaluation completed for {session_code}")
        return xai_result
    except Exception as e:
        print(f"❌ [HuggingFace XAI Error] {session_code}: {e}")
        return None

@app.websocket("/ws/v1/stream-detect")
async def websocket_stream_detect(websocket: WebSocket):
    await websocket.accept()
    session_code = "TC-SESSION-ACTIVE"
    try:
        while True:
            payload = await websocket.receive_json()
            transcript_chunk = payload.get("transcript", "")
            
            # Fast-path detection (< 0.28ms fallback)
            risk_score = 88.5 if "監管帳戶" in transcript_chunk or "地檢署" in transcript_chunk else 12.0
            
            # Push real-time alert back to Flutter client
            await websocket.send_json({
                "type": "FAST_PATH_SIGNAL",
                "session_code": session_code,
                "data": {
                    "risk_score": risk_score,
                    "risk_level": "HIGH_RISK_DANGER" if risk_score >= 60.0 else "SAFE",
                    "ui_color": "#FF1744" if risk_score >= 60.0 else "#00E676"
                }
            })
            
            # Trigger heavy Llama-3-Taiwan-70B analysis in background
            if risk_score >= 60.0:
                asyncio.create_task(run_async_multi_agent_forensics(session_code, transcript_chunk))
    except WebSocketDisconnect:
        print(f"🔌 WebSocket client disconnected: {session_code}")

```

# SECTION VI: POSTGRESQL DATABASE SCHEMA (DDL)

```
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Users and preferred languages
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    phone_number VARCHAR(20) UNIQUE NOT NULL,
    display_name VARCHAR(100) NOT NULL,
    preferred_language VARCHAR(10) DEFAULT 'zh-TW',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Family Shield Links (Guardian -> Ward)
CREATE TABLE family_relationships (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    guardian_id UUID REFERENCES users(id) ON DELETE CASCADE,
    ward_id UUID REFERENCES users(id) ON DELETE CASCADE,
    relationship_type VARCHAR(50) NOT NULL,
    alert_on_danger BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Detection sessions
CREATE TABLE detection_sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_code VARCHAR(64) UNIQUE NOT NULL,
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    channel VARCHAR(30) NOT NULL,
    risk_score NUMERIC(5, 2) NOT NULL,
    risk_level VARCHAR(20) NOT NULL,
    quick_snippet JSONB NOT NULL,
    is_intercepted BOOLEAN DEFAULT FALSE,
    scambaiting_activated BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 4. Multi-Agent XAI Forensic Reports (from Llama-3-Taiwan-70B)
CREATE TABLE xai_reports (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID REFERENCES detection_sessions(id) ON DELETE CASCADE,
    clca_data JSONB NOT NULL,
    ffla_data JSONB NOT NULL,
    seba_data JSONB NOT NULL,
    tila_data JSONB NOT NULL,
    red_flag_timeline JSONB NOT NULL,
    mitigation_guidance JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 5. Scambaiting intelligence output
CREATE TABLE scambaiting_intel (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID REFERENCES detection_sessions(id) ON DELETE CASCADE,
    stalled_duration_seconds INT DEFAULT 0,
    turns_count INT DEFAULT 0,
    extracted_bank_name VARCHAR(100),
    extracted_account_number VARCHAR(100),
    extracted_url TEXT,
    reported_to_165 BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

```

# SECTION VII: STANDARDIZED API PAYLOAD CONTRACT (JSON)

```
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
    "session_id": "TC-20261012-8871",
    "channel": "VOICE_CALL",
    "timestamp": "2026-10-12T15:54:08Z",
    "user_id": "USER-TAICHUNG-01",
    "family_shield_linked": true,
    "protected_family_member": {
      "relationship": "FATHER",
      "display_name": {
        "en_US": "Mr. Chen (Father)",
        "zh_TW": "陳爸爸"
      },
      "phone": "+886 912 *** 456"
    }
  },
  "fast_path_evaluation": {
    "overall_risk_score": 92.4,
    "ui_risk_level": "HIGH_RISK_DANGER",
    "ui_color_code": "#FF1744",
    "inference_latency_ms": 0.22,
    "quick_snippet": {
      "en_US": "Demanding fund transfer to custody account",
      "zh_TW": "假冒地檢署要求資金監管"
    }
  },
  "multi_agent_xai_report": {
    "clca_agent": {
      "status": "CRITICAL",
      "impersonation_target": {
        "en_US": "District Prosecutor's Office",
        "zh_TW": "臺灣臺中地方檢察署"
      },
      "detected_terms": ["地檢署", "檢察官", "監管帳戶", "拘提"]
    },
    "ffla_agent": {
      "status": "HIGH_RISK",
      "requested_actions": {
        "en_US": ["Wire transfer all deposits to designated custody account"],
        "zh_TW": ["將現有存款全數轉入法院公證監管帳戶"]
      },
      "detected_bank_account": "Bank of Taiwan (004) 9920-1123-4567"
    },
    "seba_agent": {
      "status": "HIGH_RISK",
      "tactics_used": {
        "en_US": ["30-minute urgent arrest threat", "Strict secrecy order under Art. 245"],
        "zh_TW": ["限期 30 分鐘內辦理否則拘提", "以偵查不公開為由恐嚇不得告知子女"]
      }
    },
    "tila_agent": {
      "urgency_rating": 0.98,
      "tone": {
        "en_US": "Highly aggressive & coercive",
        "zh_TW": "高度高壓且具威脅性"
      }
    }
  },
  "red_flag_timeline": [
    {
      "time": "00:42",
      "speaker": "Scammer",
      "original_chinese_transcript": "我是臺中地檢署林檢察官，你的帳戶涉及跨國洗錢案，現在要凍結你的資產。",
      "original_quote": "This is Prosecutor Lin from Taichung District Prosecutors Office. Your account is tied to international money laundering and requires asset freezing.",
      "category": "CLCA_IMPERSONATION"
    },
    {
      "time": "01:25",
      "speaker": "Scammer",
      "original_chinese_transcript": "請立刻至網銀匯款到指定的公正監管帳號，否則我們半小時內核發拘票。",
      "original_quote": "Immediately transfer funds to the designated official custody account, or an arrest warrant will be issued within 30 minutes.",
      "category": "FFLA_FINANCIAL"
    }
  ]
}

```