"""REST API under /api/v1."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..models import DetectionSession, ScambaitingIntel, User
from ..schemas import (
    AnalyzeRequest, ForensicsRequest, LanguageUpdate, ScambaitStartRequest, ScambaitTurnRequest,
)
from ..seed import DAD_ID, GUARDIAN_ID, MOM_ID
from ..services import scambaiting
from ..services import sessions as svc
from ..services.risk_engine import analyze_text
from ..services.xai_service import run_llm_forensics

router = APIRouter(prefix="/api/v1")


def _session_or_404(db: Session, code: str) -> DetectionSession:
    sess = svc.get_session_by_code(db, code)
    if sess is None:
        raise HTTPException(404, f"Unknown session '{code}'")
    return sess


@router.get("/demo/context")
def demo_context():
    return {"guardian_id": str(GUARDIAN_ID), "mom_id": str(MOM_ID), "dad_id": str(DAD_ID)}


@router.post("/analyze")
def analyze(req: AnalyzeRequest, db: Session = Depends(get_db)):
    """Fast-path evaluation (and optional persistence) of a transcript / SMS / URL."""
    risk = analyze_text(req.transcript)
    code = req.session_code
    if req.persist and req.user_id is not None:
        if db.get(User, req.user_id) is None:
            raise HTTPException(404, "Unknown user")
        code = svc.persist_detection(db, req.user_id, req.channel, risk, req.session_code).session_code
    return {"session_code": code, "fast_path_evaluation": risk.to_dict()}


@router.post("/sessions/{code}/forensics")
async def forensics(code: str, req: ForensicsRequest, db: Session = Depends(get_db)):
    """Run the multi-agent XAI pass (Llama-3-Taiwan-70B, rule-based fallback) and store it."""
    sess = _session_or_404(db, code)
    report = await run_llm_forensics(
        req.transcript,
        analyze_text(req.transcript),
        audio_telemetry=req.audio_telemetry,
    )
    svc.save_report(db, sess, report)
    return svc.build_payload(db, sess)


@router.get("/sessions/{code}/report")
def report(code: str, db: Session = Depends(get_db)):
    return svc.build_payload(db, _session_or_404(db, code))


@router.get("/sessions")
def list_sessions(user_id: uuid.UUID, limit: int = 50, db: Session = Depends(get_db)):
    rows = db.scalars(select(DetectionSession).where(DetectionSession.user_id == user_id)
                      .order_by(DetectionSession.created_at.desc()).limit(min(limit, 200))).all()
    return [svc.session_summary(r) for r in rows]


@router.delete("/sessions/{code}")
def delete_session(code: str, db: Session = Depends(get_db)):
    sess = _session_or_404(db, code)
    db.delete(sess)
    db.commit()
    return {"deleted": code}


@router.delete("/sessions")
def clear_sessions(user_id: uuid.UUID, db: Session = Depends(get_db)):
    rows = db.scalars(select(DetectionSession).where(DetectionSession.user_id == user_id)).all()
    for r in rows:
        db.delete(r)
    db.commit()
    return {"deleted_count": len(rows)}


@router.get("/metrics/24h")
def metrics(user_id: uuid.UUID, db: Session = Depends(get_db)):
    return svc.metrics_24h(db, user_id)


@router.get("/family/{guardian_id}")
def family(guardian_id: uuid.UUID, db: Session = Depends(get_db)):
    return svc.family_overview(db, guardian_id)


@router.get("/users/{user_id}")
def get_user(user_id: uuid.UUID, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Unknown user")
    return {"id": str(u.id), "display_name": u.display_name, "phone_number": u.phone_number,
            "preferred_language": u.preferred_language}


@router.patch("/users/{user_id}/language")
def set_language(user_id: uuid.UUID, body: LanguageUpdate, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Unknown user")
    u.preferred_language = body.preferred_language
    db.commit()
    return {"id": str(u.id), "preferred_language": u.preferred_language}


# ---- Scambaiting (Screen 3) -------------------------------------------------------------
@router.post("/scambaiting/start")
def scambait_start(req: ScambaitStartRequest, db: Session = Depends(get_db)):
    if db.get(User, req.user_id) is None:
        raise HTTPException(404, "Unknown user")
    sess = svc.get_session_by_code(db, req.session_code) if req.session_code else None
    if sess is None:
        risk = analyze_text(req.caller_number or "")
        risk.risk_score, risk.risk_level = 88.0, "HIGH_RISK_DANGER"
        sess = svc.persist_detection(db, req.user_id, "VOICE_CALL", risk, req.session_code)
    sess.scambaiting_activated = True
    if sess.intel is None:
        db.add(ScambaitingIntel(session_id=sess.id))
    db.commit()
    return {"session_code": sess.session_code, "opening": scambaiting.next_reply(0)}


@router.post("/scambaiting/{code}/turn")
async def scambait_turn(code: str, req: ScambaitTurnRequest, db: Session = Depends(get_db)):
    sess = _session_or_404(db, code)
    intel = sess.intel
    if intel is None:
        raise HTTPException(409, "Scambaiting not started")
    found = scambaiting.extract_intel(req.scammer_text)
    intel.turns_count += 1
    intel.stalled_duration_seconds += max(0, min(req.elapsed_seconds, 300))
    intel.extracted_bank_name = found["bank_name"] or intel.extracted_bank_name
    intel.extracted_account_number = found["account_number"] or intel.extracted_account_number
    intel.extracted_url = found["url"] or intel.extracted_url
    db.commit()
    intel_payload = svc.intel_dict(intel)
    reply = await scambaiting.generate_reply_async(
        intel.turns_count,
        scammer_text=req.scammer_text,
        current_intel=intel_payload,
    )
    return {"ai_reply": reply, "intel": intel_payload}


@router.get("/scambaiting/{code}/summary")
def scambait_summary(code: str, db: Session = Depends(get_db)):
    sess = _session_or_404(db, code)
    if sess.intel is None:
        raise HTTPException(404, "No scambaiting data")
    return svc.intel_dict(sess.intel)


@router.post("/scambaiting/{code}/report-165")
def report_165(code: str, db: Session = Depends(get_db)):
    sess = _session_or_404(db, code)
    if sess.intel is None:
        raise HTTPException(404, "No scambaiting data")
    sess.intel.reported_to_165 = True
    db.commit()
    return svc.intel_dict(sess.intel)


@router.get("/config")
def public_config():
    return {"version": config.APP_VERSION, "danger_threshold": config.DANGER_THRESHOLD,
            "suspicious_threshold": config.SUSPICIOUS_THRESHOLD,
            "xai_engine": "llama-3-taiwan-70b" if config.HF_API_TOKEN else "rule-based-offline"}
