"""Session management API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from wca.sessions.manager import (
    MessageManager,
    SessionManager,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class SessionOut(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    file_count: int = 0
    message_count: int = 0

    model_config = {"from_attributes": True}


class SessionCreate(BaseModel):
    title: str = "New Session"


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    tool_calls: str | None = None
    created_at: str

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("", response_model=list[SessionOut])
async def list_sessions() -> list[SessionOut]:
    sessions = await SessionManager.list_all()
    result: list[SessionOut] = []
    for s in sessions:
        result.append(SessionOut(
            id=s.id,
            title=s.title,
            created_at=s.created_at.isoformat(),
            updated_at=s.updated_at.isoformat(),
            file_count=len(s.files) if s.files else 0,
            message_count=len(s.messages) if s.messages else 0,
        ))
    return result


@router.post("", response_model=SessionOut, status_code=201)
async def create_session(body: SessionCreate) -> SessionOut:
    s = await SessionManager.create(title=body.title)
    return SessionOut(
        id=s.id,
        title=s.title,
        created_at=s.created_at.isoformat(),
        updated_at=s.updated_at.isoformat(),
        file_count=0,
        message_count=0,
    )


@router.get("/{session_id}", response_model=SessionOut)
async def get_session(session_id: str) -> SessionOut:
    s = await SessionManager.get(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionOut(
        id=s.id,
        title=s.title,
        created_at=s.created_at.isoformat(),
        updated_at=s.updated_at.isoformat(),
        file_count=len(s.files) if s.files else 0,
        message_count=len(s.messages) if s.messages else 0,
    )


@router.delete("/{session_id}", status_code=204)
async def delete_session(session_id: str) -> None:
    deleted = await SessionManager.delete(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found")


@router.get("/{session_id}/messages", response_model=list[MessageOut])
async def list_messages(session_id: str) -> list[MessageOut]:
    s = await SessionManager.get(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Session not found")
    msgs = await MessageManager.list_by_session(session_id)
    return [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            tool_calls=m.tool_calls,
            created_at=m.created_at.isoformat(),
        )
        for m in msgs
    ]
