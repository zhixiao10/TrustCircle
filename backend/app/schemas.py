from typing import Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=20000)
    channel: str = "VOICE_CALL"  # VOICE_CALL | SMS | WEB_LINK
    user_id: Optional[UUID] = None
    session_code: Optional[str] = None
    persist: bool = True
    audio_telemetry: Optional[Dict[str, float]] = None


class ForensicsRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=20000)
    audio_telemetry: Optional[Dict[str, float]] = None


class ScambaitStartRequest(BaseModel):
    user_id: UUID
    session_code: Optional[str] = None
    caller_number: Optional[str] = None


class ScambaitTurnRequest(BaseModel):
    scammer_text: str = Field(min_length=1, max_length=2000)
    elapsed_seconds: int = 20


class LanguageUpdate(BaseModel):
    preferred_language: str = Field(pattern=r"^(zh-TW|en-US)$")
