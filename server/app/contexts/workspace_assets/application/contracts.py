from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol

from app.shared_kernel.principal import AuthContext


@dataclass(frozen=True)
class RegisterCommand:
    email: str
    password: str
    display_name: str
    tenant_name: str
    rate_limit_key: str = ""


@dataclass(frozen=True)
class LoginCommand:
    email: str
    password: str
    tenant_id: Optional[str] = None
    rate_limit_key: str = ""


class IdentityUseCases(Protocol):
    def register(self, command: RegisterCommand) -> Dict[str, Any]: ...
    def login(self, command: LoginCommand) -> Dict[str, Any]: ...
    def refresh(self, refresh_token: str) -> Dict[str, Any]: ...
    def logout(self, refresh_token: str) -> None: ...
    def me(self, principal: AuthContext) -> Dict[str, Any]: ...
    def switch_tenant(self, principal: AuthContext, tenant_id: str) -> Dict[str, Any]: ...
    def create_invitation(self, principal: AuthContext, email: str, role: str) -> Dict[str, Any]: ...
    def list_invitations(self, principal: AuthContext, limit: int, offset: int) -> Dict[str, Any]: ...
    def revoke_invitation(self, principal: AuthContext, invitation_id: str) -> Dict[str, Any]: ...
    def accept_invitation(self, principal: AuthContext, token: str, rate_limit_key: str = "") -> Dict[str, Any]: ...
    def get_current_tenant(self, principal: AuthContext) -> Dict[str, Any]: ...
    def update_current_tenant(
        self,
        principal: AuthContext,
        *,
        name: Optional[str] = None,
        default_video_limit_fen: Optional[int] = None,
    ) -> Dict[str, Any]: ...
