"""Application configuration loaded from environment variables."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """WCA configuration. All values can be overridden via environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="WCA_",
    )

    # --- AI ---
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    anthropic_max_tokens: int = 4096

    # --- OfficeCLI ---
    officecli_path: str = "officecli"  # or absolute path to binary
    officecli_watch_host: str = "127.0.0.1"
    officecli_watch_port_base: int = 9000  # port = base + session_id_int

    # --- Database ---
    database_url: str = "sqlite+aiosqlite:///wca.db"

    # --- Storage ---
    upload_dir: str = "./uploads"
    max_upload_size_mb: int = 50

    # --- Server ---
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173"

    # --- Paths ---
    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parent.parent.parent.parent

    @property
    def upload_path(self) -> Path:
        p = Path(self.upload_dir)
        if not p.is_absolute():
            p = self.project_root / p
        p.mkdir(parents=True, exist_ok=True)
        return p


# Global singleton
settings = Settings()
