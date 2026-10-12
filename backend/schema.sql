-- TrustCircle PostgreSQL 15+ schema (spec Section VI)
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
