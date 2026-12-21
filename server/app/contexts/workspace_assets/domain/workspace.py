from __future__ import annotations

from pathlib import PurePosixPath

from app.shared_kernel.errors import ValidationError
from app.shared_kernel.principal import ADMIN_ROLES, ROLE_CREATOR, ROLE_OPERATOR, ROLE_REVIEWER

ALLOWED_MEDIA_EXTENSIONS = {
    ".mp4": ("video", "video/mp4"),
    ".mov": ("video", "video/quicktime"),
    ".m4v": ("video", "video/x-m4v"),
    ".mp3": ("audio", "audio/mpeg"),
    ".wav": ("audio", "audio/wav"),
    ".m4a": ("audio", "audio/mp4"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".png": ("image", "image/png"),
    ".webp": ("image", "image/webp"),
}
ALLOWED_ASPECT_RATIOS = frozenset({"9:16", "16:9", "1:1"})
VIDEO_SOURCE_ROLES = frozenset({"visual", "voiceover", "music", "reference"})


def sanitize_upload_filename(filename: str) -> str:
    """Discard both POSIX and Windows client paths; storage never uses the client path."""

    raw = (filename or "").replace("\\", "/")
    base = PurePosixPath(raw).name.strip()
    if not base or base in {".", ".."} or "\x00" in base or len(base) > 255:
        raise ValidationError("文件名无效或过长", code="invalid_filename")
    return base


def classify_upload_filename(filename: str) -> tuple[str, str, str, str]:
    """Return (sanitized filename, extension, kind, canonical mime) by strict extension whitelist."""

    base = sanitize_upload_filename(filename)
    suffix = PurePosixPath(base).suffix.lower()
    if suffix not in ALLOWED_MEDIA_EXTENSIONS:
        raise ValidationError(
            "仅支持 mp4/mov/m4v、mp3/wav/m4a、jpg/jpeg/png/webp",
            code="unsupported_media_type",
            status_code=415,
            details={"extension": suffix},
        )
    kind, mime = ALLOWED_MEDIA_EXTENSIONS[suffix]
    return base, suffix, kind, mime


def validate_upload_size(size_bytes: int, max_upload_bytes: int) -> None:
    if size_bytes <= 0:
        raise ValidationError("素材文件不能为空", code="empty_upload")
    if size_bytes > max_upload_bytes:
        raise ValidationError(
            "素材超过允许的最大上传大小",
            code="file_too_large",
            status_code=413,
            details={"size_bytes": size_bytes, "max_upload_bytes": max_upload_bytes},
        )


def validate_aspect_ratio(value: str) -> str:
    if value not in ALLOWED_ASPECT_RATIOS:
        raise ValidationError(
            "画幅仅支持 9:16、16:9 或 1:1", code="invalid_aspect_ratio", details={"allowed": sorted(ALLOWED_ASPECT_RATIOS)}
        )
    return value


def can_create_project(role: str) -> bool:
    return role in ADMIN_ROLES or role == ROLE_CREATOR


def can_read_all_workspace(role: str) -> bool:
    return role != ROLE_CREATOR


def can_manage_project(role: str, user_id: str, created_by: str) -> bool:
    return role in ADMIN_ROLES or (role == ROLE_CREATOR and user_id == created_by)


def can_manage_asset(
    role: str, user_id: str, asset_created_by: str, project_created_by: str
) -> bool:
    return role in ADMIN_ROLES or (
        role == ROLE_CREATOR and (user_id == asset_created_by or user_id == project_created_by)
    )


def can_restore(role: str) -> bool:
    return role in ADMIN_ROLES


def can_manage_rights(role: str) -> bool:
    return role in ADMIN_ROLES or role == ROLE_REVIEWER


def can_manage_members(role: str) -> bool:
    return role in ADMIN_ROLES


def can_assign_owner(role: str) -> bool:
    return role == "owner"


def validate_source_role_kind(role: str, kind: str) -> str:
    if role not in VIDEO_SOURCE_ROLES:
        raise ValidationError(
            "来源角色仅支持 visual、voiceover、music、reference",
            code="invalid_source_role", details={"allowed": sorted(VIDEO_SOURCE_ROLES)},
        )
    allowed = {
        "visual": {"video", "image"},
        "voiceover": {"audio"},
        "music": {"audio"},
        "reference": {"video", "audio", "image"},
    }
    if kind not in allowed[role]:
        raise ValidationError(
            "素材类型与来源角色不匹配",
            code="source_role_kind_mismatch",
            status_code=422,
            details={"role": role, "kind": kind, "allowed_kinds": sorted(allowed[role])},
        )
    return role
