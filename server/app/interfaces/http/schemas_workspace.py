from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class CountPair(BaseModel):
    active: int = 0
    archived: int = 0


class WorkspaceOverviewRead(BaseModel):
    projects: CountPair
    videos: CountPair
    assets: CountPair
    active_authorizations: int = 0


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=5000)


class ProjectRead(BaseModel):
    id: str
    name: str
    description: str
    status: Literal["active", "archived"]
    created_by: str
    updated_by: str
    archived_by: Optional[str]
    archived_at: Optional[str]
    created_at: str
    updated_at: str
    version: int


class VideoCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)
    target_duration_seconds: Optional[int] = Field(default=None, ge=1, le=3600)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"


class VideoUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=5000)
    target_duration_seconds: Optional[int] = Field(default=None, ge=1, le=3600)
    aspect_ratio: Optional[Literal["9:16", "16:9", "1:1"]] = None


class VideoRead(BaseModel):
    id: str
    project_id: str
    title: str
    description: str
    target_duration_seconds: Optional[int]
    aspect_ratio: str
    status: Literal["active", "archived"]
    created_by: str
    archived_by: Optional[str]
    archived_at: Optional[str]
    created_at: str
    updated_at: str
    version: int
    budget_id: str
    limit_fen: int
    spent_fen: int
    reserved_fen: int
    uncertain_fen: int
    overage_fen: int
    remaining_fen: int
    budget_status: str
    billing_exception: bool
    hard_cap_fen: int = 1000


class VideoListResponse(BaseModel):
    items: List[VideoRead]
    total: int
    limit: int
    offset: int


class AssetUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    video_id: Optional[str] = Field(default=None, max_length=64)


class AssetRead(BaseModel):
    id: str
    project_id: str
    video_id: Optional[str]
    name: str
    original_filename: str
    media_type: str
    kind: Literal["video", "audio", "image"]
    size_bytes: int
    sha256: str
    object_key: str
    media_metadata: Dict[str, Any]
    status: Literal["active", "archived"]
    source: str
    created_by: str
    archived_by: Optional[str]
    archived_at: Optional[str]
    created_at: str
    updated_at: str
    version: int
    current_version_id: Optional[str] = None
    current_version_number: int = 0
    active_authorization_count: int
    expiring_authorization_count: int
    authorization_state: str


class AssetListResponse(BaseModel):
    items: List[AssetRead]
    total: int
    limit: int
    offset: int


class AssetUploadResponse(BaseModel):
    asset: AssetRead
    deduplicated: bool


class AssetVersionRead(BaseModel):
    id: str
    asset_id: str
    version_number: int
    name: str
    original_filename: str
    media_type: str
    kind: Literal["video", "audio", "image"]
    size_bytes: int
    sha256: str
    object_key: str
    media_metadata: Dict[str, Any]
    created_by: str
    created_at: str
    is_current: bool
    active_authorization_count: int
    expiring_authorization_count: int
    authorization_state: str


class AssetVersionUploadResponse(BaseModel):
    asset: AssetRead
    version: AssetVersionRead
    deduplicated: bool


class AuthorizationCreateRequest(BaseModel):
    subject_type: Literal["person", "voice", "asset", "other"]
    subject_name: str = Field(min_length=1, max_length=160)
    scopes: List[Literal["internal_review", "commercial_use", "edit", "publish"]] = Field(min_length=1, max_length=4)
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    evidence_ref: str = Field(min_length=1, max_length=500)
    notes: str = Field(default="", max_length=2000)
    asset_version_id: Optional[str] = Field(default=None, max_length=64)


class AuthorizationRevokeRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


class AuthorizationRead(BaseModel):
    id: str
    asset_id: str
    asset_version_id: Optional[str] = None
    version_number: Optional[int] = None
    subject_type: str
    subject_name: str
    scopes: List[str]
    valid_from: str
    valid_until: Optional[str]
    evidence_ref: str
    notes: str
    status: Literal["pending", "active", "expired", "revoked"]
    record_status: Literal["active", "revoked"]
    granted_by: str
    revoked_by: Optional[str]
    revoked_at: Optional[str]
    revoke_reason: Optional[str]
    created_at: str
    updated_at: str


class MemberRead(BaseModel):
    membership_id: str
    user_id: str
    email: str
    display_name: str
    role: Literal["owner", "admin", "reviewer", "creator", "operator"]
    status: Literal["active", "disabled"]
    created_at: str


class MemberRoleUpdateRequest(BaseModel):
    role: Literal["owner", "admin", "reviewer", "creator", "operator"]


class VideoSourceCreateRequest(BaseModel):
    asset_id: str = Field(min_length=1, max_length=64)
    asset_version_id: Optional[str] = Field(default=None, max_length=64)
    role: Literal["visual", "voiceover", "music", "reference"]
    sort_order: Optional[int] = Field(default=None, ge=0, le=1_000_000)


class VideoSourceUpdateRequest(BaseModel):
    role: Optional[Literal["visual", "voiceover", "music", "reference"]] = None
    asset_version_id: Optional[str] = Field(default=None, max_length=64)
    sort_order: Optional[int] = Field(default=None, ge=0, le=1_000_000)


class VideoSourceRead(BaseModel):
    id: str
    video_id: str
    asset_id: str
    asset_version_id: str
    role: Literal["visual", "voiceover", "music", "reference"]
    sort_order: int
    created_by: str
    created_at: str
    asset_name: str
    original_filename: str
    kind: Literal["video", "audio", "image"]
    media_type: str
    version_number: int
    sha256: str
    size_bytes: int


class VideoSourceListResponse(BaseModel):
    items: List[VideoSourceRead]
    total: int
    limit: int
    offset: int


class VideoSourceRemoveResponse(BaseModel):
    id: str
    video_id: str
    removed: bool


class VideoSourceReorderRequest(BaseModel):
    source_ids: List[str] = Field(max_length=500)
