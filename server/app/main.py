from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import health, router as legacy_router
from .config import get_settings
from .db import init_db
from .interfaces.http.errors import register_error_handlers
from .interfaces.http.routers.auth import router as auth_router
from .interfaces.http.routers.budgets import router as budget_router
from .interfaces.http.routers.system import router as system_router
from .interfaces.http.routers.workspace import router as workspace_router
from .interfaces.http.routers.workflow import router as workflow_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Production/local runtime uses `alembic upgrade head`; legacy SQLite tests opt in explicitly.
    if get_settings().auto_create_schema:
        init_db()
    yield


settings = get_settings()
app = FastAPI(
    title="CloudCut AI Backend",
    version=settings.app_version,
    description=(
        "云剪 AI 模块化单体 API：保留 `/api/v1` 旧脚手架兼容路由，新增多租户身份、"
        "PostgreSQL RLS 与单视频 ¥10.00 硬上限预算网关。旧项目/任务路由将在 M1/M2 渐进迁移。"
    ),
    lifespan=lifespan,
    openapi_tags=[
        {"name": "system", "description": "健康检查、架构与运行状态（状态不发起付费调用）"},
        {"name": "auth", "description": "邮箱密码会话、Refresh Token 轮换与租户切换"},
        {"name": "tenants", "description": "当前租户设置；1000 分硬上限不可提高"},
        {"name": "invitations", "description": "成员邀请创建、撤销与接受"},
        {"name": "budgets", "description": "VideoBudget、原子预留、报价、对账与不可变流水"},
        {"name": "price-rates", "description": "租户费率版本；未知、过期或未覆盖参数禁用付费调用"},
        {"name": "workspace", "description": "M1 租户项目/视频/素材/授权/成员；素材对象经鉴权内容端点读取"},
        {"name": "projects", "description": "旧 MVP 兼容路由，M1 迁移为租户隔离项目库"},
        {"name": "workflows", "description": "旧 MVP 兼容路由，M2 迁移为 WorkflowDefinition/Run/StageTask"},
        {"name": "tasks", "description": "旧 MVP 兼容 inline 路由；付费阶段不得绕过预算网关"},
    ],
)
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
    )


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    incoming = request.headers.get("X-Request-ID", "")
    request_id = incoming if 0 < len(incoming) <= 64 and incoming.isascii() else str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


register_error_handlers(app)
app.include_router(legacy_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(budget_router, prefix=settings.api_prefix)
app.include_router(system_router, prefix=settings.api_prefix)
app.include_router(workspace_router, prefix=settings.api_prefix)
app.include_router(workflow_router, prefix=settings.api_prefix)
app.add_api_route("/health", health, methods=["GET"], tags=["system"])


@app.get("/", tags=["system"])
def root() -> dict:
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "openapi": "/openapi.json",
        "health": "/health",
        "api": settings.api_prefix,
    }
