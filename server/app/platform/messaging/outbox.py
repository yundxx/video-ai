from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.shared_kernel.events import EventEnvelope, new_event
from app.shared_kernel.ids import new_id


def append_outbox(
    session: Session,
    envelope: EventEnvelope,
    *,
    available_at: Optional[datetime] = None,
) -> None:
    from app.platform.persistence.models import OutboxEventModel

    session.add(
        OutboxEventModel(
            id=envelope.event_id,
            tenant_id=envelope.tenant_id,
            aggregate_type=envelope.aggregate_type,
            aggregate_id=envelope.aggregate_id,
            aggregate_version=envelope.aggregate_version,
            event_type=envelope.event_type,
            correlation_id=envelope.correlation_id,
            occurred_at=envelope.occurred_at,
            payload=envelope.payload,
            schema_version=envelope.schema_version,
            available_at=available_at or envelope.occurred_at,
            published_at=None,
            attempts=0,
        )
    )


def budget_event(
    event_type: str,
    *,
    tenant_id: str,
    budget_id: str,
    version: int,
    payload: Dict[str, Any],
    correlation_id: Optional[str] = None,
) -> EventEnvelope:
    return new_event(
        event_type,
        "VideoBudget",
        budget_id,
        version,
        tenant_id,
        payload=payload,
        correlation_id=correlation_id,
    )
