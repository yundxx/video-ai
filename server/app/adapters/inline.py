from __future__ import annotations

from datetime import datetime
from typing import Dict

from .protocols import ExecutionAdapter, ExecutionRequest, ExecutionResult


class InlineExecutionAdapter:
    name = "inline"

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        return ExecutionResult(
            execution_id=request.execution_id,
            status="succeeded",
            output={
                "task_type": request.task_type,
                "accepted_payload": dict(request.payload),
                "adapter": self.name,
                "attempt": request.attempt,
                "completed_at": datetime.utcnow().isoformat() + "Z",
            },
        )

    def cancel(self, execution_id: str) -> bool:
        return False


class UnavailableExecutionAdapter:
    def __init__(self, name: str, reason: str) -> None:
        self.name = name
        self.reason = reason

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        return ExecutionResult(
            execution_id=request.execution_id,
            status="failed",
            error=self.reason,
        )

    def cancel(self, execution_id: str) -> bool:
        return False
