from __future__ import annotations

from datetime import datetime
from typing import Tuple
from uuid import uuid4

from sqlalchemy.orm import Session

from ..adapters.protocols import ExecutionRequest
from ..adapters.registry import build_execution_adapter
from ..config import Settings
from ..models import Task, TaskLog


class TaskRunner:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def run(self, db: Session, task: Task) -> Tuple[Task, str, bool]:
        if task.status == "running":
            raise ValueError("task is already running")
        if task.status == "cancelled":
            raise ValueError("cancelled task cannot run")

        execution_id = str(uuid4())
        adapter_name = task.adapter or self.settings.execution_backend
        adapter = build_execution_adapter(adapter_name)
        max_attempts = max(1, self.settings.max_retries + 1)
        task.status = "running"
        task.started_at = datetime.utcnow()
        task.error_message = None
        db.add(task)
        db.commit()

        final_error = None
        for attempt in range(1, max_attempts + 1):
            task.attempts += 1
            request = ExecutionRequest(
                execution_id=execution_id,
                task_id=task.id,
                task_type=task.task_type,
                payload=task.input_payload or {},
                timeout_seconds=task.timeout_seconds or self.settings.default_timeout_seconds,
                attempt=attempt,
            )
            result = adapter.execute(request)
            if result.status == "succeeded":
                task.status = "succeeded"
                task.output_payload = result.output
                task.error_message = None
                task.finished_at = datetime.utcnow()
                db.add(TaskLog(task_id=task.id, level="info", message="task succeeded", context={"execution_id": execution_id}))
                db.commit()
                db.refresh(task)
                return task, execution_id, False
            final_error = result.error or "execution failed"
            task.error_message = final_error
            if attempt < max_attempts:
                db.add(TaskLog(task_id=task.id, level="warning", message="task retry scheduled", context={"attempt": attempt, "error": final_error}))
                db.commit()

        task.status = "failed"
        task.finished_at = datetime.utcnow()
        db.add(TaskLog(task_id=task.id, level="error", message="task failed", context={"execution_id": execution_id, "error": final_error}))
        db.commit()
        db.refresh(task)
        return task, execution_id, False

    def cancel(self, db: Session, task: Task) -> Task:
        if task.status in {"succeeded", "failed", "cancelled"}:
            return task
        task.status = "cancelled"
        task.finished_at = datetime.utcnow()
        db.add(task)
        db.add(TaskLog(task_id=task.id, level="info", message="task cancelled", context={}))
        db.commit()
        db.refresh(task)
        return task
