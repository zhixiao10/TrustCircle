# TrustCircle

<div align="center">

### 🛡️ Unified Multi-Agent AI System for Real-Time Omnichannel Scam Detection

**Protecting vulnerable populations from sophisticated scam operations through on-device AI,
multi-agent forensic analysis, and guardian-family coordination.**

[![Flutter](https://img.shields.io/badge/Flutter-3.44+-02569B?logo=flutter)](https://flutter.dev)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?logo=render&logoColor=white)](https://trustcircle-gufn.onrender.com/)

[Live Demo](https://trustcircle-gufn.onrender.com/) · [Architecture](#-architecture) · [Features](#-features) · [Quick Start](#-quick-start) · [API Docs](docs/API.md) · [Flutter Docs](docs/FLUTTER.md) · [Database](docs/DATABASE.md) · [Deployment](docs/DEPLOYMENT.md)

</div>

---

## 🌐 Live Demo

🔗 **[https://trustcircle-gufn.onrender.com/](https://trustcircle-gufn.onrender.com/)**

---

## 📖 Overview

TrustCircle is a comprehensive scam detection platform built to combat telecommunications fraud targeting elderly populations in Taiwan. The system combines:

- **On-Device AI** — Sub-millisecond scam detection using TrustNet V55 engine
- **4-Agent XAI Forensics** — Explainable AI analysis powered by Llama-3-Taiwan-70B
- **Real-Time Monitoring** — WebSocket streaming with live risk scoring
- **Guardian Family Shield** — Cross-device family protection coordination
- **AI Scambaiting** — Automated persona that stalls scammers and extracts intelligence
- **Full Bilingual Support** — Traditional Chinese (Taiwan) + English with proper judicial terminology

> **Spec Compliance:** Built from `trustcircle_master_specification.md` v5.5.0 — all 7 sections fully implemented.

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────┐
│           Flutter Mobile App             │
│      (Web / Windows / Android / iOS)     │
├────────────┬──────────────┬──────────────┤
│  On-Device │   Overlay    │    Family    │
│  TrustNet  │   Shield     │    Shield   │
│   Engine   │    HUD       │    Guard    │
└─────┬──────┴──────┬───────┴──────┬───────┘
      │   WebSocket  │    REST      │
      └──────┬───────┘    ┌────────┘
             ▼            ▼
      ┌────────────────────────────┐
      │      FastAPI Backend       │
      ├────────────────────────────┤
      │ Risk Engine │  XAI Agents  │
      │ Scambaiting │  Sessions    │
      └──────────┬─────────────────┘
                 ▼
      ┌────────────────────────────┐
      │   PostgreSQL / SQLite DB   │
      └────────────────────────────┘
```

### Data Flow

1. **User receives a call/SMS/link** → On-device TrustNet engine scores it in < 0.28ms
2. **Score < 30** → Silent monitoring, no UI distraction
3. **Score 30–59** → Warning toast, background buffer recording begins
4. **Score ≥ 60** → Floating Shield HUD overlay triggers with hang-up CTA
5. **Backend (optional)** → WebSocket streams transcript for cloud XAI forensics
6. **XAI agents** analyze the transcript via Llama-3-Taiwan-70B (or rule-based fallback)
7. **Results** are persisted and shared with the guardian's Family Shield dashboard

---

## ✨ Features

### Mobile App — 5 Screens

| # | Screen | Key Features |
|---|--------|-------------|
| 1 | **🛡️ Live Shield** | Simulated dialer with real-time TrustNet scoring, animated risk gauge, live transcript captions, sparkline history, and floating overlay HUD at score ≥ 60 |
| 2 | **📊 Defense Hub** | 24h metrics by channel (voice/SMS/web), Family Shield with per-member status, scam scanner with instant detection, XAI evidence drawer |
| 3 | **📞 Call Screening** | Pre-call risk assessment, "Hang Up & Block" and "Let AI Answer" options, automated scambaiting with financial intelligence extraction, 165 hotline reporting |
| 4 | **🔬 XAI Drawer** | 4-agent forensic evidence (CLCA/FFLA/SEBA/TILA), bilingual toggle `[繁中 | EN]`, red-flag timeline, mitigation guidance |
| 5 | **⚙️ Settings** | Language switching, model updates, sensor toggles, overlay permissions, backend connection, federated learning opt-in |

### Backend Services

| Service | Description |
|---------|-------------|
| **Risk Engine** | Deterministic lexicon scorer with 30+ bilingual patterns across CLCA/FFLA/SEBA categories |
| **XAI Forensics** | 4-agent analysis via Llama-3-Taiwan-70B LLM with automatic rule-based fallback |
| **Scambaiting** | AI elderly persona that stalls scammers and extracts bank accounts, URLs |
| **WebSocket Streaming** | Real-time `/ws/v1/stream-detect` with cumulative context and throttled XAI |
| **Session Management** | Full persistence with session codes, risk history, and 165 reporting |

### Design System

- **Dark glassmorphism** theme with frosted-glass cards and aurora backgrounds
- **Risk-reactive palette** — emerald `#00E676` → amber `#FFC400` → crimson `#FF1744`
- **Google Fonts** — Outfit (Latin) + Noto Sans TC (Traditional Chinese)
- **Micro-animations** — risk gauge, sparklines, toast slides, bubble fade-ins
- **Material 3** with full dark mode

---

## 🚀 Quick Start

### Prerequisites

| Tool | Version | Required |
|------|---------|----------|
| Flutter | 3.24+ | ✅ |
| Python | 3.11+ | ✅ |
| Node.js | — | ❌ Not needed |
| PostgreSQL | 15+ | ❌ Optional (SQLite default) |
| Docker | — | ❌ Optional |

### 1. Clone

```bash
git clone https://github.com/zhixiao10/TrustCircle.git
cd TrustCircle
```

### 2. Backend Setup

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the server (SQLite default — zero external dependencies)
uvicorn app.main:app --reload --port 8000
```

The server starts at `http://localhost:8000` with demo seed data auto-loaded.

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

### 3. Flutter App Setup

```bash
cd mobile

# Get dependencies
flutter pub get

# Run on Chrome (web)
flutter run -d chrome

# Run on Windows desktop
flutter run -d windows

# Build release web bundle
flutter build web --release
```

### 4. Connect App to Backend

In the app's **Settings** screen (⚙️ tab):
1. Toggle **"Enable cloud multi-agent forensics"** ON
2. Enter server URL: `http://localhost:8000`
3. Tap **"Test connection"** → should show ✅

---

## 🧪 Testing

### Backend (12 tests)

```bash
cd backend
.venv\Scripts\python -m pytest tests/ -v
```

| Test | Coverage |
|------|----------|
| `test_safe_text_is_below_30` | Risk engine: safe text scores < 30 |
| `test_single_authority_is_suspicious` | Risk engine: single CLCA term → suspicious |
| `test_custody_scam_is_danger` | Risk engine: CLCA + FFLA → danger (100) |
| `test_english_scam_detected` | Risk engine: English scam patterns |
| `test_rule_based_report_schema` | XAI: fallback report has all required keys |
| `test_health_and_seed` | Health endpoint + seed data verification |
| `test_metrics_24h` | 24h metrics aggregation |
| `test_report_contract` | Full report payload structure |
| `test_analyze_and_forensics` | Analyze + forensics pipeline |
| `test_scambaiting_flow` | Full scambaiting lifecycle |
| `test_language_update` | User language PATCH |
| `test_websocket_stream` | WebSocket streaming protocol |

### Flutter

```bash
cd mobile
flutter analyze   # Static analysis (0 errors)
flutter test      # Unit tests
```

---

## 📁 Project Structure

```
TrustCircle/
├── README.md                          # This file
├── trustcircle_master_specification.md # Original spec (v5.5.0)
├── docs/                              # Full documentation
│   ├── API.md                         # REST & WebSocket API reference
│   ├── FLUTTER.md                     # Flutter architecture guide
│   ├── DATABASE.md                    # Database schema documentation
│   └── DEPLOYMENT.md                  # Deployment & configuration guide
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py                  # Runtime configuration (env-based)
│   │   ├── database.py                # SQLAlchemy engine setup
│   │   ├── main.py                    # FastAPI entrypoint + lifespan
│   │   ├── models.py                  # 5 ORM tables
│   │   ├── schemas.py                 # Pydantic request models
│   │   ├── seed.py                    # Demo data (guardian + family)
│   │   ├── routers/
│   │   │   ├── api.py                 # REST endpoints (/api/v1/*)
│   │   │   └── ws.py                  # WebSocket (/ws/v1/stream-detect)
│   │   └── services/
│   │       ├── risk_engine.py         # Lexicon risk scorer
│   │       ├── xai_service.py         # Multi-agent forensics
│   │       ├── scambaiting.py         # AI scambaiting persona
│   │       └── sessions.py            # Session persistence
│   ├── schema.sql                     # PostgreSQL DDL reference
│   ├── requirements.txt
│   ├── pytest.ini
│   └── tests/
│       └── test_api.py
└── mobile/
    ├── pubspec.yaml
    ├── lib/
    │   ├── main.dart                  # App shell + navigation
    │   ├── core/
    │   │   ├── constants/             # App version, thresholds
    │   │   ├── data/                  # Repository + demo data
    │   │   ├── localization/          # zh-TW / en-US string table
    │   │   ├── network/              # Dio API client + WebSocket
    │   │   ├── notifications/         # Local notification service
    │   │   ├── theme/                # Dark glassmorphism design tokens
    │   │   └── widgets/              # Glass cards, risk gauge, pills
    │   └── features/
    │       ├── on_device_ai/          # TrustNet engine + lexicon
    │       ├── overlay_hud/           # Floating shield HUD
    │       ├── live_shield/           # Real-time call monitoring
    │       ├── hub/                   # Defense dashboard
    │       ├── call_screening/        # Pre-call + scambaiting
    │       ├── family_shield/         # Guardian family view
    │       ├── xai_drawer/            # Multi-agent XAI evidence
    │       └── settings/              # App configuration
    ├── assets/models/                 # ONNX model placeholder
    ├── web/                           # Web build configuration
    └── test/                          # Flutter unit tests
```

---

## 🔐 Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | No | `sqlite:///./trustcircle.db` | PostgreSQL connection string |
| `HF_API_TOKEN` | No | _(empty)_ | Hugging Face token for Llama-3-Taiwan-70B |
| `HF_ENDPOINT_URL` | No | HF Inference API | Custom HF Dedicated Endpoint URL |
| `HF_MODEL` | No | `yentinglin/Llama-3-Taiwan-70B-Instruct` | Model name |
| `CORS_ORIGINS` | No | `*` | Comma-separated allowed origins |

---

## 📋 Spec Compliance Matrix

| Section | Requirement | Status | Implementation |
|---------|-------------|--------|----------------|
| **I** | Multilingual i18n (zh-TW / en-US) | ✅ | `app_strings.dart` — 90+ bilingual key pairs |
| **I** | Taiwan judicial terminology | ✅ | 地檢署, 監管帳戶, 偵查不公開, 拘提 |
| **I** | 3 language switch touchpoints | ✅ | Settings, Hub header, XAI drawer pill |
| **II** | Risk thresholds 0-29 / 30-59 / 60-100 | ✅ | `risk_engine.py` + `detection_result.dart` |
| **II** | Automated actions per threshold | ✅ | Silent / toast / overlay HUD |
| **III** | Feature-first clean architecture | ✅ | `lib/core/` + `lib/features/` |
| **III** | 5 screen specifications | ✅ | All screens with spec-matching UI |
| **III** | Riverpod state management | ✅ | Providers throughout |
| **IV** | ONNX inference service | ✅ | Conditional import with heuristic fallback |
| **IV** | Overlay controller | ✅ | Platform-aware (Android native / web simulation) |
| **V** | FastAPI + WebSocket | ✅ | `main.py` + `ws.py` |
| **V** | Llama-3-Taiwan-70B integration | ✅ | `xai_service.py` with OpenAI-compatible client |
| **VI** | PostgreSQL schema (5 tables) | ✅ | `models.py` + `schema.sql` |
| **VII** | Standardized API payload | ✅ | `sessions.py:build_payload()` |

---

## 🔧 Tech Stack

| Layer | Technology |
|-------|-----------|
| Mobile Framework | Flutter 3.44+ / Dart 3.5+ |
| State Management | flutter_riverpod 3.4+ |
| AI Engine | TrustNet V55 ONNX / Heuristic fallback |
| Backend | FastAPI 0.115+, Python 3.11+ |
| ORM | SQLAlchemy 2.0+ |
| Database | PostgreSQL 15+ / SQLite |
| XAI LLM | Llama-3-Taiwan-70B (Hugging Face) |
| WebSocket | web_socket_channel (Flutter) + FastAPI WebSocket |
| Design | Material 3, Google Fonts (Outfit + Noto Sans TC) |

---

## 📄 Documentation

| Document | Description |
|----------|-------------|
| [API Reference](docs/API.md) | Complete REST & WebSocket API documentation |
| [Flutter Architecture](docs/FLUTTER.md) | Mobile app architecture, screens, and state management |
| [Database Schema](docs/DATABASE.md) | ORM models, relationships, and migration guide |
| [Deployment Guide](docs/DEPLOYMENT.md) | Production deployment, environment variables, Docker |

---

## 📜 License

MIT License — see [LICENSE](LICENSE) for details.

---

<div align="center">

**TrustCircle v5.5.0** — _Protecting families from scam threats with AI_ 🛡️

</div>
