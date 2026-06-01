"""FastAPI application entry point for Web Office Agent (WCA)."""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from wca.config import settings
from wca.routes.chat import router as chat_router
from wca.routes.files import router as files_router
from wca.routes.sessions import router as sessions_router
from wca.sessions.manager import init_db

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("=" * 60)
    logger.info("  Web Office Agent (WCA) v0.1.0")
    logger.info("  Model: %s @ %s", settings.deepseek_model, settings.deepseek_base_url)
    logger.info("  Database: %s", settings.database_url)
    logger.info("  Uploads: %s", settings.upload_path)
    logger.info("=" * 60)

    # Initialize database tables
    await init_db()

    yield

    logger.info("WCA shutting down.")


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Web Office Agent",
    version="0.1.0",
    description="AI-powered Office document editing via DeepSeek + OfficeCLI",
    lifespan=lifespan,
)

# CORS — allow frontend dev server
origins = [o.strip() for o in settings.cors_origins.split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(sessions_router)
app.include_router(chat_router)
app.include_router(files_router)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": "0.1.0"}


# ---------------------------------------------------------------------------
# Direct run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "wca.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )
