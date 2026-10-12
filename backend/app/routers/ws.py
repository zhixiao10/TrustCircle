"""WebSocket /ws/v1/stream-detect: real-time fast-path signals + throttled XAI forensics."""
import asyncio
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .. import config
from ..database import SessionLocal
from ..services import sessions as svc
from ..services.risk_engine import analyze_text
from ..services.xai_service import run_llm_forensics

router = APIRouter()


def _persist(user_id, channel, risk, code):
    with SessionLocal() as db:
        return svc.persist_detection(db, user_id, channel, risk, code).session_code


def _persist_report(code, report):
    with SessionLocal() as db:
        sess = svc.get_session_by_code(db, code)
        if sess is not None:
            svc.save_report(db, sess, report)


@router.websocket("/ws/v1/stream-detect")
async def stream_detect(websocket: WebSocket):
    """Client frames: {"transcript": str, "user_id"?: uuid, "channel"?: str, "session_code"?: str}.

    Each frame is scored on the cumulative buffer of the call so context accumulates; the
    heavy multi-agent XAI run is throttled and its result pushed as an XAI_REPORT frame.
    """
    await websocket.accept()
    session_code = svc.new_session_code()
    buffer: list[str] = []
    last_xai = 0.0
    xai_tasks: set[asyncio.Task] = set()

    async def run_xai(text: str, risk):
        report = await run_llm_forensics(text, risk)
        await asyncio.to_thread(_persist_report, session_code, report)
        try:
            await websocket.send_json({"type": "XAI_REPORT", "session_code": session_code, "data": report})
        except Exception:  # client already gone
            pass

    try:
        while True:
            payload = await websocket.receive_json()
            session_code = payload.get("session_code") or session_code
            chunk = str(payload.get("transcript", ""))
            if payload.get("reset"):
                buffer.clear()
                continue
            buffer.append(chunk)
            risk = analyze_text(" ".join(buffer))

            user_id = payload.get("user_id")
            if user_id:
                import uuid as _uuid
                try:
                    await asyncio.to_thread(_persist, _uuid.UUID(user_id),
                                            payload.get("channel", "VOICE_CALL"), risk, session_code)
                except ValueError:
                    pass

            await websocket.send_json({
                "type": "FAST_PATH_SIGNAL",
                "session_code": session_code,
                "data": {
                    "risk_score": risk.risk_score,
                    "risk_level": risk.risk_level,
                    "ui_color": risk.ui_color,
                    "quick_snippet": risk.quick_snippet,
                    "reason": risk.reason,
                    "inference_latency_ms": risk.inference_latency_ms,
                },
            })

            now = time.monotonic()
            if (risk.risk_score >= config.DANGER_THRESHOLD and user_id
                    and now - last_xai >= config.XAI_MIN_INTERVAL_SECONDS):
                last_xai = now
                task = asyncio.create_task(run_xai(" ".join(buffer), risk))
                xai_tasks.add(task)
                task.add_done_callback(xai_tasks.discard)
    except WebSocketDisconnect:
        print(f"[WS] client disconnected: {session_code}")
    finally:
        for t in xai_tasks:
            t.cancel()
