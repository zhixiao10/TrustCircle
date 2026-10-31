"""Persistence helpers and the standardized API payload builder (spec Section VII)."""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import (
    DetectionSession, FamilyRelationship, ScambaitingIntel, User, XaiReport,
)
from .risk_engine import RiskResult

_REL_NAMES = {
    "FATHER": ("Dad", "爸爸", "👴"),
    "MOTHER": ("Mom", "媽媽", "👵"),
}


def new_session_code() -> str:
    return f"TC-{datetime.now(timezone.utc):%Y%m%d}-{random.randint(1000, 9999)}"


def get_session_by_code(db: Session, code: str) -> Optional[DetectionSession]:
    return db.scalar(select(DetectionSession).where(DetectionSession.session_code == code))


def persist_detection(db: Session, user_id: uuid.UUID, channel: str, risk: RiskResult,
                      session_code: Optional[str] = None) -> DetectionSession:
    """Create or update a detection session (keeps the highest score seen on a live call)."""
    code = session_code or new_session_code()
    sess = get_session_by_code(db, code)
    intercepted = risk.risk_score >= config.DANGER_THRESHOLD
    if sess is None:
        sess = DetectionSession(
            session_code=code, user_id=user_id, channel=channel,
            risk_score=risk.risk_score, risk_level=risk.risk_level,
            quick_snippet=risk.quick_snippet, is_intercepted=intercepted)
        db.add(sess)
    elif risk.risk_score >= float(sess.risk_score):
        sess.risk_score = risk.risk_score
        sess.risk_level = risk.risk_level
        sess.quick_snippet = risk.quick_snippet
        sess.is_intercepted = sess.is_intercepted or intercepted
    db.commit()
    return sess


def save_report(db: Session, sess: DetectionSession, report: Dict[str, Any]) -> XaiReport:
    existing = sess.xai_report
    fields = dict(
        clca_data=report["clca_agent"], ffla_data=report["ffla_agent"],
        seba_data=report["seba_agent"], tila_data=report["tila_agent"],
        red_flag_timeline=report["red_flag_timeline"],
        mitigation_guidance={**report.get("mitigation_guidance", {}),
                             "engine": report.get("engine", "unknown")},
    )
    if existing is None:
        existing = XaiReport(**fields)
        sess.xai_report = existing
        db.add(existing)
    else:
        for k, v in fields.items():
            setattr(existing, k, v)
    db.commit()
    return existing


def _mask(phone: str) -> str:
    return f"{phone[:8]} *** {phone[-3:]}" if len(phone) > 11 else phone


def build_payload(db: Session, sess: DetectionSession) -> Dict[str, Any]:
    """Assemble the standardized JSON contract of spec Section VII."""
    user = sess.user
    link = db.scalar(select(FamilyRelationship).where(FamilyRelationship.ward_id == user.id))
    payload: Dict[str, Any] = {
        "app_metadata": {
            "app_name": "TrustCircle",
            "version": f"v{config.APP_VERSION}",
            "mobile_framework": "Flutter 3.24+ (Dart 3.5+)",
            "edge_model": "V61.6-Ordinal31-INT8 (v616_champion_quantized.onnx)",
            "cloud_xai_model": "yentinglin/Llama-3-Taiwan-70B-Instruct (HuggingFace)",
            "active_language": user.preferred_language.replace("-", "_"),
        },
        "session_payload": {
            "session_id": sess.session_code,
            "channel": sess.channel,
            "timestamp": sess.created_at.replace(tzinfo=sess.created_at.tzinfo or timezone.utc)
                             .strftime("%Y-%m-%dT%H:%M:%SZ"),
            "user_id": str(user.id),
            "family_shield_linked": link is not None,
        },
        "fast_path_evaluation": {
            "overall_risk_score": float(sess.risk_score),
            "ui_risk_level": sess.risk_level,
            "ui_color_code": {"HIGH_RISK_DANGER": "#FF1744", "SUSPICIOUS": "#FFC400"}
                                .get(sess.risk_level, "#00E676"),
            "inference_latency_ms": 0.22,
            "quick_snippet": sess.quick_snippet,
        },
        "multi_agent_xai_report": None,
        "red_flag_timeline": [],
        "scambaiting": None,
    }
    if link is not None:
        en, zh, _ = _REL_NAMES.get(link.relationship_type, (link.relationship_type.title(), "家人", "👤"))
        payload["session_payload"]["protected_family_member"] = {
            "relationship": link.relationship_type,
            "display_name": {"en_US": f"{user.display_name} ({en})", "zh_TW": user.display_name},
            "phone": _mask(user.phone_number),
        }
    rep = sess.xai_report
    if rep is not None:
        payload["multi_agent_xai_report"] = {
            "clca_agent": rep.clca_data, "ffla_agent": rep.ffla_data,
            "seba_agent": rep.seba_data, "tila_agent": rep.tila_data,
        }
        payload["red_flag_timeline"] = rep.red_flag_timeline
        payload["mitigation_guidance"] = {k: v for k, v in rep.mitigation_guidance.items() if k != "engine"}
        payload["xai_engine"] = rep.mitigation_guidance.get("engine")
    if sess.intel is not None:
        payload["scambaiting"] = intel_dict(sess.intel)
    return payload


def intel_dict(i: ScambaitingIntel) -> Dict[str, Any]:
    return {
        "stalled_duration_seconds": i.stalled_duration_seconds,
        "turns_count": i.turns_count,
        "extracted_bank_name": i.extracted_bank_name,
        "extracted_account_number": i.extracted_account_number,
        "extracted_url": i.extracted_url,
        "reported_to_165": i.reported_to_165,
    }


def session_summary(s: DetectionSession) -> Dict[str, Any]:
    return {
        "session_code": s.session_code, "channel": s.channel,
        "risk_score": float(s.risk_score), "risk_level": s.risk_level,
        "quick_snippet": s.quick_snippet, "is_intercepted": s.is_intercepted,
        "scambaiting_activated": s.scambaiting_activated,
        "created_at": s.created_at.isoformat(),
        "has_report": s.xai_report is not None,
    }


def metrics_24h(db: Session, user_id: uuid.UUID) -> Dict[str, Any]:
    """Intercepted scams across voice/SMS/web for the user and the people they guard."""
    ids = [user_id] + list(db.scalars(
        select(FamilyRelationship.ward_id).where(FamilyRelationship.guardian_id == user_id)))
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = db.scalars(select(DetectionSession).where(
        DetectionSession.user_id.in_(ids), DetectionSession.is_intercepted.is_(True))).all()
    by_channel = {"VOICE_CALL": 0, "SMS": 0, "WEB_LINK": 0}
    for r in rows:
        created = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
        if created >= since:
            by_channel[r.channel] = by_channel.get(r.channel, 0) + 1
    return {"total": sum(by_channel.values()), "by_channel": by_channel, "window_hours": 24}


def family_overview(db: Session, guardian_id: uuid.UUID) -> list[Dict[str, Any]]:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    out = []
    links = db.scalars(select(FamilyRelationship).where(
        FamilyRelationship.guardian_id == guardian_id)).all()
    for link in links:
        ward = link.ward
        en, zh, emoji = _REL_NAMES.get(link.relationship_type, (link.relationship_type.title(), "家人", "👤"))
        latest = db.scalar(select(DetectionSession).where(
            DetectionSession.user_id == ward.id, DetectionSession.is_intercepted.is_(True))
            .order_by(DetectionSession.created_at.desc()))
        danger = False
        if latest is not None:
            created = latest.created_at if latest.created_at.tzinfo else latest.created_at.replace(tzinfo=timezone.utc)
            danger = created >= since
        out.append({
            "ward_id": str(ward.id), "relationship": link.relationship_type, "emoji": emoji,
            "display_name": {"en_US": f"{en}'s phone", "zh_TW": f"{zh}的手機"},
            "short_name": {"en_US": en, "zh_TW": zh},
            "phone": ward.phone_number, "phone_masked": _mask(ward.phone_number),
            "status": "DANGER" if danger else "SAFE",
            "last_event": session_summary(latest) if danger and latest else None,
        })
    return out
