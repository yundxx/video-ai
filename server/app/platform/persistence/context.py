from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_session_factory


def set_tenant_context(session: Session, tenant_id: str, user_id: Optional[str] = None) -> None:
    """Set transaction-local RLS context. No-op on the legacy SQLite compatibility path."""

    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return
    session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"), {"tenant_id": str(tenant_id)}
    )
    if user_id is not None:
        session.execute(text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(user_id)})


def set_user_context(session: Session, user_id: str) -> None:
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return
    session.execute(text("SELECT set_config('app.tenant_id', '', true)"))
    session.execute(text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(user_id)})


@contextmanager
def session_scope() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        with session.begin():
            yield session
    finally:
        session.close()


@contextmanager
def tenant_session(tenant_id: str, user_id: Optional[str] = None) -> Iterator[Session]:
    """Open a fresh session and bind the tenant for exactly this transaction."""

    session = get_session_factory()()
    try:
        with session.begin():
            set_tenant_context(session, tenant_id, user_id)
            yield session
    finally:
        session.close()
