"""SQLAlchemy models mirroring spec Section VI (PostgreSQL DDL)."""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

# JSONB on PostgreSQL, plain JSON elsewhere.
JsonType = JSON().with_variant(JSONB(), "postgresql")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    phone_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="zh-TW")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class FamilyRelationship(Base):
    __tablename__ = "family_relationships"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    guardian_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ward_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    relationship_type: Mapped[str] = mapped_column(String(50), nullable=False)
    alert_on_danger: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    guardian: Mapped[User] = relationship(foreign_keys=[guardian_id])
    ward: Mapped[User] = relationship(foreign_keys=[ward_id])


class DetectionSession(Base):
    __tablename__ = "detection_sessions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    risk_score: Mapped[float] = mapped_column(Numeric(5, 2, asdecimal=False), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)
    quick_snippet: Mapped[dict] = mapped_column(JsonType, nullable=False)
    is_intercepted: Mapped[bool] = mapped_column(Boolean, default=False)
    scambaiting_activated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    user: Mapped[User] = relationship()
    xai_report: Mapped[Optional["XaiReport"]] = relationship(
        back_populates="session", uselist=False, cascade="all, delete-orphan")
    intel: Mapped[Optional["ScambaitingIntel"]] = relationship(
        back_populates="session", uselist=False, cascade="all, delete-orphan")


class XaiReport(Base):
    __tablename__ = "xai_reports"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("detection_sessions.id", ondelete="CASCADE"))
    clca_data: Mapped[dict] = mapped_column(JsonType, nullable=False)
    ffla_data: Mapped[dict] = mapped_column(JsonType, nullable=False)
    seba_data: Mapped[dict] = mapped_column(JsonType, nullable=False)
    tila_data: Mapped[dict] = mapped_column(JsonType, nullable=False)
    red_flag_timeline: Mapped[list] = mapped_column(JsonType, nullable=False)
    mitigation_guidance: Mapped[dict] = mapped_column(JsonType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    session: Mapped[DetectionSession] = relationship(back_populates="xai_report")


class ScambaitingIntel(Base):
    __tablename__ = "scambaiting_intel"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("detection_sessions.id", ondelete="CASCADE"))
    stalled_duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    turns_count: Mapped[int] = mapped_column(Integer, default=0)
    extracted_bank_name: Mapped[Optional[str]] = mapped_column(String(100))
    extracted_account_number: Mapped[Optional[str]] = mapped_column(String(100))
    extracted_url: Mapped[Optional[str]] = mapped_column(Text)
    reported_to_165: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    session: Mapped[DetectionSession] = relationship(back_populates="intel")
