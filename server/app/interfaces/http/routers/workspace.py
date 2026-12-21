from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from starlette.responses import FileResponse

from app.contexts.rights_governance.adapters.authorization_service import authorization_service
from app.contexts.workspace_assets.adapters.workspace_service import workspace_service
from app.interfaces.http.deps import get_principal
from app.interfaces.http.schemas_workspace import (
    AssetListResponse,
    AssetRead,
    AssetUpdateRequest,
    AssetUploadResponse,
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


@router.get("/assets/{asset_id}/content", response_class=FileResponse)
def get_asset_content(asset_id: str, principal: AuthContext = Depends(get_principal)) -> FileResponse:
    path, media_type, filename = workspace_service.asset_content(principal, asset_id)
    return FileResponse(path, media_type=media_type, filename=filename, content_disposition_type="inline")


@router.get("/assets/{asset_id}/authorizations", response_model=List[AuthorizationRead])
def list_authorizations(asset_id: str, principal: AuthContext = Depends(get_principal)) -> list:
    return authorization_service.list_authorizations(principal, asset_id)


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
