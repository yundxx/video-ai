from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Tuple

from app.shared_kernel.clock import ensure_utc
from app.shared_kernel.errors import ValidationError

AUTHORIZATION_SCOPES = ("internal_review", "commercial_use", "edit", "publish")
AUTHORIZATION_SUBJECT_TYPES = ("person", "voice", "asset", "other")


@dataclass(frozen=True)
class GrantView:
    scopes: Tuple[str, ...]
    status: str
    valid_from: datetime
    valid_until: datetime | None


def normalize_scopes(scopes: Iterable[str]) -> Tuple[str, ...]:
    values = []
    for raw in scopes:
        scope = str(raw).strip()
        if scope not in AUTHORIZATION_SCOPES:
            raise ValidationError(
                "授权用途不在允许范围内",
                code="invalid_authorization_scope",
                details={"scope": scope, "allowed": list(AUTHORIZATION_SCOPES)},
            )
        if scope not in values:
            values.append(scope)
    if not values:
        raise ValidationError("授权至少需要选择一个用途范围", code="authorization_scope_required")
    return tuple(values)


def validate_subject(subject_type: str, subject_name: str) -> Tuple[str, str]:
    clean_type = subject_type.strip()
    clean_name = subject_name.strip()
    if clean_type not in AUTHORIZATION_SUBJECT_TYPES:
        raise ValidationError("授权主体类型无效", code="invalid_authorization_subject")
    if not clean_name or len(clean_name) > 160:
        raise ValidationError("授权主体名称长度必须在 1..160 之间", code="invalid_authorization_subject")
    return clean_type, clean_name


def validate_validity(valid_from: datetime, valid_until: datetime | None) -> Tuple[datetime, datetime | None]:
    start = ensure_utc(valid_from)
    end = ensure_utc(valid_until) if valid_until is not None else None
    if end is not None and end <= start:
        raise ValidationError("授权到期时间必须晚于生效时间", code="invalid_authorization_window")
    return start, end


def effective_grant_status(
    *,
    revoked: bool,
    valid_from: datetime,
    valid_until: datetime | None,
    now: datetime,
) -> str:
    if revoked:
        return "revoked"
    now = ensure_utc(now)
    if ensure_utc(valid_from) > now:
        return "pending"
    if valid_until is not None and ensure_utc(valid_until) <= now:
        return "expired"
    return "active"


def is_production_authorized(grants: Iterable[GrantView], required_scope: str, now: datetime) -> bool:
    """Fail closed unless at least one non-revoked grant covers scope and is active at `now`."""

    if required_scope not in AUTHORIZATION_SCOPES:
        return False
    for grant in grants:
        if required_scope not in grant.scopes:
            continue
        if effective_grant_status(
            revoked=grant.status == "revoked",
            valid_from=grant.valid_from,
            valid_until=grant.valid_until,
            now=now,
        ) == "active":
            return True
    return False
