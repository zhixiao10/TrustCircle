# TrustCircle Database Schema

> ORM models, entity relationships, JSONB structures, and migration guide.

---

## Table of Contents

- [Overview](#overview)
- [Entity-Relationship Diagram](#entity-relationship-diagram)
- [Tables](#tables)
  - [users](#1-users)
  - [family_relationships](#2-family_relationships)
  - [detection_sessions](#3-detection_sessions)
  - [xai_reports](#4-xai_reports)
  - [scambaiting_intel](#5-scambaiting_intel)
- [JSONB Column Schemas](#jsonb-column-schemas)
- [Seed Data](#seed-data)
- [Database Configuration](#database-configuration)
- [Migration Guide](#migration-guide)

---

## Overview

TrustCircle uses **SQLAlchemy 2.0** with the Mapped Column pattern. The ORM supports dual backends:

| Environment | Database | Notes |
|-------------|----------|-------|
| Development | **SQLite** | Zero-setup, file-based (`trustcircle.db`) |
| Production | **PostgreSQL 15+** | Full JSONB support, UUID generation |

JSONB columns use `JSON().with_variant(JSONB(), "postgresql")` for transparent cross-database support.

---

## Entity-Relationship Diagram

```
┌──────────────────┐       ┌──────────────────────────┐
│      users       │       │   family_relationships   │
│──────────────────│       │──────────────────────────│
│ id (PK, UUID)    │◄──┐   │ id (PK, UUID)            │
│ phone_number     │   ├───│ guardian_id (FK → users)  │
│ display_name     │   ├───│ ward_id (FK → users)      │
│ preferred_lang   │   │   │ relationship_type         │
│ created_at       │   │   │ alert_on_danger           │
└──────────────────┘   │   │ created_at                │
         │             │   └──────────────────────────┘
         │             │
         ▼             │
┌──────────────────────┤
│ detection_sessions   │
│──────────────────────│
│ id (PK, UUID)        │
│ session_code (UQ)    │
│ user_id (FK → users) │
│ channel              │
│ risk_score           │
│ risk_level           │
│ quick_snippet (JSON) │
│ is_intercepted       │
│ scambaiting_activated│
│ created_at           │
└──────────┬───────────┘
           │
     ┌─────┴─────┐
     │           │
     ▼           ▼
┌─────────────┐  ┌──────────────────┐
│ xai_reports │  │ scambaiting_intel │
│─────────────│  │──────────────────│
│ id (PK)     │  │ id (PK)          │
│ session_id  │  │ session_id (FK)  │
│ clca (JSON) │  │ stalled_seconds  │
│ ffla (JSON) │  │ turns_count      │
│ seba (JSON) │  │ bank_name        │
│ tila (JSON) │  │ account_number   │
│ timeline    │  │ url              │
│ guidance    │  │ reported_to_165  │
│ created_at  │  │ created_at       │
└─────────────┘  └──────────────────┘
```

**Relationships:**
- `User` 1:N `DetectionSession` (one user has many sessions)
- `User` N:M `User` via `FamilyRelationship` (guardian ↔ ward)
- `DetectionSession` 1:1 `XaiReport` (optional forensic report)
- `DetectionSession` 1:1 `ScambaitingIntel` (optional scambaiting data)

---

## Tables

### 1. `users`

Registered users and their language preferences.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, default `uuid4` | Unique user identifier |
| `phone_number` | VARCHAR(20) | UNIQUE, NOT NULL | Phone number |
| `display_name` | VARCHAR(100) | NOT NULL | Display name (e.g., "守護者") |
| `preferred_language` | VARCHAR(10) | default `'zh-TW'` | `zh-TW` or `en-US` |
| `created_at` | TIMESTAMP WITH TZ | default `NOW()` | Creation timestamp |

**SQLAlchemy Model:**
```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    phone_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="zh-TW")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
```

### 2. `family_relationships`

Guardian → Ward protection links for the Family Shield feature.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK | Relationship ID |
| `guardian_id` | UUID | FK → `users.id`, CASCADE | Guardian user |
| `ward_id` | UUID | FK → `users.id`, CASCADE | Protected family member |
| `relationship_type` | VARCHAR(50) | NOT NULL | e.g., `MOTHER`, `FATHER` |
| `alert_on_danger` | BOOLEAN | default `TRUE` | Push notifications on danger |
| `created_at` | TIMESTAMP WITH TZ | default `NOW()` | |

### 3. `detection_sessions`

Individual scam detection events across all channels.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK | Session ID |
| `session_code` | VARCHAR(64) | UNIQUE, NOT NULL | Human-readable code (e.g., `TC-20261012-4821`) |
| `user_id` | UUID | FK → `users.id`, CASCADE | Owning user |
| `channel` | VARCHAR(30) | NOT NULL | `VOICE_CALL`, `SMS`, or `WEB_LINK` |
| `risk_score` | NUMERIC(5,2) | NOT NULL | 0.00 – 100.00 |
| `risk_level` | VARCHAR(20) | NOT NULL | `SAFE`, `SUSPICIOUS`, `HIGH_RISK_DANGER` |
| `quick_snippet` | JSONB | NOT NULL | Bilingual summary (see below) |
| `is_intercepted` | BOOLEAN | default `FALSE` | Whether the threat was blocked |
| `scambaiting_activated` | BOOLEAN | default `FALSE` | Whether AI scambaiting was used |
| `created_at` | TIMESTAMP WITH TZ | default `NOW()` | |

**Relationships:**
- `xai_report` — One-to-one `XaiReport` (cascade delete)
- `intel` — One-to-one `ScambaitingIntel` (cascade delete)

### 4. `xai_reports`

Multi-agent XAI forensic analysis results (from Llama-3-Taiwan-70B or rule-based fallback).

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK | Report ID |
| `session_id` | UUID | FK → `detection_sessions.id`, CASCADE | Parent session |
| `clca_data` | JSONB | NOT NULL | Authority impersonation analysis |
| `ffla_data` | JSONB | NOT NULL | Financial risk analysis |
| `seba_data` | JSONB | NOT NULL | Psychological manipulation analysis |
| `tila_data` | JSONB | NOT NULL | Linguistic anomaly analysis |
| `red_flag_timeline` | JSONB | NOT NULL | Chronological evidence timeline |
| `mitigation_guidance` | JSONB | NOT NULL | Bilingual protective guidance |
| `created_at` | TIMESTAMP WITH TZ | default `NOW()` | |

### 5. `scambaiting_intel`

Intelligence extracted during AI scambaiting sessions.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK | Intel ID |
| `session_id` | UUID | FK → `detection_sessions.id`, CASCADE | Parent session |
| `stalled_duration_seconds` | INT | default `0` | Time wasted by scammer |
| `turns_count` | INT | default `0` | Dialogue turn count |
| `extracted_bank_name` | VARCHAR(100) | nullable | Detected bank name |
| `extracted_account_number` | VARCHAR(100) | nullable | Detected account number |
| `extracted_url` | TEXT | nullable | Detected phishing URL |
| `reported_to_165` | BOOLEAN | default `FALSE` | Reported to anti-fraud hotline |
| `created_at` | TIMESTAMP WITH TZ | default `NOW()` | |

---

## JSONB Column Schemas

### `detection_sessions.quick_snippet`

```json
{
  "en_US": "Demanding fund transfer to custody account",
  "zh_TW": "假冒地檢署要求資金監管"
}
```

### `xai_reports.clca_data`

```json
{
  "status": "CRITICAL",
  "impersonation_target": {
    "en_US": "District Prosecutors Office",
    "zh_TW": "地方檢察署"
  },
  "detected_terms": ["地檢署", "檢察官", "洗錢"]
}
```

### `xai_reports.ffla_data`

```json
{
  "status": "HIGH_RISK",
  "requested_actions": {
    "en_US": ["Wire transfer demand", "Asset custody account"],
    "zh_TW": ["匯款", "監管帳戶"]
  },
  "detected_bank_account": "台灣銀行 (004) 9920-1123-4567"
}
```

### `xai_reports.seba_data`

```json
{
  "status": "HIGH_RISK",
  "tactics_used": {
    "en_US": ["Confidential-investigation secrecy order (CCP Art. 245)", "Arrest threat"],
    "zh_TW": ["偵查不公開", "拘提"]
  }
}
```

### `xai_reports.tila_data`

```json
{
  "urgency_rating": 0.92,
  "tone": {
    "en_US": "Highly aggressive & coercive",
    "zh_TW": "高度高壓且具威脅性"
  }
}
```

### `xai_reports.red_flag_timeline`

```json
[
  {
    "time": "00:42",
    "speaker": "Scammer",
    "original_chinese_transcript": "我是臺中地檢署林檢察官...",
    "original_quote": "District Prosecutors Office (flagged term: \"地檢署\")",
    "category": "CLCA_IMPERSONATION"
  }
]
```

### `xai_reports.mitigation_guidance`

```json
{
  "en_US": [
    "Hang up now. Real prosecutors never ask you to move money to a 'custody account'.",
    "Call the 165 Anti-Fraud Hotline to verify and report.",
    "Do not share OTP codes, ATM card details or buy point cards.",
    "Tell your family immediately - secrecy orders by phone are a scam tactic."
  ],
  "zh_TW": [
    "請立即掛斷電話。檢察官絕不會要求民眾將款項轉入「監管帳戶」。",
    "撥打 165 反詐騙專線查證並通報。",
    "切勿提供 OTP 驗證碼、提款卡資料，或購買遊戲點數。",
    "立即告知家人 — 電話中要求「偵查不公開」保密為詐騙手法。"
  ]
}
```

---

## Seed Data

The application auto-seeds demo data on startup (`app/seed.py`):

| User | Role | Phone | Sessions |
|------|------|-------|----------|
| 守護者 (Guardian) | App user | +886 912 345 678 | — |
| 媽媽的手機 (Mom) | Ward | +886 922 111 222 | 3 safe sessions |
| 爸爸的手機 (Dad) | Ward | +886 933 444 555 | 1 safe + 1 intercepted (with XAI report) |

**Seed IDs are deterministic** (fixed UUIDs) so the demo context endpoint always returns consistent values.

---

## Database Configuration

### SQLite (Default)

Zero configuration required. The database file is created at `backend/trustcircle.db`.

```python
# config.py default:
DATABASE_URL = "sqlite:///./trustcircle.db"
```

SQLite-specific configuration:
- `check_same_thread=False` — allows cross-thread access
- `StaticPool` — single connection for reliability
- `PRAGMA journal_mode=WAL` — better concurrent read performance

### PostgreSQL (Production)

Set the `DATABASE_URL` environment variable:

```bash
export DATABASE_URL="postgresql+psycopg2://user:password@host:5432/trustcircle"
```

PostgreSQL benefits:
- Native `JSONB` with indexing and querying
- UUID generation via `uuid-ossp`
- Full ACID with concurrent connections
- Connection pooling via SQLAlchemy

### Reference DDL

For manual PostgreSQL setup, use `backend/schema.sql`:

```bash
psql -U postgres -d trustcircle -f schema.sql
```

---

## Migration Guide

### Adding a New Column

1. Add the column to the SQLAlchemy model in `models.py`
2. For development (SQLite), delete `trustcircle.db` and restart
3. For production, use Alembic:

```bash
pip install alembic
alembic init alembic
alembic revision --autogenerate -m "add new column"
alembic upgrade head
```

### Adding a New Table

1. Create the model class in `models.py` extending `Base`
2. Add relationships to existing models if needed
3. SQLAlchemy's `Base.metadata.create_all(engine)` handles table creation on startup
4. Add the PostgreSQL DDL equivalent to `schema.sql`

### Index Recommendations

For production PostgreSQL:

```sql
-- Fast session lookups by user
CREATE INDEX idx_sessions_user_id ON detection_sessions(user_id);

-- Time-range queries for metrics
CREATE INDEX idx_sessions_created ON detection_sessions(created_at DESC);

-- Family relationship lookups
CREATE INDEX idx_family_guardian ON family_relationships(guardian_id);
CREATE INDEX idx_family_ward ON family_relationships(ward_id);
```
