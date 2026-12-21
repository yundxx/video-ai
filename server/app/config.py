from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Literal, Optional

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Secrets are read from env/.env and never echoed by APIs."""

    app_name: str = "cloudcut-ai-server"
    app_version: str = "0.2.0-m0"
    environment: str = "local"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://cloudcut_app:cloudcut_local_dev@127.0.0.1:55432/cloudcut"
    migration_database_url: Optional[str] = None
    execution_backend: Literal["inline", "celery", "temporal"] = "inline"
    object_storage_backend: Literal["local", "s3"] = "local"
    object_storage_root: str = "./.data/objects"
    max_upload_bytes: int = 2 * 1024 * 1024 * 1024
    default_timeout_seconds: int = 120
    max_retries: int = 2
    auto_create_schema: bool = False

    redis_url: str = "redis://127.0.0.1:56379/0"
    redis_key_prefix: str = "cloudcut"

    jwt_secret: str = "local-development-secret-change-before-any-deployment"
    jwt_issuer: str = "cloudcut-ai"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    invitation_ttl_hours: int = 72
    auth_rate_limit_attempts: int = 20
    auth_rate_limit_window_seconds: int = 60
    budget_hold_ttl_seconds: int = 300

    bootstrap_admin_email: str = ""
    bootstrap_admin_password: Optional[SecretStr] = None
    bootstrap_admin_name: str = "云剪管理员"
    bootstrap_tenant_name: str = "默认工作区"
    bootstrap_tenant_slug: str = "default"

    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    chromium_path: str = ""

    dashscope_api_key: Optional[SecretStr] = None
    dashscope_base_url: str = "https://dashscope.aliyuncs.com"
    minimax_api_key: Optional[SecretStr] = None
    minimax_base_url: str = "https://api.minimax.chat"
    cors_origins: List[str] = []

    model_config = SettingsConfigDict(env_prefix="YC_", env_file=".env", extra="ignore")

    @property
    def object_root(self) -> Path:
        return Path(self.object_storage_root)

    @property
    def access_token_seconds(self) -> int:
        return self.access_token_minutes * 60

    @property
    def refresh_token_seconds(self) -> int:
        return self.refresh_token_days * 86400

    @property
    def invitation_seconds(self) -> int:
        return self.invitation_ttl_hours * 3600


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
