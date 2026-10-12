# TrustCircle

**Unified Multi-Agent AI System for Real-Time Omnichannel Scam Detection**

> Protecting vulnerable populations from sophisticated scam operations through on-device AI,
> multi-agent forensic analysis, and guardian-family coordination — with full bilingual
> support for Traditional Chinese (Taiwan) and English.

---

## 🏗️ Architecture

```
┌──────────────────────────────────┐
│        Flutter Mobile App        │
│  (Web / Windows / Android / iOS) │
├──────────┬────────────┬──────────┤
│ On-Device│  Overlay   │  Family  │
│ TrustNet │  Shield    │  Shield  │
│  Engine  │  HUD       │  Guard   │
└────┬─────┴─────┬──────┴────┬─────┘
     │  WebSocket │   REST    │
     └─────┬─────┘     ┌─────┘
           ▼           ▼
    ┌──────────────────────────┐
    │     FastAPI Backend      │
    ├──────────────────────────┤
    │ Risk Engine │ XAI Agents │
    │ Scambaiting │ Sessions   │
    └──────────┬───────────────┘
               ▼
    ┌──────────────────────────┐
    │  PostgreSQL / SQLite DB  │
    └──────────────────────────┘
```

## ✨ Features

### Mobile App (Flutter)
| Screen | Feature | Description |
|--------|---------|-------------|
| 🛡️ **Live Shield** | Real-time call monitoring | Simulated dialer with on-device TrustNet scoring, live transcript, animated risk gauge, and overlay HUD trigger at score ≥ 60 |
| 📊 **Defense Hub** | Dashboard + Family Shield | 24h metrics by channel (voice/SMS/web), family member monitoring, scam scanner with XAI evidence drawer |
| 📞 **Call Screening** | Pre-call risk + Scambaiting | AI-powered scam call interception with automated "elderly persona" scambaiting to extract financial intelligence |
| 🔬 **XAI Drawer** | Multi-agent forensics | 4-agent explainable AI analysis (CLCA/FFLA/SEBA/TILA) with bilingual toggle and evidence chain |
| ⚙️ **Settings** | Privacy-first configuration | Language, model updates, sensor toggles, overlay permissions, backend connection, federated learning opt-in |

### Backend (FastAPI)
- **Risk Engine** — Deterministic lexicon scorer mirroring the TrustNet V55 ONNX model interface (thresholds 30/60)
- **XAI Forensics** — 4-agent multi-agent analysis (LLM via HF Inference Endpoints, with rule-based fallback)
- **Scambaiting** — Automated AI persona that stalls scammers and extracts bank/URL intelligence
- **WebSocket** — Real-time `/ws/v1/stream-detect` for live call monitoring
- **Sessions & Reports** — Full persistence with session codes, risk history, and 165 hotline reporting

### Design
- **Dark glassmorphism** theme with premium aesthetic
- **Risk-reactive UI** — colors shift from emerald → amber → crimson based on live score
- **Animated overlays** — floating shield HUD, risk sparkline, toast notifications
- **Full i18n** — Traditional Chinese (Taiwan) + English with proper judicial terminology

---

## 🚀 Quick Start

### Prerequisites
- **Flutter** 3.24+ (with web/Chrome enabled)
- **Python** 3.11+

### 1. Backend

```bash
cd backend

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate     # Windows
# source .venv/bin/activate  # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Run (SQLite by default, no external DB needed)
uvicorn app.main:app --reload --port 8000
```

The server starts at `http://localhost:8000` with demo seed data auto-loaded.

**API Docs:** http://localhost:8000/docs

### 2. Mobile App (Web)

```bash
cd mobile
flutter pub get
flutter run -d chrome
```

### 3. Connect App → Backend

In the app's **Settings** screen:
1. Enable "Use Backend Server"
2. Enter `http://localhost:8000`
3. Tap "Test Connection"

---

## 🧪 Testing

### Backend
```bash
cd backend
.venv\Scripts\python -m pytest tests/ -v
```

12 tests covering: risk engine thresholds, XAI fallback, REST API, WebSocket streaming, scambaiting flow.

### Flutter
```bash
cd mobile
flutter analyze   # Static analysis
flutter test      # Unit tests
```

---

## 🗄️ Database

**Default:** SQLite (zero-setup, file at `backend/trustcircle.db`)

**Production:** Set `DATABASE_URL` environment variable:
```
DATABASE_URL=postgresql+psycopg2://user:password@host/trustcircle
```

Reference DDL: [`backend/schema.sql`](backend/schema.sql)

---

## 🔐 Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | No | PostgreSQL connection string (defaults to SQLite) |
| `HF_API_TOKEN` | No | Hugging Face token for Llama-3-Taiwan-70B XAI (falls back to rule-based) |
| `HF_ENDPOINT_URL` | No | Custom HF Inference Endpoint URL |

---

## 📁 Project Structure

```
Application/
├── backend/
│   ├── app/
│   │   ├── config.py          # Runtime configuration
│   │   ├── database.py        # SQLAlchemy setup
│   │   ├── main.py            # FastAPI entrypoint
│   │   ├── models.py          # ORM models (5 tables)
│   │   ├── schemas.py         # Pydantic request/response
│   │   ├── seed.py            # Demo data
│   │   ├── routers/
│   │   │   ├── api.py         # REST endpoints
│   │   │   └── ws.py          # WebSocket streaming
│   │   └── services/
│   │       ├── risk_engine.py  # Lexicon risk scorer
│   │       ├── xai_service.py  # Multi-agent forensics
│   │       ├── scambaiting.py  # AI scambaiting persona
│   │       └── sessions.py     # Session persistence
│   ├── schema.sql             # PostgreSQL DDL reference
│   ├── requirements.txt
│   └── tests/
│       └── test_api.py
├── mobile/
│   ├── lib/
│   │   ├── main.dart
│   │   ├── core/
│   │   │   ├── constants/     # App constants
│   │   │   ├── data/          # Repository + demo data
│   │   │   ├── localization/  # zh-TW / en-US i18n
│   │   │   ├── network/       # API client + WebSocket
│   │   │   ├── notifications/ # Local notifications
│   │   │   ├── theme/         # Dark glassmorphism theme
│   │   │   └── widgets/       # Glass cards, risk gauge, etc.
│   │   └── features/
│   │       ├── on_device_ai/  # TrustNet engine + lexicon
│   │       ├── overlay_hud/   # Floating shield HUD
│   │       ├── live_shield/   # Real-time monitoring
│   │       ├── hub/           # Defense dashboard
│   │       ├── call_screening/# Pre-call + scambaiting
│   │       ├── family_shield/ # Guardian family view
│   │       ├── xai_drawer/    # Multi-agent XAI
│   │       └── settings/      # App configuration
│   └── pubspec.yaml
└── trustcircle_master_specification.md
```

---

## 🔧 Tech Stack

| Layer | Technology |
|-------|-----------|
| Mobile | Flutter 3.24+, Dart 3.5+, Riverpod |
| AI Engine | TrustNet V55 (ONNX) / Heuristic fallback |
| Backend | FastAPI, SQLAlchemy, Uvicorn |
| Database | PostgreSQL 15+ / SQLite |
| XAI LLM | Llama-3-Taiwan-70B (HF Inference) |
| Design | Material 3, Glassmorphism, Google Fonts (Outfit + Noto Sans TC) |

---

## 📋 Spec Compliance

Built from `trustcircle_master_specification.md` v5.5.0 — all 7 sections implemented:

- ✅ **Section I:** Multilingual i18n with Taiwan judicial terminology
- ✅ **Section II:** Risk thresholds (0-29 safe / 30-59 suspicious / 60-100 danger)
- ✅ **Section III:** Flutter architecture with 5 screens
- ✅ **Section IV:** On-device AI with conditional ONNX imports
- ✅ **Section V:** XAI multi-agent forensics (CLCA/FFLA/SEBA/TILA)
- ✅ **Section VI:** Database schema (5 tables with JSONB)
- ✅ **Section VII:** API contracts (REST + WebSocket)

---

*TrustCircle v5.5.0 — Protecting families from scam threats with AI*
