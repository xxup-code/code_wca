"""SQLAlchemy models for sessions, messages, and files."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)


class Base(DeclarativeBase):
    pass


def _uuid() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

class SessionModel(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(12), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(200), default="New Session")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    # Relationships
    messages: Mapped[list["MessageModel"]] = relationship(
        "MessageModel", back_populates="session", cascade="all, delete-orphan",
        order_by="MessageModel.created_at",
    )
    files: Mapped[list["FileModel"]] = relationship(
        "FileModel", back_populates="session", cascade="all, delete-orphan",
    )


# ---------------------------------------------------------------------------
# Message
# ---------------------------------------------------------------------------

class MessageModel(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(12), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(12), ForeignKey("sessions.id", ondelete="CASCADE"), index=True,
    )
    role: Mapped[str] = mapped_column(String(20))  # "user" | "assistant" | "tool"
    content: Mapped[str] = mapped_column(Text)
    tool_calls: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON array
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    # Relationships
    session: Mapped["SessionModel"] = relationship("SessionModel", back_populates="messages")


# ---------------------------------------------------------------------------
# File (uploaded document)
# ---------------------------------------------------------------------------

class FileModel(Base):
    __tablename__ = "files"

    id: Mapped[str] = mapped_column(String(12), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(12), ForeignKey("sessions.id", ondelete="CASCADE"), index=True,
    )
    original_name: Mapped[str] = mapped_column(String(500))
    stored_path: Mapped[str] = mapped_column(String(1000))  # relative to upload_dir
    doc_type: Mapped[str] = mapped_column(String(10))  # docx|xlsx|pptx
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    # Relationships
    session: Mapped["SessionModel"] = relationship("SessionModel", back_populates="files")
