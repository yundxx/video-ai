from __future__ import annotations

from typing import Mapping, Any, List

from .inline import InlineExecutionAdapter, UnavailableExecutionAdapter
from .protocols import EventBusAdapter
from .storage import LocalObjectStorageAdapter


class InMemoryEventBus:
    name = "memory"

    def __init__(self) -> None:
        self.events = []

    def publish(self, topic: str, payload: Mapping[str, Any]) -> None:
        self.events.append({"topic": topic, "payload": dict(payload)})


def build_execution_adapter(name: str):
    if name == "inline":
        return InlineExecutionAdapter()
    if name == "celery":
        return UnavailableExecutionAdapter(
            "celery", "Celery extra is not installed; install the celery profile before selecting this backend"
        )
    if name == "temporal":
        return UnavailableExecutionAdapter(
            "temporal", "Temporal extra is not installed; install the temporal profile before selecting this backend"
        )
    return UnavailableExecutionAdapter(name, "unknown execution backend")


def build_storage_adapter(name: str, root):
    if name == "local":
        return LocalObjectStorageAdapter(root)
    return LocalObjectStorageAdapter(root)


def available_execution_adapters() -> List[str]:
    return ["inline", "celery", "temporal"]


def available_storage_adapters() -> List[str]:
    return ["local", "s3"]
