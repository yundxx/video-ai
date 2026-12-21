from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "cloudcut-ai-server"
    environment: str = "local"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./cloudcut.db"
    execution_backend: Literal["inline", "celery", "temporal"] = "inline"
    object_storage_backend: Literal["local", "s3"] = "local"
    object_storage_root: str = "./.data/objects"
    default_timeout_seconds: int = 120
    max_retries: int = 2
    model_config = SettingsConfigDict(env_prefix="YC_", env_file=".env", extra="ignore")

    @property
    def object_root(self) -> Path:
        return Path(self.object_storage_root)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
