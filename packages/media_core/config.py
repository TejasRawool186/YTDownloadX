"""Typed application configuration with SRS Section 12.3 defaults."""

from __future__ import annotations

import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_media_root() -> Path:
    return Path(os.path.join(tempfile.gettempdir(), "ytdownloadx_v2"))


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="YTDX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_mode: Literal["local_private", "hosted_auth"] = "local_private"
    public_base_url: str = "http://127.0.0.1:3000"
    approved_source_hosts: list[str] = Field(default_factory=list)

    media_root: Path = Field(default_factory=_default_media_root)
    database_url: str | None = None
    session_secret: str = "dev-local-only-change-in-production"

    max_active_transfers: int = 1
    max_active_encodes: int = 1
    max_metadata_tasks: int = 2
    max_batch_items: int = 50
    max_upload_bytes: int = 10 * 1024 * 1024 * 1024  # 10 GiB
    max_upload_part_bytes: int = 32 * 1024 * 1024  # 32 MiB per chunk
    max_job_runtime_seconds: int = 7200
    max_network_retries: int = 3
    min_free_disk_bytes: int = 5 * 1024 * 1024 * 1024  # 5 GiB

    artifact_ttl_hours: int = 48
    share_ttl_minutes: int = 10
    metadata_ttl_minutes: int = 10

    use_external_transfer: bool = False
    use_gpu_encoder: bool = False

    def resolved_database_url(self) -> str:
        """Return configured DATABASE_URL or default SQLite DB under media_root."""
        if self.database_url:
            return self.database_url
        db_path = (self.media_root / "ytdownloadx.db").resolve()
        return f"sqlite:///{db_path.as_posix()}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
