from __future__ import annotations

import hmac
import re
from datetime import timedelta
from typing import Any, Dict, List, Optional, Tuple

import jwt
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.contexts.workspace_assets.adapters.persistence.models import (
    InvitationModel,
    MembershipModel,
    RefreshTokenModel,
    TenantModel,
    UserModel,
)
from app.contexts.workspace_assets.application.contracts import LoginCommand, RegisterCommand
from app.contexts.workspace_assets.domain.security import (
    encode_invitation_token,
    encode_refresh_token,
    hash_password,
    hash_token,
    is_valid_email,
    new_secret,
    normalize_email,
    parse_invitation_token,
    parse_refresh_token,
    verify_password,
)
from app.platform.cache import get_redis_infrastructure
from app.platform.persistence.context import session_scope, set_tenant_context, set_user_context, tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.errors import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    InvalidTokenError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)
from app.shared_kernel.ids import new_id
from app.shared_kernel.money import validate_tenant_limit
from app.shared_kernel.principal import ADMIN_ROLES, ROLES, AuthContext

INVITABLE_ROLES = ("admin", "reviewer", "creator", "operator")


def _iso(value):
    if value is None:
        return None
    return ensure_utc(value).isoformat()


def _tenant_dict(tenant: TenantModel) -> Dict[str, Any]:
    return {
        "id": tenant.id,
        "name": tenant.name,
        "slug": tenant.slug,
        "default_video_limit_fen": tenant.default_video_limit_fen,
        "created_at": _iso(tenant.created_at),
    }


def _user_dict(user: UserModel) -> Dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "created_at": _iso(user.created_at),
    }


def _invitation_dict(row: InvitationModel) -> Dict[str, Any]:
    return {
        "id": row.id,
        "email": row.email,
        "role": row.role,
        "expires_at": _iso(row.expires_at),
        "accepted_at": _iso(row.accepted_at),
        "revoked_at": _iso(row.revoked_at),
        "created_at": _iso(row.created_at),
    }


class IdentityService:
    """Application adapter for identity, tenant membership and invitation use cases."""

    def _rate_limit(self, namespace: str, discriminator: str) -> None:
        settings = get_settings()
        allowed, retry_after = get_redis_infrastructure().hit(
            namespace,
            discriminator,
            settings.auth_rate_limit_attempts,
            settings.auth_rate_limit_window_seconds,
        )
        if not allowed:
            raise RateLimitError(details={"retry_after_seconds": retry_after})

    def _slug(self, base: str) -> str:
        ascii_base = re.sub(r"[^a-z0-9]+", "-", base.strip().lower()).strip("-")[:40]
        suffix = new_id().replace("-", "")[:10]
        return f"{ascii_base}-{suffix}" if ascii_base else f"workspace-{suffix}"

    def _membership_rows(self, session: Session, user_id: str) -> List[Tuple[MembershipModel, TenantModel]]:
        stmt = (
            select(MembershipModel, TenantModel)
            .join(TenantModel, TenantModel.id == MembershipModel.tenant_id)
            .where(MembershipModel.user_id == user_id, MembershipModel.status == "active")
            .order_by(MembershipModel.created_at, MembershipModel.id)
        )
        return [(membership, tenant) for membership, tenant in session.execute(stmt).all()]

    def _membership_dicts(
        self, session: Session, user_id: str
    ) -> List[Tuple[Dict[str, Any], MembershipModel, TenantModel]]:
        values = []
        for membership, tenant in self._membership_rows(session, user_id):
            values.append(
                (
                    {
                        "tenant_id": tenant.id,
                        "tenant_name": tenant.name,
                        "role": membership.role,
                        "membership_id": membership.id,
                    },
                    membership,
                    tenant,
                )
            )
        return values

    def _issue_tokens(self, session: Session, user: UserModel, membership: MembershipModel) -> Dict[str, Any]:
        settings = get_settings()
        now = utcnow()
        membership_id = membership.id
        access_exp = now + timedelta(seconds=settings.access_token_seconds)
        claims = {
            "sub": user.id,
            "email": user.email,
            "tenant_id": membership.tenant_id,
            "membership_id": membership_id,
            "role": membership.role,
            "type": "access",
            "iss": settings.jwt_issuer,
            "iat": int(now.timestamp()),
            "exp": int(access_exp.timestamp()),
            "jti": new_id(),
        }
        access_token = jwt.encode(claims, settings.jwt_secret, algorithm="HS256")
        refresh_id = new_id()
        secret = new_secret()
        refresh_token = encode_refresh_token(membership.tenant_id, refresh_id, secret)
        session.add(
            RefreshTokenModel(
                id=refresh_id,
                tenant_id=membership.tenant_id,
                user_id=user.id,
                membership_id=membership.id,
                token_hash=hash_token(refresh_token),
                expires_at=now + timedelta(seconds=settings.refresh_token_seconds),
                created_at=now,
            )
        )
        session.flush()
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": settings.access_token_seconds,
        }

    def _session_payload(
        self,
        session: Session,
        *,
        user: UserModel,
        membership: MembershipModel,
        tenant: TenantModel,
        tokens: Dict[str, Any],
    ) -> Dict[str, Any]:
        memberships = [item[0] for item in self._membership_dicts(session, user.id)]
        return {
            **tokens,
            "user": _user_dict(user),
            "active_tenant_id": tenant.id,
            "membership_id": membership.id,
            "role": membership.role,
            "tenant": _tenant_dict(tenant),
            "memberships": memberships,
        }

    def register(self, command: RegisterCommand) -> Dict[str, Any]:
        email = normalize_email(command.email)
        if not is_valid_email(email):
            raise ValidationError("邮箱格式无效", code="invalid_email")
        display_name = command.display_name.strip()
        tenant_name = command.tenant_name.strip()
        if not display_name or not tenant_name:
            raise ValidationError("显示名与租户名称不能为空")
        if len(command.password) < 10:
            raise ValidationError("密码至少需要 10 个字符", code="weak_password")
        self._rate_limit("auth:register", command.rate_limit_key or email)
        password_hash = hash_password(command.password)
        user_id, tenant_id, membership_id = new_id(), new_id(), new_id()
        with session_scope() as session:
            existing = session.scalar(select(UserModel.id).where(UserModel.email == email))
            if existing is not None:
                raise ConflictError("该邮箱已注册", code="email_already_registered")
            user = UserModel(id=user_id, email=email, password_hash=password_hash, display_name=display_name)
            session.add(user)
            session.flush()
            # The new tenant id is the transaction-local RLS scope for bootstrap inserts.
            set_tenant_context(session, tenant_id, user_id)
            tenant = TenantModel(
                id=tenant_id,
                name=tenant_name,
                slug=self._slug(tenant_name),
                default_video_limit_fen=1000,
            )
            membership = MembershipModel(
                id=membership_id, tenant_id=tenant_id, user_id=user_id, role="owner", status="active"
            )
            session.add(tenant)
            session.flush()
            session.add(membership)
            session.flush()
            tokens = self._issue_tokens(session, user, membership)
            return self._session_payload(
                session, user=user, membership=membership, tenant=tenant, tokens=tokens
            )

    def login(self, command: LoginCommand) -> Dict[str, Any]:
        email = normalize_email(command.email)
        self._rate_limit("auth:login", f"{command.rate_limit_key or 'local'}:{email}")
        with session_scope() as session:
            user = session.scalar(select(UserModel).where(UserModel.email == email))
            if user is None or not user.is_active or not verify_password(command.password, user.password_hash):
                raise AuthenticationError("邮箱或密码错误", code="invalid_credentials")
            set_user_context(session, user.id)
            rows = self._membership_rows(session, user.id)
            if not rows:
                raise AuthorizationError("当前账号没有可用的租户成员关系", code="no_active_membership")
            selected = None
            if command.tenant_id:
                selected = next((item for item in rows if item[1].id == command.tenant_id), None)
                if selected is None:
                    raise AuthorizationError("不是该租户的有效成员", code="tenant_not_member")
            else:
                selected = rows[0]
            membership, tenant = selected
            set_tenant_context(session, tenant.id, user.id)
            tokens = self._issue_tokens(session, user, membership)
            return self._session_payload(
                session, user=user, membership=membership, tenant=tenant, tokens=tokens
            )

    def refresh(self, refresh_token: str) -> Dict[str, Any]:
        try:
            tenant_id, token_id, _secret = parse_refresh_token(refresh_token)
        except ValueError as exc:
            raise InvalidTokenError("刷新令牌无效或已过期") from exc
        with tenant_session(tenant_id) as session:
            row = session.scalar(
                select(RefreshTokenModel)
                .where(RefreshTokenModel.id == token_id, RefreshTokenModel.tenant_id == tenant_id)
                .with_for_update()
            )
            now = utcnow()
            if (
                row is None
                or not hmac.compare_digest(row.token_hash, hash_token(refresh_token))
                or row.revoked_at is not None
                or ensure_utc(row.expires_at) <= now
            ):
                raise InvalidTokenError("刷新令牌无效或已过期")
            membership = session.scalar(
                select(MembershipModel).where(
                    MembershipModel.id == row.membership_id,
                    MembershipModel.user_id == row.user_id,
                    MembershipModel.status == "active",
                )
            )
            user = session.get(UserModel, row.user_id)
            tenant = session.get(TenantModel, tenant_id)
            if membership is None or user is None or not user.is_active or tenant is None:
                raise InvalidTokenError("会话成员关系已失效")
            set_tenant_context(session, tenant_id, user.id)
            row.revoked_at = now
            tokens = self._issue_tokens(session, user, membership)
            new_token_id = tokens["refresh_token"].split(".")[2]
            row.replaced_by_id = new_token_id
            session.flush()
            return self._session_payload(
                session, user=user, membership=membership, tenant=tenant, tokens=tokens
            )

    def logout(self, refresh_token: str) -> None:
        try:
            tenant_id, token_id, _secret = parse_refresh_token(refresh_token)
        except ValueError:
            return
        with tenant_session(tenant_id) as session:
            row = session.scalar(
                select(RefreshTokenModel).where(
                    RefreshTokenModel.id == token_id, RefreshTokenModel.tenant_id == tenant_id
                )
            )
            if row is not None and hmac.compare_digest(row.token_hash, hash_token(refresh_token)):
                if row.revoked_at is None:
                    row.revoked_at = utcnow()

    def me(self, principal: AuthContext) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            membership = session.scalar(
                select(MembershipModel).where(
                    MembershipModel.id == principal.membership_id,
                    MembershipModel.user_id == principal.user_id,
                    MembershipModel.tenant_id == principal.tenant_id,
                    MembershipModel.status == "active",
                )
            )
            user = session.get(UserModel, principal.user_id)
            tenant = session.get(TenantModel, principal.tenant_id)
            if membership is None or user is None or tenant is None or not user.is_active:
                raise InvalidTokenError("会话已失效")
            memberships = [item[0] for item in self._membership_dicts(session, user.id)]
            return {
                "user": _user_dict(user),
                "active_tenant_id": tenant.id,
                "membership_id": membership.id,
                "role": membership.role,
                "tenant": _tenant_dict(tenant),
                "memberships": memberships,
            }

    def switch_tenant(self, principal: AuthContext, tenant_id: str) -> Dict[str, Any]:
        with session_scope() as session:
            set_user_context(session, principal.user_id)
            row = session.execute(
                select(MembershipModel, TenantModel)
                .join(TenantModel, TenantModel.id == MembershipModel.tenant_id)
                .where(
                    MembershipModel.user_id == principal.user_id,
                    MembershipModel.tenant_id == tenant_id,
                    MembershipModel.status == "active",
                )
            ).first()
            if row is None:
                raise AuthorizationError("不是目标租户的有效成员", code="tenant_not_member")
            membership, tenant = row
            user = session.get(UserModel, principal.user_id)
            if user is None or not user.is_active:
                raise InvalidTokenError("用户已停用")
            set_tenant_context(session, tenant.id, user.id)
            tokens = self._issue_tokens(session, user, membership)
            return self._session_payload(
                session, user=user, membership=membership, tenant=tenant, tokens=tokens
            )

    def _require_admin(self, principal: AuthContext) -> None:
        if principal.role not in ADMIN_ROLES:
            raise AuthorizationError("仅 Owner/Admin 可管理租户、成员邀请与费率")

    def create_invitation(self, principal: AuthContext, email: str, role: str) -> Dict[str, Any]:
        self._require_admin(principal)
        normalized = normalize_email(email)
        if not is_valid_email(normalized):
            raise ValidationError("邀请邮箱格式无效", code="invalid_email")
        if role not in INVITABLE_ROLES:
            raise ValidationError("邀请角色无效；Owner 只能通过首个管理员初始化创建", code="invalid_role")
        settings = get_settings()
        invitation_id = new_id()
        secret = new_secret()
        token = encode_invitation_token(invitation_id, secret)
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            row = InvitationModel(
                id=invitation_id,
                tenant_id=principal.tenant_id,
                email=normalized,
                role=role,
                token_hash=hash_token(token),
                invited_by=principal.user_id,
                expires_at=utcnow() + timedelta(seconds=settings.invitation_seconds),
            )
            session.add(row)
            session.flush()
            return {**_invitation_dict(row), "token": token}

    def list_invitations(self, principal: AuthContext, limit: int, offset: int) -> Dict[str, Any]:
        self._require_admin(principal)
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            total = session.scalar(select(func.count()).select_from(InvitationModel)) or 0
            rows = list(
                session.scalars(
                    select(InvitationModel)
                    .order_by(InvitationModel.created_at.desc(), InvitationModel.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            return {"items": [_invitation_dict(row) for row in rows], "total": total, "limit": limit, "offset": offset}

    def revoke_invitation(self, principal: AuthContext, invitation_id: str) -> Dict[str, Any]:
        self._require_admin(principal)
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            row = session.scalar(
                select(InvitationModel).where(InvitationModel.id == invitation_id).with_for_update()
            )
            if row is None:
                raise NotFoundError("邀请不存在", code="invitation_not_found")
            if row.accepted_at is not None:
                raise ConflictError("已接受的邀请不能撤销", code="invitation_already_accepted")
            if row.revoked_at is None:
                row.revoked_at = utcnow()
            session.flush()
            return _invitation_dict(row)

    def _resolve_invitation_tenant(self, digest: str) -> Optional[str]:
        with session_scope() as session:
            if session.get_bind().dialect.name == "postgresql":
                value = session.execute(
                    text("SELECT resolve_invitation_tenant(:digest)"), {"digest": digest}
                ).scalar_one_or_none()
                return str(value) if value is not None else None
            return session.scalar(
                select(InvitationModel.tenant_id).where(
                    InvitationModel.token_hash == digest,
                    InvitationModel.accepted_at.is_(None),
                    InvitationModel.revoked_at.is_(None),
                )
            )

    def accept_invitation(self, principal: AuthContext, token: str, rate_limit_key: str = "") -> Dict[str, Any]:
        self._rate_limit("auth:accept_invitation", rate_limit_key or principal.user_id)
        try:
            invitation_id, _secret = parse_invitation_token(token)
        except ValueError as exc:
            raise NotFoundError("邀请无效或已过期", code="invalid_invitation") from exc
        digest = hash_token(token)
        tenant_id = self._resolve_invitation_tenant(digest)
        if tenant_id is None:
            raise NotFoundError("邀请无效或已过期", code="invalid_invitation")
        with tenant_session(tenant_id, principal.user_id) as session:
            row = session.scalar(
                select(InvitationModel)
                .where(
                    InvitationModel.id == invitation_id,
                    InvitationModel.tenant_id == tenant_id,
                    InvitationModel.token_hash == digest,
                )
                .with_for_update()
            )
            now = utcnow()
            if (
                row is None
                or row.revoked_at is not None
                or row.accepted_at is not None
                or ensure_utc(row.expires_at) <= now
            ):
                raise NotFoundError("邀请无效、已使用、已撤销或已过期", code="invalid_invitation")
            if normalize_email(principal.email) != row.email:
                raise AuthorizationError("请使用被邀请的邮箱账号接受邀请", code="invitation_email_mismatch")
            existing = session.scalar(
                select(MembershipModel).where(
                    MembershipModel.tenant_id == tenant_id,
                    MembershipModel.user_id == principal.user_id,
                )
            )
            if existing is not None:
                raise ConflictError("当前账号已是该租户成员", code="membership_exists")
            membership = MembershipModel(
                id=new_id(), tenant_id=tenant_id, user_id=principal.user_id, role=row.role, status="active"
            )
            user = session.get(UserModel, principal.user_id)
            tenant = session.get(TenantModel, tenant_id)
            if user is None or tenant is None or not user.is_active:
                raise InvalidTokenError("账号或租户已失效")
            session.add(membership)
            row.accepted_at = now
            row.accepted_by = principal.user_id
            set_tenant_context(session, tenant_id, user.id)
            tokens = self._issue_tokens(session, user, membership)
            session.flush()
            return self._session_payload(
                session, user=user, membership=membership, tenant=tenant, tokens=tokens
            )

    def get_current_tenant(self, principal: AuthContext) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            tenant = session.get(TenantModel, principal.tenant_id)
            if tenant is None:
                raise NotFoundError("租户不存在", code="tenant_not_found")
            return _tenant_dict(tenant)

    def update_current_tenant(
        self,
        principal: AuthContext,
        *,
        name: Optional[str] = None,
        default_video_limit_fen: Optional[int] = None,
    ) -> Dict[str, Any]:
        self._require_admin(principal)
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            tenant = session.scalar(
                select(TenantModel).where(TenantModel.id == principal.tenant_id).with_for_update()
            )
            if tenant is None:
                raise NotFoundError("租户不存在", code="tenant_not_found")
            if name is not None:
                clean = name.strip()
                if not clean:
                    raise ValidationError("租户名称不能为空")
                tenant.name = clean
            if default_video_limit_fen is not None:
                tenant.default_video_limit_fen = validate_tenant_limit(default_video_limit_fen)
            session.flush()
            return _tenant_dict(tenant)

    def bootstrap_initial_admin(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
        tenant_name: str,
        tenant_slug: str = "default",
    ) -> Dict[str, Any]:
        """Idempotently seed the first administrator from local configuration."""

        normalized = normalize_email(email)
        try:
            validated = validate_email(normalized, check_deliverability=False)
            normalized = normalize_email(validated.normalized)
        except EmailNotValidError as exc:
            raise ValidationError(f"首个管理员邮箱格式无效：{exc}") from exc
        if len(password) < 10:
            raise ValidationError("首个管理员密码至少需要 10 个字符")
        with session_scope() as session:
            user = session.scalar(select(UserModel).where(UserModel.email == normalized))
            if user is None:
                user = UserModel(
                    id=new_id(),
                    email=normalized,
                    password_hash=hash_password(password),
                    display_name=display_name.strip() or "管理员",
                )
                session.add(user)
                session.flush()
            set_user_context(session, user.id)
            existing_rows = self._membership_rows(session, user.id)
            if existing_rows:
                membership, tenant = existing_rows[0]
                return {"user_id": user.id, "tenant_id": tenant.id, "membership_id": membership.id, "created": False}
            tenant_id, membership_id = new_id(), new_id()
            set_tenant_context(session, tenant_id, user.id)
            base = re.sub(r"[^a-z0-9]+", "-", tenant_slug.strip().lower()).strip("-") or "tenant"
            tenant = TenantModel(
                id=tenant_id,
                name=tenant_name.strip() or "默认工作区",
                slug=f"{base}-{tenant_id[:8]}",
                default_video_limit_fen=1000,
            )
            membership = MembershipModel(
                id=membership_id, tenant_id=tenant_id, user_id=user.id, role="owner", status="active"
            )
            session.add(tenant)
            session.flush()
            session.add(membership)
            session.flush()
            return {"user_id": user.id, "tenant_id": tenant_id, "membership_id": membership_id, "created": True}


identity_service = IdentityService()
