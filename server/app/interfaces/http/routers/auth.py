from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request, Response, status

from app.contexts.workspace_assets.adapters.identity_service import identity_service
from app.contexts.workspace_assets.application.contracts import LoginCommand, RegisterCommand
from app.interfaces.http.deps import client_rate_key, get_principal, require_roles
from app.interfaces.http.schemas import (
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationCreated,
    InvitationRead,
    LoginRequest,
    MeResponse,
    MembershipRead,
    RefreshRequest,
    RegisterRequest,
    SessionResponse,
    SwitchTenantRequest,
    TenantRead,
    TenantUpdateRequest,
    UserRead,
)
from app.shared_kernel.pagination import Page, PageParams
from app.shared_kernel.principal import AuthContext

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request) -> dict:
    return identity_service.register(
        RegisterCommand(
            email=str(payload.email),
            password=payload.password,
            display_name=payload.display_name,
            tenant_name=payload.tenant_name,
            rate_limit_key=client_rate_key(request),
        )
    )


@router.post("/auth/login", response_model=SessionResponse)
def login(payload: LoginRequest, request: Request) -> dict:
    return identity_service.login(
        LoginCommand(
            email=str(payload.email),
            password=payload.password,
            tenant_id=payload.tenant_id,
            rate_limit_key=client_rate_key(request),
        )
    )


@router.post("/auth/refresh", response_model=SessionResponse)
def refresh(payload: RefreshRequest) -> dict:
    return identity_service.refresh(payload.refresh_token)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: RefreshRequest) -> Response:
    identity_service.logout(payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/auth/me", response_model=MeResponse)
def me(principal: AuthContext = Depends(get_principal)) -> dict:
    return identity_service.me(principal)


@router.post("/auth/switch-tenant", response_model=SessionResponse)
def switch_tenant(payload: SwitchTenantRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return identity_service.switch_tenant(principal, payload.tenant_id)


@router.post("/invitations", response_model=InvitationCreated, status_code=status.HTTP_201_CREATED, tags=["invitations"])
def create_invitation(
    payload: InvitationCreateRequest,
    principal: AuthContext = Depends(require_roles("owner", "admin")),
) -> dict:
    return identity_service.create_invitation(principal, str(payload.email), payload.role)


@router.get("/invitations", response_model=Page[InvitationRead], tags=["invitations"])
def list_invitations(
    page: PageParams = Depends(),
    principal: AuthContext = Depends(require_roles("owner", "admin")),
) -> dict:
    return identity_service.list_invitations(principal, page.limit, page.offset)


@router.post("/invitations/{invitation_id}/revoke", response_model=InvitationRead, tags=["invitations"])
def revoke_invitation(
    invitation_id: str,
    principal: AuthContext = Depends(require_roles("owner", "admin")),
) -> dict:
    return identity_service.revoke_invitation(principal, invitation_id)


@router.post("/invitations/accept", response_model=SessionResponse, tags=["invitations"])
def accept_invitation(
    payload: InvitationAcceptRequest,
    request: Request,
    principal: AuthContext = Depends(get_principal),
) -> dict:
    return identity_service.accept_invitation(
        principal, payload.token, rate_limit_key=client_rate_key(request)
    )


@router.get("/tenants/current", response_model=TenantRead, tags=["tenants"])
def current_tenant(principal: AuthContext = Depends(get_principal)) -> dict:
    return identity_service.get_current_tenant(principal)


@router.patch("/tenants/current", response_model=TenantRead, tags=["tenants"])
def update_current_tenant(
    payload: TenantUpdateRequest,
    principal: AuthContext = Depends(require_roles("owner", "admin")),
) -> dict:
    return identity_service.update_current_tenant(
        principal,
        name=payload.name,
        default_video_limit_fen=payload.default_video_limit_fen,
    )
