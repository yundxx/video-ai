from __future__ import annotations

from typing import Any, Dict, Optional


class AppError(Exception):
    """Base error mapped to one stable HTTP/OpenAPI envelope."""

    code = "internal_error"
    status_code = 500
    message = "服务内部错误"

    def __init__(
        self,
        message: Optional[str] = None,
        *,
        code: Optional[str] = None,
        status_code: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}


class ValidationError(AppError):
    code = "validation_error"
    status_code = 422
    message = "请求参数无效"


class AuthenticationError(AppError):
    code = "authentication_required"
    status_code = 401
    message = "认证失败或会话已失效"


class AuthorizationError(AppError):
    code = "permission_denied"
    status_code = 403
    message = "当前角色无权执行此操作"


class NotFoundError(AppError):
    code = "not_found"
    status_code = 404
    message = "资源不存在"


class ConflictError(AppError):
    code = "conflict"
    status_code = 409
    message = "资源状态冲突"


class IdempotencyConflictError(ConflictError):
    code = "idempotency_conflict"
    message = "相同幂等键对应了不同的请求内容"


class PricingUnknownError(AppError):
    code = "pricing_unknown"
    status_code = 409
    message = "费率未知、已过期或未覆盖请求参数，已禁止付费调用"


class BudgetExceededError(AppError):
    code = "budget_exceeded"
    status_code = 409
    message = "剩余预算不足，已阻止新的付费操作"


class BudgetBlockedError(AppError):
    code = "budget_blocked"
    status_code = 409
    message = "该视频预算已被阻断，不能继续付费调用"


class RateLimitError(AppError):
    code = "rate_limited"
    status_code = 429
    message = "请求过于频繁，请稍后重试"


class InfrastructureError(AppError):
    code = "infrastructure_unavailable"
    status_code = 503
    message = "基础服务暂不可用"


class InvalidTokenError(AuthenticationError):
    code = "invalid_token"
    message = "令牌无效或已过期"
