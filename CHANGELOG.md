# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [5.5.0] — 2026-10-12

### 🎉 Initial Release

Full implementation of the TrustCircle Master Specification v5.5.0.

### Added

#### Backend (FastAPI)
- **Risk Engine** (`risk_engine.py`) — Deterministic bilingual lexicon scorer with 30+ patterns across CLCA/FFLA/SEBA categories and cross-category corroboration bonus
- **XAI Forensics** (`xai_service.py`) — 4-agent multi-agent analysis (CLCA/FFLA/SEBA/TILA) with Llama-3-Taiwan-70B LLM primary path and rule-based offline fallback
- **Scambaiting** (`scambaiting.py`) — AI elderly-victim persona with 5 stalling replies and financial intelligence extraction (bank, account, URL)
- **WebSocket Streaming** (`ws.py`) — Real-time `/ws/v1/stream-detect` with cumulative transcript buffer and throttled XAI forensics
- **REST API** (`api.py`) — 14 endpoints: analyze, forensics, sessions, metrics, family, users, scambaiting, config
- **ORM Models** (`models.py`) — 5 tables: users, family_relationships, detection_sessions, xai_reports, scambaiting_intel
- **Session Management** (`sessions.py`) — Persistence helpers, standardized payload builder (spec Section VII), session code generation
- **Seed Data** (`seed.py`) — Demo guardian with Mom (safe) and Dad (intercepted) with pre-generated XAI report
- **PostgreSQL DDL** (`schema.sql`) — Reference DDL with UUID extension and JSONB columns
- **Test Suite** (`test_api.py`) — 12 tests covering risk engine, XAI, REST, WebSocket, and scambaiting flows

#### Flutter Mobile App
- **Screen 1: Live Shield** — Simulated phone dialer with real-time TrustNet scoring, animated risk gauge, live bilingual captions, sparkline history, and floating shield overlay HUD
- **Screen 2: Defense Hub** — 24h metrics by channel, Family Shield dashboard with per-member status and action buttons, scam scanner with instant detection and XAI evidence drawer
- **Screen 3: Call Screening** — Pre-call risk assessment with incoming call UI, "Hang Up & Block" and "Let AI Answer" options, automated scambaiting with intelligence grid and 165 reporting
- **Screen 4: XAI Drawer** — Bottom sheet with 4-agent forensic evidence (CLCA/FFLA/SEBA/TILA), red-flag timeline, mitigation guidance, Taiwan legal glossary, bilingual toggle
- **Screen 5: Settings** — Language switching (zh-TW/en-US), AI model management, sensor toggles, privacy controls, overlay permissions, backend connection testing
- **On-Device AI** — TrustNet engine with ONNX support (conditional import) and heuristic fallback, bilingual lexicon with 30+ patterns
- **Design System** — Dark glassmorphism theme (TC design tokens), Google Fonts (Outfit + Noto Sans TC), risk-reactive color palette, glass cards, aurora backgrounds, animated gauges
- **Localization** — 90+ bilingual string pairs with 3 language switch touchpoints (Settings, Hub header, XAI drawer)
- **Network Layer** — Dio HTTP client with API-first/offline-fallback pattern, WebSocket manager
- **3 Demo Scenarios** — Fake Prosecutor (地檢署), Fake Customer Service (購買點數), Family Call (safe)

#### Documentation
- **README.md** — Architecture, features, quick start, testing, project structure, spec compliance matrix
- **docs/API.md** — Complete REST & WebSocket API reference with all 14+ endpoints, request/response schemas, XAI agent reference tables
- **docs/FLUTTER.md** — Flutter architecture guide: directory layout, core layer, feature modules, state management (Riverpod), screen specifications, platform abstractions
- **docs/DATABASE.md** — Database schema: ER diagram, 5 table definitions, JSONB column schemas, seed data, dual-backend configuration, migration guide
- **docs/DEPLOYMENT.md** — Deployment guide: Docker, Gunicorn, Nginx reverse proxy, Hugging Face configuration, security checklist, troubleshooting
- **CONTRIBUTING.md** — Contributing guidelines, code style, testing, i18n rules, PR checklist
- **LICENSE** — MIT License
- **CHANGELOG.md** — This file

### Spec Compliance

| Section | Topic | Status |
|---------|-------|--------|
| I | Multilingual Architecture & Localization | ✅ |
| II | Risk Thresholds & Decision Matrix | ✅ |
| III | Flutter Mobile Architecture & Screen Specs | ✅ |
| IV | Flutter Code Implementation | ✅ |
| V | Backend FastAPI & HuggingFace Forensics | ✅ |
| VI | PostgreSQL Database Schema | ✅ |
| VII | Standardized API Payload Contract | ✅ |
