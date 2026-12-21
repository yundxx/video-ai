from __future__ import annotations

from pathlib import Path
from typing import Iterator, List, Optional, Tuple
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from starlette.responses import Response, StreamingResponse

from app.contexts.rights_governance.adapters.authorization_service import authorization_service
from app.contexts.workspace_assets.adapters.workspace_service import workspace_service
from app.interfaces.http.deps import get_principal
from app.interfaces.http.schemas_workspace import (
    AssetListResponse,
    AssetRead,
    AssetUpdateRequest,
    AssetUploadResponse,
    AssetVersionRead,
    AssetVersionUploadResponse,
    AuthorizationCreateRequest,
    AuthorizationRead,
    AuthorizationRevokeRequest,
    MemberRead,
    MemberRoleUpdateRequest,
    ProjectCreateRequest,
    ProjectRead,
    ProjectUpdateRequest,
    VideoCreateRequest,
    VideoListResponse,
    VideoRead,
    VideoSourceCreateRequest,
    VideoSourceListResponse,
    VideoSourceRead,
    VideoSourceRemoveResponse,
    VideoSourceReorderRequest,
    VideoSourceUpdateRequest,
    VideoUpdateRequest,
    WorkspaceOverviewRead,
)
from app.shared_kernel.pagination import Page, PageParams
from app.shared_kernel.principal import AuthContext

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("/overview", response_model=WorkspaceOverviewRead)
def workspace_overview(principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.overview(principal)


@router.get("/projects", response_model=Page[ProjectRead])
def list_projects(
    page: PageParams = Depends(),
    search: str = Query(default="", max_length=160),
    status: str = Query(default="active", pattern=r"^(active|archived|all)$"),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return workspace_service.list_projects(principal, page.limit, page.offset, search, status)


@router.post("/projects", response_model=ProjectRead, status_code=201)
def create_project(payload: ProjectCreateRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.create_project(principal, payload.name, payload.description)


@router.get("/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.get_project(principal, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: str, payload: ProjectUpdateRequest, principal: AuthContext = Depends(get_principal)
) -> dict:
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)
    if changes.get("description") is None:
        changes.pop("description", None)
    return workspace_service.update_project(principal, project_id, changes)


@router.delete("/projects/{project_id}", response_model=ProjectRead)
def archive_project(project_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.archive_project(principal, project_id)


@router.post("/projects/{project_id}/restore", response_model=ProjectRead)
def restore_project(project_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.restore_project(principal, project_id)


@router.post("/projects/{project_id}/videos", response_model=VideoRead, status_code=201)
def create_video(
    project_id: str, payload: VideoCreateRequest, principal: AuthContext = Depends(get_principal)
) -> dict:
    return workspace_service.create_video(
        principal,
        project_id,
        title=payload.title,
        description=payload.description,
        target_duration_seconds=payload.target_duration_seconds,
        aspect_ratio=payload.aspect_ratio,
    )


@router.get("/projects/{project_id}/videos", response_model=VideoListResponse)
def list_videos(
    project_id: str,
    page: PageParams = Depends(),
    status: str = Query(default="active", pattern=r"^(active|archived|all)$"),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return workspace_service.list_videos(principal, project_id, page.limit, page.offset, status)


@router.get("/videos/{video_id}", response_model=VideoRead)
def get_video(video_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.get_video(principal, video_id)


@router.patch("/videos/{video_id}", response_model=VideoRead)
def update_video(
    video_id: str, payload: VideoUpdateRequest, principal: AuthContext = Depends(get_principal)
) -> dict:
    changes: dict = {}
    fields = payload.model_fields_set
    if "title" in fields and payload.title is not None:
        changes["title"] = payload.title
    if "description" in fields and payload.description is not None:
        changes["description"] = payload.description
    if "target_duration_seconds" in fields:
        changes["target_duration_seconds"] = payload.target_duration_seconds
    if "aspect_ratio" in fields and payload.aspect_ratio is not None:
        changes["aspect_ratio"] = payload.aspect_ratio
    return workspace_service.update_video(principal, video_id, changes)


@router.delete("/videos/{video_id}", response_model=VideoRead)
def archive_video(video_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.archive_video(principal, video_id)


@router.post("/videos/{video_id}/restore", response_model=VideoRead)
def restore_video(video_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.restore_video(principal, video_id)


@router.post("/projects/{project_id}/assets", response_model=AssetUploadResponse, status_code=201)
async def upload_asset(
    project_id: str,
    file: UploadFile = File(...),
    video_id: Optional[str] = Form(default=None),
    name: Optional[str] = Form(default=None),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return await workspace_service.upload_asset(
        principal, project_id, file, video_id=video_id or None, name=name or None
    )


@router.get("/assets", response_model=AssetListResponse)
def list_assets(
    page: PageParams = Depends(),
    project_id: Optional[str] = Query(default=None, max_length=64),
    kind: Optional[str] = Query(default=None, pattern=r"^(video|audio|image)$"),
    status: str = Query(default="active", pattern=r"^(active|archived|all)$"),
    search: str = Query(default="", max_length=160),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return workspace_service.list_assets(
        principal, page.limit, page.offset, project_id=project_id, kind=kind, status=status, search=search
    )


@router.get("/assets/{asset_id}", response_model=AssetRead)
def get_asset(asset_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.get_asset(principal, asset_id)


@router.patch("/assets/{asset_id}", response_model=AssetRead)
def update_asset(
    asset_id: str, payload: AssetUpdateRequest, principal: AuthContext = Depends(get_principal)
) -> dict:
    changes: dict = {}
    if "name" in payload.model_fields_set and payload.name is not None:
        changes["name"] = payload.name
    if "video_id" in payload.model_fields_set:
        changes["video_id"] = payload.video_id
    return workspace_service.update_asset(principal, asset_id, changes)


@router.delete("/assets/{asset_id}", response_model=AssetRead)
def archive_asset(asset_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.archive_asset(principal, asset_id)


@router.post("/assets/{asset_id}/restore", response_model=AssetRead)
def restore_asset(asset_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.restore_asset(principal, asset_id)


@router.get("/assets/{asset_id}/versions", response_model=Page[AssetVersionRead])
def list_asset_versions(
    asset_id: str, page: PageParams = Depends(), principal: AuthContext = Depends(get_principal)
) -> dict:
    return workspace_service.list_asset_versions(principal, asset_id, page.limit, page.offset)


@router.post("/assets/{asset_id}/versions", response_model=AssetVersionUploadResponse, status_code=201)
async def upload_asset_version(
    asset_id: str,
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return await workspace_service.upload_asset_version(principal, asset_id, file, name=name or None)


@router.post("/assets/{asset_id}/versions/{version_id}/activate", response_model=AssetRead)
def activate_asset_version(
    asset_id: str, version_id: str, principal: AuthContext = Depends(get_principal)
) -> dict:
    return workspace_service.activate_asset_version(principal, asset_id, version_id)


def _parse_byte_range(header: str, total: int) -> Tuple[int, int]:
    unit, separator, spec = header.strip().partition("=")
    if unit.lower() != "bytes" or not separator or not spec or "," in spec:
        raise ValueError("unsupported range")
    start_raw, dash, end_raw = spec.partition("-")
    if not dash:
        raise ValueError("missing range separator")
    if start_raw == "":
        suffix = int(end_raw)
        if suffix <= 0:
            raise ValueError("empty suffix")
        start = max(0, total - suffix)
        end = total - 1
    else:
        start = int(start_raw)
        if start < 0 or start >= total:
            raise ValueError("range start out of bounds")
        end = total - 1 if end_raw == "" else min(int(end_raw), total - 1)
        if end < start:
            raise ValueError("range end before start")
    return start, end


def _stream_file(path: Path, start: int, length: int, chunk_size: int = 256 * 1024) -> Iterator[bytes]:
    with path.open("rb") as source:
        source.seek(start)
        remaining = length
        while remaining > 0:
            chunk = source.read(min(chunk_size, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _asset_content_response(
    asset_id: str,
    request: Request,
    version_id: Optional[str],
    principal: AuthContext,
) -> Response:
    path, media_type, filename, sha256, size = workspace_service.asset_content(principal, asset_id, version_id)
    common_headers = {
        "Accept-Ranges": "bytes",
        "ETag": f'"{sha256}"',
        "Cache-Control": "private, no-cache",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}",
    }
    range_header = request.headers.get("range")
    if range_header:
        try:
            start, end = _parse_byte_range(range_header, size)
        except (ValueError, TypeError):
            return Response(
                status_code=416,
                headers={**common_headers, "Content-Range": f"bytes */{size}", "Content-Length": "0"},
                media_type=media_type,
            )
        length = end - start + 1
        headers = {
            **common_headers,
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Content-Length": str(length),
        }
        if request.method == "HEAD":
            return Response(status_code=206, headers=headers, media_type=media_type)
        return StreamingResponse(
            _stream_file(path, start, length), status_code=206, headers=headers, media_type=media_type
        )
    headers = {**common_headers, "Content-Length": str(size)}
    if request.method == "HEAD":
        return Response(status_code=200, headers=headers, media_type=media_type)
    return StreamingResponse(_stream_file(path, 0, size), status_code=200, headers=headers, media_type=media_type)


@router.get("/assets/{asset_id}/content")
def get_asset_content(
    asset_id: str,
    request: Request,
    version_id: Optional[str] = Query(default=None, max_length=64),
    principal: AuthContext = Depends(get_principal),
) -> Response:
    return _asset_content_response(asset_id, request, version_id, principal)


@router.head("/assets/{asset_id}/content", include_in_schema=False)
def head_asset_content(
    asset_id: str,
    request: Request,
    version_id: Optional[str] = Query(default=None, max_length=64),
    principal: AuthContext = Depends(get_principal),
) -> Response:
    return _asset_content_response(asset_id, request, version_id, principal)


@router.get("/videos/{video_id}/sources", response_model=VideoSourceListResponse)
def list_video_sources(
    video_id: str, page: PageParams = Depends(), principal: AuthContext = Depends(get_principal)
) -> dict:
    return workspace_service.list_video_sources(principal, video_id, page.limit, page.offset)


@router.post("/videos/{video_id}/sources", response_model=VideoSourceRead, status_code=201)
def add_video_source(
    video_id: str, payload: VideoSourceCreateRequest, principal: AuthContext = Depends(get_principal)
) -> dict:
    return workspace_service.add_video_source(
        principal, video_id, asset_id=payload.asset_id, role=payload.role,
        asset_version_id=payload.asset_version_id, sort_order=payload.sort_order,
    )


@router.post("/videos/{video_id}/sources/reorder", response_model=List[VideoSourceRead])
def reorder_video_sources(
    video_id: str, payload: VideoSourceReorderRequest, principal: AuthContext = Depends(get_principal)
) -> list:
    return workspace_service.reorder_video_sources(principal, video_id, payload.source_ids)


@router.patch("/video-sources/{source_id}", response_model=VideoSourceRead)
def update_video_source(
    source_id: str, payload: VideoSourceUpdateRequest, principal: AuthContext = Depends(get_principal)
) -> dict:
    changes: dict = {}
    fields = payload.model_fields_set
    if "role" in fields and payload.role is not None:
        changes["role"] = payload.role
    if "asset_version_id" in fields and payload.asset_version_id is not None:
        changes["asset_version_id"] = payload.asset_version_id
    if "sort_order" in fields and payload.sort_order is not None:
        changes["sort_order"] = payload.sort_order
    return workspace_service.update_video_source(principal, source_id, changes)


@router.delete("/video-sources/{source_id}", response_model=VideoSourceRemoveResponse)
def remove_video_source(source_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.remove_video_source(principal, source_id)


@router.get("/assets/{asset_id}/authorizations", response_model=List[AuthorizationRead])
def list_authorizations(
    asset_id: str,
    version_id: Optional[str] = Query(default=None, max_length=64),
    principal: AuthContext = Depends(get_principal),
) -> list:
    return authorization_service.list_authorizations(principal, asset_id, version_id)


@router.post("/assets/{asset_id}/authorizations", response_model=AuthorizationRead, status_code=201)
def create_authorization(
    asset_id: str,
    payload: AuthorizationCreateRequest,
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return authorization_service.create_authorization(
        principal,
        asset_id,
        subject_type=payload.subject_type,
        subject_name=payload.subject_name,
        scopes=list(payload.scopes),
        valid_from=payload.valid_from,
        valid_until=payload.valid_until,
        evidence_ref=payload.evidence_ref,
        notes=payload.notes,
        asset_version_id=payload.asset_version_id,
    )


@router.post("/authorizations/{grant_id}/revoke", response_model=AuthorizationRead)
def revoke_authorization(
    grant_id: str,
    payload: AuthorizationRevokeRequest,
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return authorization_service.revoke_authorization(principal, grant_id, payload.reason)


@router.get("/members", response_model=List[MemberRead])
def list_members(principal: AuthContext = Depends(get_principal)) -> list:
    return workspace_service.list_members(principal)


@router.patch("/members/{membership_id}", response_model=MemberRead)
def update_member_role(
    membership_id: str,
    payload: MemberRoleUpdateRequest,
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return workspace_service.update_member_role(principal, membership_id, payload.role)


@router.delete("/members/{membership_id}", response_model=MemberRead)
def disable_member(membership_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workspace_service.disable_member(principal, membership_id)
