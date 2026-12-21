from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache(maxsize=8)
def _engine_for_url(url: str) -> Engine:
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)


def get_engine() -> Engine:
    """Return the engine for the current settings (tests can switch it by clearing caches)."""

    return _engine_for_url(get_settings().database_url)


def get_session_factory() -> sessionmaker:
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False, expire_on_commit=False)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def init_db() -> None:
    # Importing the legacy models also imports the identity tables; the platform aggregate
    # imports every context-owned ORM model. Alembic is the production schema authority.
    from . import models  # noqa: F401
    from .platform.persistence import models as _owned_models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())


def get_db() -> Generator[Session, None, None]:
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
