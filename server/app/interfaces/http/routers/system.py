from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.config import get_settings
from app.interfaces.http.deps import get_principal
from app.interfaces.http.schemas import SystemStatusResponse
from app.platform.cache import get_redis_infrastructure
from app.platform.persistence.context import session_scope
from app.shared_kernel.errors import AppError
from app.shared_kernel.principal import AuthContext

router = APIRouter(tags=["system"])


def _binary_status(setting_path: str) -> tuple[str, Optional[str]]:
    configured = Path(setting_path).expanduser()
    path = str(configured) if configured.is_file() else shutil.which(setting_path)
    if not path:
        return "not_installed", None
    if Path(path).name.startswith("ffmpeg"):
        try:
            result = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=3, check=False)
            if result.returncode == 0 and result.stdout:
                return "available", result.stdout.splitlines()[0][:200]
        except (OSError, subprocess.SubprocessError):
            return "unavailable", None
    return "available", None


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status(principal: AuthContext = Depends(get_principal)) -> dict:
    settings = get_settings()
    database = "ok"
    try:
        with session_scope() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        database = "degraded"
    redis_status = "ok"
    try:
        get_redis_infrastructure().ping()
    except AppError:
        redis_status = "unavailable"
    ffmpeg_status, ffmpeg_version = _binary_status(settings.ffmpeg_path)
    chromium_status, _ = _binary_status(settings.chromium_path) if settings.chromium_path else ("not_configured", None)
    dashscope = bool(settings.dashscope_api_key and settings.dashscope_api_key.get_secret_value())
    minimax = bool(settings.minimax_api_key and settings.minimax_api_key.get_secret_value())
    payload = {
        "status": "ok" if database == "ok" and redis_status == "ok" else "degraded",
        "version": settings.app_version,
        "environment": settings.environment,
        "database": database,
        "redis": redis_status,
        "ffmpeg": ffmpeg_status,
        "ffmpeg_version": ffmpeg_version,
        "chromium": chromium_status,
        "dashscope": "configured_not_tested" if dashscope else "not_configured",
        "minimax": "configured_not_tested" if minimax else "not_configured",
        "voxcpm": "planned_gpu_stage",
        "longcat_video": "planned_gpu_stage",
        "paid_provider_calls_enabled": False,
        "m0_notes": [
            "M0 只提供预算底座；真实云能力调用与九项目适配器在后续里程碑验收",
            "当前未配置真实模型费率，未知或过期费率会在任何付费调用前阻断",
            "VoxCPM/LongCat 未运行本地模型；不以云 API 成功冒充模型本体",
        ],
    }
    try:
        get_redis_infrastructure().cache_set("system:last_status", json.dumps(payload, ensure_ascii=False), 15)
    except AppError:
        pass
    return payload
