from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from .api.routes import health, router
from .config import get_settings
from .db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


settings = get_settings()
app = FastAPI(
    title="CloudCut AI Backend",
    version="0.1.0",
    description="Project, workflow, and task orchestration API for the seven-layer pipeline.",
    lifespan=lifespan,
)
app.include_router(router, prefix=settings.api_prefix)
app.add_api_route("/health", health, methods=["GET"], tags=["system"])


@app.get("/", tags=["system"])
def root() -> dict:
    return {"service": settings.app_name, "docs": "/docs", "health": "/health", "api": settings.api_prefix}
