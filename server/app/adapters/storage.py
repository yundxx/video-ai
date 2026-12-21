from __future__ import annotations

from pathlib import Path
from typing import Dict

from .protocols import ObjectStorageAdapter


class LocalObjectStorageAdapter:
    name = "local"

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        candidate = (self.root / key).resolve()
        root = self.root.resolve()
        if root not in candidate.parents and candidate != root:
            raise ValueError("object key escapes storage root")
        return candidate

    def put(self, key: str, content: bytes, content_type: str = "application/octet-stream") -> str:
        path = self._safe_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return "file://" + str(path)

    def get(self, key: str) -> bytes:
        return self._safe_path(key).read_bytes()

    def delete(self, key: str) -> None:
        path = self._safe_path(key)
        if path.exists():
            path.unlink()
