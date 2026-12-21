from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.shared_kernel.errors import AppError

logger = logging.getLogger("cloudcut.http")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid.uuid4()))


def _envelope(code: str, message: str, details: dict, request: Request) -> dict:
    return {"error": {"code": code, "message": message, "details": details, "request_id": _request_id(request)}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(exc.code, exc.message, exc.details, request),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for item in exc.errors():
            errors.append(
                {
                    "location": [str(part) for part in item.get("loc", [])],
                    "message": item.get("msg", "invalid"),
                    "type": item.get("type", "value_error"),
                }
            )
        # Never echo raw input values: they may contain passwords or tokens.
        return JSONResponse(
            status_code=422,
            content=_envelope("validation_error", "请求参数校验失败", {"errors": errors}, request),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "HTTP error"
        code = "not_found" if exc.status_code == 404 else f"http_{exc.status_code}"
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(code, detail, {}, request),
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled request error request_id=%s type=%s", _request_id(request), type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=_envelope("internal_error", "服务内部错误，请使用 request_id 排查", {}, request),
        )
