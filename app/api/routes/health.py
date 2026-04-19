from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    redis: str
    anthropic_configured: bool
    version: str


@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request):
    try:
        await request.app.state.redis.ping()
        redis_status = "ok"
    except Exception:
        redis_status = "unavailable"

    from app.core.config import settings
    anthropic_configured = bool(settings.ANTHROPIC_API_KEY)

    return HealthResponse(
        status="ok",
        redis=redis_status,
        anthropic_configured=anthropic_configured,
        version="1.0.0",
    )
