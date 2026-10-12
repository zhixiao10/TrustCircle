# TrustCircle Deployment Guide

> Production deployment, environment configuration, Docker, and monitoring.

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [Environment Variables](#environment-variables)
- [Backend Deployment](#backend-deployment)
  - [Local Development](#local-development)
  - [Production with Gunicorn](#production-with-gunicorn)
  - [Docker Deployment](#docker-deployment)
  - [Docker Compose](#docker-compose)
- [Flutter App Deployment](#flutter-app-deployment)
  - [Web Build](#web-build)
  - [Android APK](#android-apk)
  - [Windows Desktop](#windows-desktop)
- [Database Setup](#database-setup)
- [Hugging Face XAI Configuration](#hugging-face-xai-configuration)
- [Reverse Proxy (Nginx)](#reverse-proxy-nginx)
- [Monitoring & Health Checks](#monitoring--health-checks)
- [Security Checklist](#security-checklist)
- [Troubleshooting](#troubleshooting)

---

## Prerequisites

### Backend
| Tool | Min Version | Purpose |
|------|-------------|---------|
| Python | 3.11+ | Runtime |
| pip | Latest | Package manager |
| PostgreSQL | 15+ | Production database (optional) |
| Docker | 24+ | Container deployment (optional) |

### Flutter App
| Tool | Min Version | Purpose |
|------|-------------|---------|
| Flutter SDK | 3.24+ | Build framework |
| Dart SDK | 3.5+ | Included with Flutter |
| Chrome | Latest | Web debugging |
| Android SDK | 34+ | Android builds (optional) |

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | ❌ | `sqlite:///./trustcircle.db` | Database connection string |
| `HF_API_TOKEN` | ❌ | _(empty)_ | Hugging Face API token for Llama-3-Taiwan-70B |
| `HF_ENDPOINT_URL` | ❌ | HF Inference API URL | Custom HF Dedicated Endpoint URL |
| `HF_MODEL` | ❌ | `yentinglin/Llama-3-Taiwan-70B-Instruct` | Model identifier |
| `CORS_ORIGINS` | ❌ | `*` | Comma-separated allowed origins |

### Example `.env` File

```env
# Database
DATABASE_URL=postgresql+psycopg2://trustcircle:secretpassword@db:5432/trustcircle

# Hugging Face XAI Engine
HF_API_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
HF_ENDPOINT_URL=https://your-endpoint.endpoints.huggingface.cloud/v1
HF_MODEL=yentinglin/Llama-3-Taiwan-70B-Instruct

# CORS (production: restrict to your domains)
CORS_ORIGINS=https://trustcircle.example.com,https://app.trustcircle.example.com
```

> ⚠️ Never commit `.env` files to version control. Add `.env` to `.gitignore`.

---

## Backend Deployment

### Local Development

```bash
cd backend

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
.venv\Scripts\activate      # Windows

# Install dependencies
pip install -r requirements.txt

# Run with auto-reload
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Production with Gunicorn

For production Linux deployments:

```bash
pip install gunicorn

gunicorn app.main:app \
  --worker-class uvicorn.workers.UvicornWorker \
  --workers 4 \
  --bind 0.0.0.0:8000 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
```

**Worker count formula:** `2 * CPU_CORES + 1`

### Docker Deployment

**Dockerfile:**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies for psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY app/ app/

EXPOSE 8000

CMD ["gunicorn", "app.main:app", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--workers", "4", \
     "--bind", "0.0.0.0:8000", \
     "--timeout", "120"]
```

**Build and run:**

```bash
docker build -t trustcircle-backend .
docker run -d \
  --name trustcircle \
  -p 8000:8000 \
  -e DATABASE_URL=postgresql+psycopg2://user:pass@host/trustcircle \
  -e HF_API_TOKEN=hf_xxxxx \
  trustcircle-backend
```

### Docker Compose

Full stack with PostgreSQL:

```yaml
version: '3.9'

services:
  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: trustcircle
      POSTGRES_USER: trustcircle
      POSTGRES_PASSWORD: secretpassword
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./schema.sql:/docker-entrypoint-initdb.d/01-schema.sql
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U trustcircle"]
      interval: 10s
      timeout: 5s
      retries: 5

  backend:
    build: .
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql+psycopg2://trustcircle:secretpassword@db:5432/trustcircle
      HF_API_TOKEN: ${HF_API_TOKEN:-}
      CORS_ORIGINS: "*"
    depends_on:
      db:
        condition: service_healthy
    restart: unless-stopped

volumes:
  pgdata:
```

**Run:**

```bash
docker compose up -d
```

---

## Flutter App Deployment

### Web Build

```bash
cd mobile

# Production build
flutter build web --release

# Output: build/web/
# Serve with any static file server
```

**Serve with Python:**
```bash
cd build/web
python -m http.server 3000
```

**Serve with Nginx:** see [Reverse Proxy](#reverse-proxy-nginx) section.

### Android APK

```bash
# Debug APK
flutter build apk --debug

# Release APK (requires signing)
flutter build apk --release

# Output: build/app/outputs/flutter-apk/app-release.apk
```

**Required Android permissions** (already in `AndroidManifest.xml`):
- `SYSTEM_ALERT_WINDOW` — for floating overlay
- `INTERNET` — for backend connection
- `READ_PHONE_STATE` — for call detection
- `FOREGROUND_SERVICE` — for background monitoring

### Windows Desktop

```bash
flutter build windows --release
# Output: build/windows/x64/runner/Release/
```

---

## Database Setup

### PostgreSQL Production Setup

```bash
# Create database
sudo -u postgres createdb trustcircle
sudo -u postgres createuser trustcircle_user

# Apply schema
psql -U postgres -d trustcircle -f schema.sql

# Set environment variable
export DATABASE_URL="postgresql+psycopg2://trustcircle_user:password@localhost:5432/trustcircle"
```

### Backup & Restore

```bash
# Backup
pg_dump -U trustcircle_user trustcircle > backup.sql

# Restore
psql -U trustcircle_user trustcircle < backup.sql
```

---

## Hugging Face XAI Configuration

### Option 1: Hugging Face Inference API (Free Tier)

```env
HF_API_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
# HF_ENDPOINT_URL is auto-configured
```

**Rate limits apply.** Suitable for development and low-traffic use.

### Option 2: Dedicated Inference Endpoint (Recommended for Production)

1. Go to [Hugging Face Inference Endpoints](https://ui.endpoints.huggingface.co/)
2. Deploy `yentinglin/Llama-3-Taiwan-70B-Instruct`
3. Select GPU instance (A100 recommended for 70B model)
4. Copy the endpoint URL

```env
HF_API_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
HF_ENDPOINT_URL=https://xxxxx.endpoints.huggingface.cloud/v1
```

### Option 3: Offline Mode (No LLM)

Leave `HF_API_TOKEN` empty. The system automatically uses the **rule-based forensic engine** which produces the identical JSON schema — the product works fully offline.

```env
HF_API_TOKEN=
# Rule-based forensics will be used automatically
```

---

## Reverse Proxy (Nginx)

Serve both the Flutter web app and FastAPI backend behind Nginx:

```nginx
server {
    listen 443 ssl http2;
    server_name trustcircle.example.com;

    ssl_certificate /etc/ssl/certs/trustcircle.crt;
    ssl_certificate_key /etc/ssl/private/trustcircle.key;

    # Flutter web app
    location / {
        root /var/www/trustcircle/web;
        try_files $uri $uri/ /index.html;

        # Cache static assets
        location ~* \.(js|css|png|woff2)$ {
            expires 30d;
            add_header Cache-Control "public, immutable";
        }
    }

    # API proxy
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Health check
    location /health {
        proxy_pass http://127.0.0.1:8000;
    }

    # WebSocket proxy
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }
}
```

---

## Monitoring & Health Checks

### Health Endpoint

```bash
curl http://localhost:8000/health
# {"status":"ok","version":"5.5.0"}
```

### Config Endpoint

```bash
curl http://localhost:8000/api/v1/config
# {"version":"5.5.0","danger_threshold":60.0,"suspicious_threshold":30.0,"xai_engine":"rule-based-offline"}
```

### Docker Health Check

```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
  interval: 30s
  timeout: 10s
  retries: 3
  start_period: 15s
```

### Recommended Monitoring

| Tool | Purpose |
|------|---------|
| Prometheus + Grafana | Metrics and dashboards |
| Sentry | Error tracking |
| CloudWatch / Datadog | Infrastructure monitoring |

---

## Security Checklist

### Production Hardening

- [ ] Set `CORS_ORIGINS` to specific domains (never `*` in production)
- [ ] Add authentication middleware (JWT / API key)
- [ ] Enable HTTPS via reverse proxy
- [ ] Use strong PostgreSQL passwords
- [ ] Store `HF_API_TOKEN` in a secrets manager (not `.env` files)
- [ ] Set `DEBUG=false` in production
- [ ] Rate limit API endpoints
- [ ] Enable database connection pooling
- [ ] Set up automated database backups
- [ ] Review and restrict Android permissions
- [ ] Enable Content Security Policy headers

### Data Privacy

- All scam detection happens **on-device first** (< 0.28ms)
- Raw call content never leaves the device unless the user enables cloud forensics
- Federated learning option uploads only model gradients, not raw data
- Database stores session summaries, not full transcripts (by design)
- User can toggle all telemetry off in Settings

---

## Troubleshooting

### Backend won't start

| Symptom | Solution |
|---------|----------|
| `ModuleNotFoundError` | Activate virtual environment: `.venv\Scripts\activate` |
| Port already in use | Use `--port 8001` or kill the existing process |
| `psycopg2` install fails | Install `libpq-dev`: `apt install libpq-dev` |
| SQLite locked errors | Ensure single writer; consider switching to PostgreSQL |

### Flutter build fails

| Symptom | Solution |
|---------|----------|
| `onnxruntime` error on web | Expected — uses conditional imports; web uses heuristic fallback |
| Google Fonts network error | Fonts are cached after first load; works offline after |
| `flutter_overlay_window` on web | Expected — overlay is simulated in-app on non-Android platforms |
| SDK version mismatch | Run `flutter upgrade` |

### WebSocket connection fails

| Symptom | Solution |
|---------|----------|
| Connection refused | Ensure backend is running and URL is correct in Settings |
| CORS error in browser | Backend defaults to `CORS_ORIGINS=*`; check if restricted |
| Timeout on Nginx | Add `proxy_read_timeout 3600s` to WebSocket location block |

### XAI reports show "rule-based-offline"

This is **expected behavior** when `HF_API_TOKEN` is not set. The rule-based engine produces the same JSON schema as the LLM. Set the token to enable Llama-3-Taiwan-70B.
