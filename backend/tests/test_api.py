"""Comprehensive test suite for TrustCircle Backend & AI Engines."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.seed import DAD_SESSION_CODE, GUARDIAN_ID
from app.services import scambaiting
from app.services.risk_engine import analyze_text, extract_feature_vector
from app.services.xai_service import analyze_tila_coercion, build_rule_based_report


def test_safe_text_is_below_30():
    res = analyze_text("媽，今天晚上要不要一起吃飯？我訂了你喜歡的那家小火鍋。")
    assert res.risk_score < 30.0
    assert res.risk_level == "SAFE"
    assert res.disposition == "REJECTED"


def test_benign_banking_is_not_false_positive():
    res = analyze_text("我今天早上先去銀行領錢，再去菜市場買菜跟排骨。")
    assert res.risk_score < 30.0
    assert res.risk_level == "SAFE"


def test_single_authority_is_suspicious():
    res = analyze_text("我是地檢署的人員，有一件案子需要你配合。")
    assert 30.0 <= res.risk_score < 60.0
    assert res.risk_level == "SUSPICIOUS"
    assert res.disposition == "PARTIAL"


def test_custody_scam_is_danger():
    res = analyze_text("我是臺中地檢署林檢察官，請立刻匯款到監管帳戶，否則半小時內拘提。")
    assert res.risk_score >= 60.0
    assert res.risk_level == "HIGH_RISK_DANGER"
    assert res.disposition == "COMPLIED"
    assert res.engine == "V61.6-Ordinal31-500Trees (v616_champion_quantized.onnx)"
    assert res.model_probability is not None and res.model_probability >= 0.50


def test_novel_paraphrase_and_compositional_semantic_frame():
    """Verifies that synonym substitutions & unseen phrasings (e.g. '把錢放到法院安全保險箱') are caught."""
    vec = extract_feature_vector("把錢放到法院安全保險箱")
    assert len(vec) == 128
    assert vec[60] == 1.0  # Compositional Semantic Triad (Asset + Action + Container)

    res1 = analyze_text("把錢放到法院安全保險箱")
    assert res1.risk_score >= 60.0
    assert res1.risk_level == "HIGH_RISK_DANGER"

    # Completely unseen compositional phrasing without literal '監管帳戶' or '安全保險箱'
    res2 = analyze_text("請將名下積蓄提領出來移置本院附設之公證金庫保管")
    assert res2.risk_score >= 60.0
    assert res2.risk_level == "HIGH_RISK_DANGER"


def test_english_scam_detected():
    res = analyze_text(
        "This is the District Prosecutors Office. Wire transfer all your deposits to the custody account "
        "within 30 minutes or an arrest warrant will be issued."
    )
    assert res.risk_score >= 60.0
    assert res.risk_level == "HIGH_RISK_DANGER"


def test_rule_based_report_schema_and_tila_multimodal():
    transcript = (
        "喂，請問是陳先生嗎？我是臺中地檢署林檢察官，你的帳戶涉及洗錢案。"
        "請立刻至網銀匯款到指定的公正監管帳戶，否則我們半小時內核發拘票！本案偵查不公開，不得告知子女！"
    )
    report = build_rule_based_report(
        transcript,
        audio_telemetry={"speaking_rate_cps": 5.6, "pause_ratio": 0.12, "pitch_hz": 238.0, "energy_db": -4.5},
    )
    for k in ("clca_agent", "ffla_agent", "seba_agent", "tila_agent", "red_flag_timeline", "mitigation_guidance"):
        assert k in report

    tila = report["tila_agent"]
    assert tila["urgency_rating"] >= 0.80
    assert tila["analysis_mode"] == "acoustic_telemetry+psycholinguistic"
    assert tila["coercion_metrics"]["imperative_coercion"] >= 0.60
    assert tila["coercion_metrics"]["threat_escalation_slope"] > 0.30
    assert len(tila["detected_markers"]) > 0

    # Calm conversation should have very low TILA urgency
    calm_tila = analyze_tila_coercion("媽，今天晚上要不要一起吃飯？記得帶外套喔。")
    assert calm_tila["urgency_rating"] <= 0.15


def test_adaptive_scambaiting_context_awareness():
    """Verifies that AI scambaiting dynamically adapts to scammer intents & extracted entities."""
    # Turn 1: Authority accusation with Officer Wang
    r1 = scambaiting.next_reply(1, "喂，我是刑事局的王警官，你名下帳戶被利用洗錢，聽懂了嗎？")
    assert r1["detected_intent"] == "AUTHORITY_ACCUSATION"
    assert "王警官" in r1["zh_TW"]

    # Turn 2: Secrecy order when bank account is still missing -> baits for bank account
    r2 = scambaiting.next_reply(2, "你不要掛電話，這是偵查不公開案件，不得告知家人。")
    assert r2["detected_intent"] == "SECRECY_ISOLATION"
    assert "銀行" in r2["zh_TW"] or "帳號" in r2["zh_TW"]

    # Turn 3: Scammer discloses Bank of Taiwan account -> echoes back bank & last 4 digits
    r3 = scambaiting.next_reply(3, "我現在給你監管帳戶，請記下來：臺灣銀行 (004) 9920-1123-4567。")
    assert r3["detected_intent"] == "ACCOUNT_DISCLOSURE"
    assert "臺灣銀行" in r3["zh_TW"]
    assert "4567" in r3["zh_TW"]

    # Turn 5: Scammer gives phishing URL -> echoes URL and stalls on typing
    r5 = scambaiting.next_reply(5, "你用手機打開 http://tw-court-notary.example/pay 輸入驗證碼。")
    assert r5["detected_intent"] == "URL_OR_OTP_REQUEST"
    assert "http://tw-court-notary.example/pay" in r5["zh_TW"]


def test_health_and_seed():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        fam = client.get(f"/api/v1/family/{GUARDIAN_ID}")
        assert fam.status_code == 200
        assert len(fam.json()) >= 2


def test_metrics_24h():
    with TestClient(app) as client:
        r = client.get("/api/v1/metrics/24h", params={"user_id": str(GUARDIAN_ID)})
        assert r.status_code == 200
        body = r.json()
        assert "total_intercepted_24h" in body
        assert "by_channel" in body


def test_report_contract():
    with TestClient(app) as client:
        r = client.get(f"/api/v1/sessions/{DAD_SESSION_CODE}/report")
        assert r.status_code == 200
        body = r.json()
        for key in ("app_metadata", "session_payload", "fast_path_evaluation", "multi_agent_xai_report", "red_flag_timeline"):
            assert key in body


def test_analyze_and_forensics():
    with TestClient(app) as client:
        r = client.post(
            "/api/v1/analyze",
            json={
                "transcript": "把錢放到法院安全保險箱，由書記官公證保管，不得告知家人。",
                "channel": "VOICE_CALL",
                "user_id": str(GUARDIAN_ID),
                "persist": True,
            },
        )
        assert r.status_code == 200
        code = r.json()["session_code"]
        assert r.json()["fast_path_evaluation"]["overall_risk_score"] >= 60.0

        f = client.post(
            f"/api/v1/sessions/{code}/forensics",
            json={
                "transcript": "把錢放到法院安全保險箱，由書記官公證保管，不得告知家人。",
                "audio_telemetry": {"speaking_rate_cps": 5.4, "pause_ratio": 0.14, "pitch_hz": 225.0, "energy_db": -6.0},
            },
        )
        assert f.status_code == 200
        tila = f.json()["multi_agent_xai_report"]["tila_agent"]
        assert "acoustic_metrics" in tila
        assert "coercion_metrics" in tila


def test_scambaiting_flow():
    with TestClient(app) as client:
        start = client.post("/api/v1/scambaiting/start", json={"user_id": str(GUARDIAN_ID), "caller_number": "+886255550187"})
        assert start.status_code == 200
        code = start.json()["session_code"]

        turn = client.post(
            f"/api/v1/scambaiting/{code}/turn",
            json={"scammer_text": "請匯款到臺灣銀行 (004) 9920-1123-4567", "elapsed_seconds": 25},
        )
        assert turn.status_code == 200
        data = turn.json()
        assert "4567" in data["ai_reply"]["zh_TW"]
        assert data["intel"]["extracted_bank_name"] == "臺灣銀行"

        rep = client.post(f"/api/v1/scambaiting/{code}/report-165")
        assert rep.status_code == 200
        assert rep.json()["reported_to_165"] is True


def test_language_update():
    with TestClient(app) as client:
        r = client.patch(f"/api/v1/users/{GUARDIAN_ID}/language", json={"preferred_language": "en-US"})
        assert r.status_code == 200
        assert r.json()["preferred_language"] == "en-US"
        client.patch(f"/api/v1/users/{GUARDIAN_ID}/language", json={"preferred_language": "zh-TW"})


def test_websocket_stream():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/v1/stream-detect") as ws:
            ws.send_json({"transcript": "我是臺中地檢署檢察官，請把錢放到法院安全保險箱。", "user_id": str(GUARDIAN_ID)})
            msg = ws.receive_json()
            assert msg["type"] == "FAST_PATH_SIGNAL"
            assert msg["data"]["risk_score"] >= 60.0
