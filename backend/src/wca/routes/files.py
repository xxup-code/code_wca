"""File management API — upload, list, preview proxy, download."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

from wca.config import settings
from wca.office.officecli import doc_type_from_filename, get_ocli
from wca.sessions.manager import (
    FileManager,
    SessionManager,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/files", tags=["files"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class FileOut(BaseModel):
    id: str
    original_name: str
    doc_type: str
    size_bytes: int
    created_at: str

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _allowed_extension(filename: str) -> bool:
    ext = Path(filename).suffix.lower()
    return ext in (".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".csv")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/{session_id}/upload", response_model=FileOut)
async def upload_file(session_id: str, file: UploadFile) -> FileOut:
    """Upload an Office document to a session."""
    session = await SessionManager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if not file.filename or not _allowed_extension(file.filename):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: .docx, .xlsx, .pptx, .csv",
        )

    # Determine doc type
    doc_type = doc_type_from_filename(file.filename)

    # Store file
    stored_name = f"{uuid.uuid4().hex}_{file.filename}"
    stored_path = settings.upload_path / stored_name

    content = await file.read()
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max: {settings.max_upload_size_mb}MB",
        )

    stored_path.write_bytes(content)

    # Save record
    record = await FileManager.add(
        session_id=session_id,
        original_name=file.filename,
        stored_path=stored_name,
        doc_type=doc_type,
        size_bytes=len(content),
    )

    return FileOut(
        id=record.id,
        original_name=record.original_name,
        doc_type=record.doc_type,
        size_bytes=record.size_bytes,
        created_at=record.created_at.isoformat(),
    )


@router.get("/{session_id}/list", response_model=list[FileOut])
async def list_files(session_id: str) -> list[FileOut]:
    session = await SessionManager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    records = await FileManager.list_by_session(session_id)
    return [
        FileOut(
            id=r.id,
            original_name=r.original_name,
            doc_type=r.doc_type,
            size_bytes=r.size_bytes,
            created_at=r.created_at.isoformat(),
        )
        for r in records
    ]


@router.get("/{session_id}/download/{file_id}")
async def download_file(session_id: str, file_id: str):
    """Download a file."""
    record = await FileManager.get(file_id)
    if record is None or record.session_id != session_id:
        raise HTTPException(status_code=404, detail="File not found")

    file_path = settings.upload_path / record.stored_path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")

    return FileResponse(
        file_path,
        media_type="application/octet-stream",
        filename=record.original_name,
    )


@router.delete("/{session_id}/{file_id}", status_code=204)
async def delete_file(session_id: str, file_id: str) -> None:
    record = await FileManager.get(file_id)
    if record is None or record.session_id != session_id:
        raise HTTPException(status_code=404, detail="File not found")

    # Delete from disk
    file_path = settings.upload_path / record.stored_path
    if file_path.exists():
        file_path.unlink()

    await FileManager.delete(file_id)


@router.get("/{session_id}/preview/{file_id}")
async def preview_file(session_id: str, file_id: str) -> HTMLResponse:
    """Return an HTML page that shows the OfficeCLI watch preview via iframe.

    The preview page starts an officecli watch process for the file and
    embeds the live HTML output.
    """
    record = await FileManager.get(file_id)
    if record is None or record.session_id != session_id:
        raise HTTPException(status_code=404, detail="File not found")

    file_path = settings.upload_path / record.stored_path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")

    # Compute a stable port for this file
    # (In production, use a port pool; for MVP, hash the file_id)
    port = settings.officecli_watch_port_base + (hash(file_id) % 1000)

    # Try to start watch if not already running
    ocli = get_ocli()
    await ocli.watch(record.doc_type, file_path, port)

    # Return an HTML page embedding the watch output via iframe
    watch_url = f"http://{settings.officecli_watch_host}:{port}"
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{record.original_name} — Preview</title>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ background: #f5f5f5; font-family: -apple-system, BlinkMacSystemFont, sans-serif; }}
  iframe {{ width: 100%; height: 100vh; border: none; }}
</style>
</head>
<body>
<iframe src="{watch_url}" title="Document Preview"></iframe>
</body>
</html>"""
    return HTMLResponse(content=html)
