"""Chat endpoint — SSE streaming with Claude agent + OfficeCLI tools."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from wca.agent.claude_client import get_agent
from wca.config import settings
from wca.office.officecli import doc_type_from_filename, get_ocli
from wca.sessions.manager import (
    FileManager,
    MessageManager,
    SessionManager,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/{session_id}/stream")
async def chat_stream(session_id: str, body: ChatRequest):
    """SSE streaming chat endpoint.

    The agent receives the user message, may call OfficeCLI tools, and
    streams the reply back as Server-Sent Events.

    Events:
        event: text     data: {"text": "..."}
        event: tool_call data: {"tool": "...", "args": [...]}
        event: error    data: {"error": "..."}
        event: done     data:
    """
    session = await SessionManager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # --- Save user message ---
    await MessageManager.add(session_id, role="user", content=body.message)

    # --- Load history ---
    messages = await MessageManager.list_by_session(session_id)
    history = [{"role": m.role, "content": m.content} for m in messages]

    # --- Collect session files ---
    files = await FileManager.list_by_session(session_id)
    session_files: dict[str, str] = {
        f.original_name: str(settings.upload_path / f.stored_path)
        for f in files
    }

    # --- Stream ---
    agent = get_agent()

    async def event_generator():
        collected_text: list[str] = []
        async for sse in agent.chat_stream(history, session_files):
            if sse.startswith("event: text"):
                # Extract text for saving
                try:
                    data_part = sse.split("data: ", 1)[1].strip()
                    data = json.loads(data_part)
                    collected_text.append(data.get("text", ""))
                except Exception:
                    pass
            yield sse

            # Yield control to event loop
            import asyncio
            await asyncio.sleep(0)

        # --- Save assistant message ---
        full_reply = "".join(collected_text)
        if full_reply.strip():
            await MessageManager.add(session_id, role="assistant", content=full_reply)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{session_id}")
async def chat_sync_endpoint(session_id: str, body: ChatRequest) -> ChatResponse:
    """Non-streaming chat (fallback)."""
    session = await SessionManager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    await MessageManager.add(session_id, role="user", content=body.message)

    messages = await MessageManager.list_by_session(session_id)
    history = [{"role": m.role, "content": m.content} for m in messages]

    agent = get_agent()
    reply = await agent.chat_sync(history)

    if reply.strip():
        await MessageManager.add(session_id, role="assistant", content=reply)

    return ChatResponse(reply=reply)
