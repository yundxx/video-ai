from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import re
from typing import Any, Dict, Optional

from .ids import new_id


@dataclass(frozen=True)
class EventEnvelope:
    event_id: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    aggregate_version: int
    tenant_id: str
    occurred_at: datetime
    correlation_id: str
    payload: Dict[str, Any] = field(default_factory=dict)
    schema_version: int = 1

    def as_dict(self) -> Dict[str, Any]:
        value = asdict(self)
        value["occurred_at"] = self.occurred_at.astimezone(timezone.utc).isoformat()
        return value


def new_event(
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    aggregate_version: int,
    tenant_id: str,
    payload: Optional[Dict[str, Any]] = None,
    correlation_id: Optional[str] = None,
) -> EventEnvelope:
    return EventEnvelope(
        event_id=new_id(),
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        aggregate_version=aggregate_version,
        tenant_id=tenant_id,
        occurred_at=datetime.now(timezone.utc),
        correlation_id=correlation_id or new_id(),
        payload=payload or {},
    )


@dataclass(frozen=True)
class TaskEnvelope:
    """Durable task delivery shape; full Workflow orchestration lands in M2."""

    task_id: str
    tenant_id: str
    workflow_run_id: str
    stage_key: str
    input_revision: int
    attempt_no: int
    idempotency_key: str
    deadline_at: datetime
    correlation_id: str
    lease_token: Optional[str] = None
    fencing_token: Optional[int] = None
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not (1 <= self.input_revision):
            raise ValueError("input_revision must be >= 1")
        if not (1 <= self.attempt_no):
            raise ValueError("attempt_no must be >= 1")
        if not re.fullmatch(r"N(?:0[1-9]|1[0-9])", self.stage_key):
            raise ValueError("stage_key must be N01..N19")
