"""Servis sağlık kontrolü uç noktası."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.common import HealthResponse

router = APIRouter()

SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/health", response_model=HealthResponse, summary="Servis sağlık kontrolü")
async def get_health(settings: SettingsDep) -> HealthResponse:
    """Backend servisinin çalışma durumunu ve temel meta verilerini döndürür."""
    return HealthResponse(
        status="ok",
        service="ai-finance-backend",
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC).isoformat(),
    )
