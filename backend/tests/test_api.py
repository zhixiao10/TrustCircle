import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["HF_API_TOKEN"] = ""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.seed import DAD_ID, GUARDIAN_ID
from app.services.risk_engine import analyze_text
from app.services.xai_service import build_rule_based_report


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_safe_text_is_below_30():
    r = analyze_text("媽，今天晚上要不要一起吃飯？")
    assert r.risk_score < 30 and r.risk_level == "SAFE" and r.disposition == "REJECTED"


def test_single_authority_is_suspicious():
    r = analyze_text("我是地檢署的人員")
    assert 30 <= r.risk_score < 60 and r.risk_level == "SUSPICIOUS"


def test_custody_scam_is_danger():
    r = analyze_text("我是地檢署檢察官，請轉帳到監管帳戶，否則拘提")
    assert r.risk_score >= 60 and r.risk_level == "HIGH_RISK_DANGER"
    assert r.ui_color == "#FF1744"
    assert "監管" in r.quick_snippet["zh_TW"] or "地檢署" in r.quick_snippet["zh_TW"]


def test_english_scam_detected():
    r = analyze_text("This is the prosecutor. Transfer funds to the custody account within 30 minutes.")
    assert r.risk_score >= 60


def test_rule_based_report_schema():
    text = "我是地檢署檢察官。請匯款到臺灣銀行 (004) 9920-1123-4567。偵查不公開，不得告知家人。"
    rep = build_rule_based_report(text)
    for k in ("clca_agent", "ffla_agent", "seba_agent", "tila_agent", "red_flag_timeline"):
        assert k in rep
    assert rep["clca_agent"]["status"] in ("CRITICAL", "HIGH_RISK")
    assert "9920-1123-4567" in rep["ffla_agent"]["detected_bank_account"]
    assert rep["tila_agent"]["urgency_rating"] > 0.5
    assert rep["red_flag_timeline"]


def test_health_and_seed(client):
    assert client.get("/health").json()["status"] == "ok"
    fam = client.get(f"/api/v1/family/{GUARDIAN_ID}").json()
    status = {m["relationship"]: m["status"] for m in fam}
    assert status == {"MOTHER": "SAFE", "FATHER": "DANGER"}


def test_metrics_24h(client):
    m = client.get(f"/api/v1/metrics/24h", params={"user_id": str(GUARDIAN_ID)}).json()
    assert m["total"] >= 2 and set(m["by_channel"]) >= {"VOICE_CALL", "SMS", "WEB_LINK"}


def test_report_contract(client):
    p = client.get("/api/v1/sessions/TC-20261012-8871/report").json()
    assert p["app_metadata"]["app_name"] == "TrustCircle"
    assert p["fast_path_evaluation"]["ui_risk_level"] == "HIGH_RISK_DANGER"
    assert p["multi_agent_xai_report"]["clca_agent"]["detected_terms"]
    assert p["session_payload"]["family_shield_linked"] is True


def test_analyze_and_forensics(client):
    body = {"transcript": "檢察官要求你把錢轉入監管帳戶，不得告知家人", "user_id": str(GUARDIAN_ID)}
    res = client.post("/api/v1/analyze", json=body).json()
    assert res["fast_path_evaluation"]["overall_risk_score"] >= 60
    code = res["session_code"]
    full = client.post(f"/api/v1/sessions/{code}/forensics", json={"transcript": body["transcript"]})
    assert full.status_code == 200 and full.json()["multi_agent_xai_report"] is not None


def test_scambaiting_flow(client):
    s = client.post("/api/v1/scambaiting/start",
                    json={"user_id": str(GUARDIAN_ID), "caller_number": "+886 2 5555 0001"}).json()
    code = s["session_code"]
    t = client.post(f"/api/v1/scambaiting/{code}/turn",
                    json={"scammer_text": "請匯款到臺灣銀行 (004) 9920-1123-4567，網址 http://scam.example/pay",
                          "elapsed_seconds": 40}).json()
    assert t["intel"]["turns_count"] == 1 and t["intel"]["stalled_duration_seconds"] == 40
    assert t["intel"]["extracted_bank_name"] == "臺灣銀行"
    assert t["intel"]["extracted_url"].startswith("http://scam.example")
    r = client.post(f"/api/v1/scambaiting/{code}/report-165").json()
    assert r["reported_to_165"] is True


def test_language_update(client):
    r = client.patch(f"/api/v1/users/{GUARDIAN_ID}/language", json={"preferred_language": "en-US"})
    assert r.json()["preferred_language"] == "en-US"
    assert client.patch(f"/api/v1/users/{GUARDIAN_ID}/language",
                        json={"preferred_language": "xx"}).status_code == 422


def test_websocket_stream(client):
    with client.websocket_connect("/ws/v1/stream-detect") as ws:
        ws.send_json({"transcript": "你好，最近好嗎"})
        assert ws.receive_json()["data"]["risk_level"] == "SAFE"
        ws.send_json({"transcript": "我是檢察官，請轉帳到監管帳戶", "user_id": str(DAD_ID)})
        msg = ws.receive_json()
        assert msg["type"] == "FAST_PATH_SIGNAL"
        assert msg["data"]["risk_score"] >= 60 and msg["data"]["risk_level"] == "HIGH_RISK_DANGER"
        xai = ws.receive_json()
        assert xai["type"] == "XAI_REPORT" and "clca_agent" in xai["data"]
