"""Runtime configuration. Secrets come exclusively from environment variables."""
import os

APP_VERSION = "5.5.0"

# PostgreSQL 15+ in production, e.g. postgresql+psycopg2://user:pw@host/trustcircle
# Defaults to a local SQLite file so the server runs with zero setup.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./trustcircle.db")

# Hugging Face Dedicated Inference Endpoint (OpenAI-compatible route).
HF_INFERENCE_ENDPOINT_URL = os.getenv(
    "HF_INFERENCE_ENDPOINT_URL",
    "https://api-inference.huggingface.co/models/yentinglin/Llama-3-Taiwan-70B-Instruct/v1",
)
HF_API_TOKEN = os.getenv("HF_API_TOKEN", "")  # empty -> offline rule-based forensics
HF_MODEL = "yentinglin/Llama-3-Taiwan-70B-Instruct"

# Risk thresholds (UI score scale 0-100), see spec Section II.
SUSPICIOUS_THRESHOLD = 30.0
DANGER_THRESHOLD = 60.0

# Throttle: minimum seconds between heavy XAI runs per WebSocket session.
XAI_MIN_INTERVAL_SECONDS = 5.0

CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")
