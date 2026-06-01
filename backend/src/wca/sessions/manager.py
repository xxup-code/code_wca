"""Session manager — CRUD operations for sessions, messages, and files."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import selectinload

from wca.config import settings
from wca.sessions.models import Base, FileModel, MessageModel, SessionModel

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Engine & session factory
# ---------------------------------------------------------------------------

engine = create_async_engine(settings.database_url, echo=False)
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Create all tables (run at startup)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database initialized: %s", settings.database_url)


async def get_db() -> AsyncSession:
    """Yield an async session for dependency injection."""
    async with async_session_factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Session CRUD
# ---------------------------------------------------------------------------

class SessionManager:
    """Async CRUD for conversation sessions."""

    @staticmethod
    async def create(title: str = "New Session") -> SessionModel:
        s = SessionModel(title=title)
        async with async_session_factory() as db:
            db.add(s)
            await db.commit()
            await db.refresh(s)
        return s

    @staticmethod
    async def list_all() -> Sequence[SessionModel]:
        async with async_session_factory() as db:
            result = await db.execute(
                select(SessionModel)
                .options(
                    selectinload(SessionModel.messages),
                    selectinload(SessionModel.files),
                )
                .order_by(SessionModel.updated_at.desc())
            )
            return result.scalars().all()

    @staticmethod
    async def get(session_id: str) -> SessionModel | None:
        async with async_session_factory() as db:
            result = await db.execute(
                select(SessionModel)
                .options(
                    selectinload(SessionModel.messages),
                    selectinload(SessionModel.files),
                )
                .where(SessionModel.id == session_id)
            )
            return result.scalar_one_or_none()

    @staticmethod
    async def update_title(session_id: str, title: str) -> None:
        async with async_session_factory() as db:
            await db.execute(
                update(SessionModel)
                .where(SessionModel.id == session_id)
                .values(title=title, updated_at=datetime.now(timezone.utc))
            )
            await db.commit()

    @staticmethod
    async def delete(session_id: str) -> bool:
        async with async_session_factory() as db:
            s = await db.get(SessionModel, session_id)
            if s is None:
                return False
            await db.delete(s)
            await db.commit()
        return True

    @staticmethod
    async def touch(session_id: str) -> None:
        """Update the updated_at timestamp without changing other fields."""
        async with async_session_factory() as db:
            await db.execute(
                update(SessionModel)
                .where(SessionModel.id == session_id)
                .values(updated_at=datetime.now(timezone.utc))
            )
            await db.commit()


# ---------------------------------------------------------------------------
# Message CRUD
# ---------------------------------------------------------------------------

class MessageManager:
    """Async CRUD for chat messages."""

    @staticmethod
    async def add(
        session_id: str,
        role: str,
        content: str,
        tool_calls: str | None = None,
    ) -> MessageModel:
        m = MessageModel(
            session_id=session_id, role=role, content=content, tool_calls=tool_calls,
        )
        async with async_session_factory() as db:
            db.add(m)
            await db.commit()
            await db.refresh(m)
        # Touch session
        await SessionManager.touch(session_id)
        return m

    @staticmethod
    async def list_by_session(session_id: str) -> Sequence[MessageModel]:
        async with async_session_factory() as db:
            result = await db.execute(
                select(MessageModel)
                .where(MessageModel.session_id == session_id)
                .order_by(MessageModel.created_at)
            )
            return result.scalars().all()


# ---------------------------------------------------------------------------
# File CRUD
# ---------------------------------------------------------------------------

class FileManager:
    """Async CRUD for uploaded document files."""

    @staticmethod
    async def add(
        session_id: str,
        original_name: str,
        stored_path: str,
        doc_type: str,
        size_bytes: int,
    ) -> FileModel:
        f = FileModel(
            session_id=session_id,
            original_name=original_name,
            stored_path=stored_path,
            doc_type=doc_type,
            size_bytes=size_bytes,
        )
        async with async_session_factory() as db:
            db.add(f)
            await db.commit()
            await db.refresh(f)
        return f

    @staticmethod
    async def list_by_session(session_id: str) -> Sequence[FileModel]:
        async with async_session_factory() as db:
            result = await db.execute(
                select(FileModel).where(FileModel.session_id == session_id)
            )
            return result.scalars().all()

    @staticmethod
    async def get(file_id: str) -> FileModel | None:
        async with async_session_factory() as db:
            return await db.get(FileModel, file_id)

    @staticmethod
    async def delete(file_id: str) -> bool:
        async with async_session_factory() as db:
            f = await db.get(FileModel, file_id)
            if f is None:
                return False
            await db.delete(f)
            await db.commit()
        return True
