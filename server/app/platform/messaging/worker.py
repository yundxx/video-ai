from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.platform.persistence.context import tenant_session
from app.shared_kernel.ids import new_id


@dataclass(frozen=True)
class ClaimedEvent:
    id: str
    tenant_id: str
    event_type: str
    aggregate_id: str
    payload: Dict[str, Any]
    attempt: int


class EventPublisherPort(Protocol):
    def publish(self, event: ClaimedEvent) -> None: ...


class OutboxWorker:
    """Minimal per-tenant outbox worker. RLS prevents the worker from scanning other tenants."""

    def __init__(self, publisher: EventPublisherPort, max_attempts: int = 5) -> None:
        self.publisher = publisher
        self.max_attempts = max_attempts

    def run_once(self, tenant_id: str, limit: int = 20) -> List[str]:
        from app.platform.persistence.models import OutboxEventModel

        processed: List[str] = []
        now = datetime.now(timezone.utc)
        with tenant_session(tenant_id) as session:
            stmt = (
                select(OutboxEventModel)
                .where(
                    OutboxEventModel.tenant_id == tenant_id,
                    OutboxEventModel.published_at.is_(None),
                    OutboxEventModel.available_at <= now,
                    OutboxEventModel.attempts < self.max_attempts,
                )
                .order_by(OutboxEventModel.occurred_at, OutboxEventModel.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            rows = list(session.scalars(stmt))
            # Publish before commit, mark only after the port accepts the event. A duplicate
            # delivery after a crash is safe because consumers use the stable event id.
            for row in rows:
                claimed = ClaimedEvent(
                    id=row.id,
                    tenant_id=row.tenant_id,
                    event_type=row.event_type,
                    aggregate_id=row.aggregate_id,
                    payload=dict(row.payload or {}),
                    attempt=row.attempts + 1,
                )
                try:
                    self.publisher.publish(claimed)
                except Exception as exc:  # adapter failures stay on the outbox row
                    row.attempts += 1
                    row.last_error = type(exc).__name__
                    row.available_at = datetime.now(timezone.utc)
                    session.flush()
                    continue
                row.published_at = datetime.now(timezone.utc)
                row.attempts += 1
                row.last_error = None
                processed.append(row.id)
            session.flush()
        return processed


class InMemoryPublisher:
    def __init__(self) -> None:
        self.events: List[ClaimedEvent] = []

    def publish(self, event: ClaimedEvent) -> None:
        self.events.append(event)
