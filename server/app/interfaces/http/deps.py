from __future__ import annotations

from typing import Callable, Optional

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.config import get_settings
from app.contexts.workspace_assets.adapters.persistence.models import MembershipModel, UserModel
from app.platform.persistence.context import tenant_session
from app.shared_kernel.errors import AuthenticationError, AuthorizationError, InvalidTokenError
from app.shared_kernel.principal import AuthContext

bearer_scheme = HTTPBearer(auto_error=False, description="租户作用域 Access Token")


def get_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> AuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("缺少 Bearer 会话令牌")
    settings = get_settings()
    try:
        claims = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "tenant_id", "membership_id", "type", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise InvalidTokenError("访问令牌已过期", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError("访问令牌无效") from exc
    if claims.get("type") != "access":
        raise InvalidTokenError("令牌类型无效")
    tenant_id = str(claims["tenant_id"])
    user_id = str(claims["sub"])
    membership_id = str(claims["membership_id"])
    with tenant_session(tenant_id, user_id) as session:
        membership = session.scalar(
            select(MembershipModel).where(
                MembershipModel.id == membership_id,
                MembershipModel.tenant_id == tenant_id,
                MembershipModel.user_id == user_id,
                MembershipModel.status == "active",
            )
        )
        user = session.get(UserModel, user_id)
        if membership is None or user is None or not user.is_active:
            raise InvalidTokenError("成员关系已失效")
        return AuthContext(
            user_id=user.id,
            tenant_id=tenant_id,
            membership_id=membership.id,
            role=membership.role,
            email=user.email,
        )


def require_roles(*allowed: str) -> Callable[[AuthContext], AuthContext]:
    allowed_set = frozenset(allowed)

    def dependency(principal: AuthContext = Depends(get_principal)) -> AuthContext:
        if principal.role not in allowed_set:
            raise AuthorizationError(
                "当前角色无权执行此操作",
                details={"role": principal.role, "required_roles": sorted(allowed_set)},
            )
        return principal

    return dependency


def client_rate_key(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown-client"
