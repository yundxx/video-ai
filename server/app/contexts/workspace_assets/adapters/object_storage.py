from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

from app.config import get_settings
from app.shared_kernel.errors import ValidationError


class LocalObjectStorage:
    """Tenant-prefixed local blob adapter; media bytes never enter the relational database."""

    def __init__(self, root: Path | None = None) -> None:
        self._configured_root = root
        self._active_root: Path | None = None

    @property
    def root(self) -> Path:
        if self._configured_root is not None:
            return self._configured_root
        return get_settings().object_root

    def ensure_root(self) -> Path:
        root = self.root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        (root / ".uploads").mkdir(parents=True, exist_ok=True)
        return root

    def new_temp_path(self) -> Path:
        root = self.ensure_root()
        return root / ".uploads" / f"{uuid4().hex}.part"

    def _resolve_key(self, object_key: str) -> Path:
        if not object_key or object_key.startswith("/") or "\\" in object_key:
            raise ValidationError("对象 key 非法", code="invalid_object_key")
        root = self.ensure_root()
        candidate = (root / object_key).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValidationError("对象路径越界", code="invalid_object_key") from exc
        return candidate

    def commit_temp(self, temp_path: Path, object_key: str) -> bool:
        """Atomically install a temp blob; return True when this call created the final blob."""

        destination = self._resolve_key(object_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass
            return False
        os.replace(str(temp_path), str(destination))
        return True

    def discard(self, temp_path: Path) -> None:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass

    def resolve(self, object_key: str) -> Path:
        path = self._resolve_key(object_key)
        if not path.is_file():
            raise FileNotFoundError(object_key)
        return path
