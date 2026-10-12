"""Idempotent demo data: a guardian (the app user) protecting Mom and Dad."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DetectionSession, FamilyRelationship, ScambaitingIntel, User
from .services import sessions as svc
from .services.risk_engine import analyze_text
from .services.xai_service import build_rule_based_report

GUARDIAN_ID = uuid.UUID("00000000-0000-0000-0000-0000000000a1")
MOM_ID = uuid.UUID("00000000-0000-0000-0000-0000000000a2")
DAD_ID = uuid.UUID("00000000-0000-0000-0000-0000000000a3")

DAD_SCAM_TRANSCRIPT = (
    "我是臺中地檢署林檢察官，你的帳戶涉及跨國洗錢案，現在要凍結你的資產。"
    "請立刻至網銀匯款到指定的公正監管帳號，臺灣銀行 (004) 9920-1123-4567，否則我們半小時內核發拘票。"
    "本案偵查不公開，不得告知子女。"
)


def seed(db: Session) -> None:
    if db.get(User, GUARDIAN_ID) is not None:
        return
    db.add_all([
        User(id=GUARDIAN_ID, phone_number="+886912000001", display_name="小陳", preferred_language="zh-TW"),
        User(id=MOM_ID, phone_number="+886912000002", display_name="陳媽媽", preferred_language="zh-TW"),
        User(id=DAD_ID, phone_number="+886912345456", display_name="陳爸爸", preferred_language="zh-TW"),
    ])
    db.flush()
    db.add_all([
        FamilyRelationship(guardian_id=GUARDIAN_ID, ward_id=MOM_ID, relationship_type="MOTHER"),
        FamilyRelationship(guardian_id=GUARDIAN_ID, ward_id=DAD_ID, relationship_type="FATHER"),
    ])
    db.commit()

    now = datetime.now(timezone.utc)

    def add(user, channel, text, code, hours_ago):
        risk = analyze_text(text)
        s = svc.persist_detection(db, user, channel, risk, code)
        s.created_at = now - timedelta(hours=hours_ago)
        db.commit()
        return s, risk

    dad, risk = add(DAD_ID, "VOICE_CALL", DAD_SCAM_TRANSCRIPT, "TC-20261012-8871", 0.3)
    svc.save_report(db, dad, build_rule_based_report(DAD_SCAM_TRANSCRIPT, risk))
    dad.scambaiting_activated = True
    db.add(ScambaitingIntel(session_id=dad.id, stalled_duration_seconds=412, turns_count=9,
                            extracted_bank_name="臺灣銀行", extracted_account_number="(004) 9920-1123-4567",
                            extracted_url="http://tw-court-notary.example/pay", reported_to_165=False))
    add(GUARDIAN_ID, "SMS", "【健保局】您涉嫌洗錢，帳戶將被凍結，請立即點擊 http://nhi-refund.example 並輸入驗證碼。",
        "TC-20261012-7742", 3)
    add(GUARDIAN_ID, "WEB_LINK", "限時！ 立刻購買點數並提供 OTP 才能領取補助 http://gift-sub.example", "TC-20261012-6120", 6)
    add(GUARDIAN_ID, "VOICE_CALL", "媽，今天晚上要不要一起吃飯？", "TC-20261012-5001", 2)
    add(MOM_ID, "VOICE_CALL", "你好，這裡是社區衛生所，提醒您下週三回診。", "TC-20261012-5002", 5)
    db.commit()
