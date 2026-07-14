"""Application configuration for the CLOSEOUT worker service.

Settings are read from the environment (12-factor). Local single-user mode
defaults to SQLite so the app runs with zero external services; production
deployments point ``CLOSEOUT_DATABASE_URL`` at PostgreSQL.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root data dir (holds sqlite db, cloned repos, uploads, backups).
DATA_DIR = Path(os.environ.get("CLOSEOUT_DATA_DIR", "./.closeout-data")).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CLOSEOUT_",
        env_file=os.environ.get("CLOSEOUT_ENV_FILE", ".env"),
        extra="ignore",
    )

    # --- Core ---
    app_name: str = "CLOSEOUT"
    environment: str = Field(default="development")  # development | production
    data_dir: Path = DATA_DIR

    # --- Database ---
    # e.g. postgresql+psycopg2://closeout:closeout@db:5432/closeout
    database_url: str = Field(default=f"sqlite:///{DATA_DIR / 'closeout.db'}")

    # --- Security ---
    # 32-byte urlsafe base64 key used to derive the Fernet vault key. In prod,
    # set this to a strong random value and keep it secret.
    secret_key: str = Field(default="dev-only-insecure-change-me-please-32b!!")
    # Session cookie name + lifetime.
    session_cookie: str = "closeout_session"
    session_max_age_seconds: int = 60 * 60 * 24 * 14  # 14 days
    # Vault (encrypted credentials) idle auto-lock in seconds.
    vault_idle_timeout_seconds: int = 60 * 30  # 30 minutes
    cookie_secure: bool = Field(default=False)  # set true behind HTTPS in prod
    cookie_samesite: str = "lax"

    # --- Rate limiting (token bucket per IP) ---
    rate_limit_window_seconds: int = 60
    rate_limit_max_requests: int = 240
    auth_rate_limit_max_requests: int = 12  # stricter for /auth endpoints

    # --- CORS / origins (the Next.js frontend proxies same-origin by default) ---
    allowed_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")

    # --- GitHub App (optional; PAT is the fallback) ---
    github_app_id: str | None = None
    github_app_private_key: str | None = None
    github_app_client_id: str | None = None
    github_app_client_secret: str | None = None
    github_api_base: str = "https://api.github.com"

    # --- Sandbox ---
    sandbox_enabled: bool = Field(default=True)
    sandbox_image: str = "python:3.11-slim"
    sandbox_cpu_limit: str = "1.0"
    sandbox_memory_limit: str = "1g"
    sandbox_timeout_seconds: int = 900
    sandbox_pids_limit: int = 256
    sandbox_network: str = "none"  # 'none' by default; per-job override to 'bridge'
    sandbox_max_output_bytes: int = 2_000_000

    # --- Worker ---
    worker_poll_interval_seconds: float = 1.0
    run_inprocess_worker: bool = Field(default=True)  # single-container convenience

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "repos").mkdir(exist_ok=True)
    (settings.data_dir / "uploads").mkdir(exist_ok=True)
    (settings.data_dir / "backups").mkdir(exist_ok=True)
    return settings
