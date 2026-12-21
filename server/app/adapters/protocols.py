from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Protocol


@dataclass(frozen=True)
class ExecutionRequest:
    execution_id: str
    task_id: str
    task_type: str
    payload: Mapping[str, Any]
    timeout_seconds: int
    attempt: int


@dataclass(frozen=True)
class ExecutionResult:
    execution_id: str
    status: str
    output: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


class ExecutionAdapter(Protocol):
    name: str

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute one task and return a serializable result."""

    def cancel(self, execution_id: str) -> bool:
        """Request cancellation; adapters may return false when unsupported."""


class ObjectStorageAdapter(Protocol):
    name: str

    def put(self, key: str, content: bytes, content_type: str = "application/octet-stream") -> str:
        ...

    def get(self, key: str) -> bytes:
        ...

    def delete(self, key: str) -> None:
        ...


class EventBusAdapter(Protocol):
    name: str

    def publish(self, topic: str, payload: Mapping[str, Any]) -> None:
        ...


@dataclass(frozen=True)
class StoredObject:
    key: str
    path: Path
    content_type: str
    created_at: datetime
