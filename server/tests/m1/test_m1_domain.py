from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.contexts.rights_governance.domain.authorization import (
    GrantView,
    effective_grant_status,
    is_production_authorized,
    normalize_scopes,
    validate_subject,
    validate_validity,
)
from app.contexts.workspace_assets.domain.workspace import (
    can_assign_owner,
    can_create_project,
    can_manage_asset,
    can_manage_members,
    can_manage_project,
    can_manage_rights,
    can_read_all_workspace,
    can_restore,
    classify_upload_filename,
    sanitize_upload_filename,
    validate_aspect_ratio,
    validate_upload_size,
)
from app.shared_kernel.errors import ValidationError

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def test_upload_filename_whitelist_sanitizes_paths_and_classifies_kind() -> None:
    base, ext, kind, mime = classify_upload_filename(r"..\..\private\clip.MP4")
    assert (base, ext, kind, mime) == ("clip.MP4", ".mp4", "video", "video/mp4")
    assert sanitize_upload_filename("/tmp/person.png") == "person.png"
    assert classify_upload_filename("voice.m4a")[2:] == ("audio", "audio/mp4")
    assert classify_upload_filename("photo.jpeg")[2:] == ("image", "image/jpeg")
    for bad in ("script.sh", "movie.exe", "noext", ".hidden", "bad\x00.png", "..", ""):
        with pytest.raises(ValidationError):
            classify_upload_filename(bad)
    with pytest.raises(ValidationError) as caught:
        classify_upload_filename("evil.html")
    assert caught.value.code == "unsupported_media_type"
    assert caught.value.status_code == 415


def test_upload_size_aspect_and_project_input_validation() -> None:
    validate_upload_size(1, 2)
    validate_upload_size(2, 2)
    with pytest.raises(ValidationError) as empty:
        validate_upload_size(0, 2)
    assert empty.value.code == "empty_upload"
    with pytest.raises(ValidationError) as large:
        validate_upload_size(3, 2)
    assert large.value.code == "file_too_large" and large.value.status_code == 413
    for aspect in ("9:16", "16:9", "1:1"):
        assert validate_aspect_ratio(aspect) == aspect
    with pytest.raises(ValidationError):
        validate_aspect_ratio("4:3")


def test_confirmed_rbac_matrix_pure_rules() -> None:
    assert can_create_project("owner") and can_create_project("admin") and can_create_project("creator")
    assert not can_create_project("reviewer") and not can_create_project("operator")
    assert can_manage_project("admin", "a", "someone")
    assert can_manage_project("creator", "mine", "mine")
    assert not can_manage_project("creator", "other", "mine")
    assert not can_manage_project("reviewer", "r", "r")
    assert can_manage_asset("creator", "c", "c", "owner")
    assert can_manage_asset("creator", "owner", "other", "owner")
    assert not can_manage_asset("creator", "c", "other", "owner")
    assert can_restore("owner") and can_restore("admin")
    assert not can_restore("creator") and not can_restore("reviewer")
    assert can_read_all_workspace("reviewer") and can_read_all_workspace("operator")
    assert not can_read_all_workspace("creator")
    assert can_manage_rights("reviewer") and can_manage_rights("admin")
    assert not can_manage_rights("creator") and not can_manage_rights("operator")
    assert can_manage_members("owner") and can_manage_members("admin")
    assert not can_manage_members("reviewer")
    assert can_assign_owner("owner") and not can_assign_owner("admin")


def test_authorization_scope_and_window_validation() -> None:
    assert normalize_scopes(["publish", "edit", "publish"]) == ("publish", "edit")
    with pytest.raises(ValidationError):
        normalize_scopes([])
    with pytest.raises(ValidationError):
        normalize_scopes(["sell_private_data"])
    assert validate_subject("voice", "  配音师甲  ") == ("voice", "配音师甲")
    with pytest.raises(ValidationError):
        validate_subject("robot", "x")
    with pytest.raises(ValidationError):
        validate_subject("person", " ")
    start, end = validate_validity(NOW, NOW + timedelta(days=1))
    assert (start, end) == (NOW, NOW + timedelta(days=1))
    assert validate_validity(NOW, None) == (NOW, None)
    with pytest.raises(ValidationError):
        validate_validity(NOW, NOW)


def test_effective_authorization_status_and_fail_closed_production_gate() -> None:
    assert effective_grant_status(revoked=True, valid_from=NOW, valid_until=None, now=NOW) == "revoked"
    assert effective_grant_status(revoked=False, valid_from=NOW + timedelta(hours=1), valid_until=None, now=NOW) == "pending"
    assert effective_grant_status(revoked=False, valid_from=NOW - timedelta(hours=1), valid_until=None, now=NOW) == "active"
    assert effective_grant_status(revoked=False, valid_from=NOW - timedelta(days=2), valid_until=NOW, now=NOW) == "expired"
    active = GrantView(("edit", "publish"), "active", NOW - timedelta(hours=1), NOW + timedelta(hours=1))
    pending = GrantView(("publish",), "active", NOW + timedelta(hours=1), None)
    expired = GrantView(("publish",), "active", NOW - timedelta(days=2), NOW - timedelta(hours=1))
    revoked = GrantView(("publish",), "revoked", NOW - timedelta(hours=1), NOW + timedelta(hours=1))
    assert is_production_authorized([active], "publish", NOW)
    assert not is_production_authorized([active], "commercial_use", NOW)
    assert not is_production_authorized([pending, expired, revoked], "publish", NOW)
    assert not is_production_authorized([], "publish", NOW)
    assert not is_production_authorized([active], "not-a-scope", NOW)
