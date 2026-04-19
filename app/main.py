from contextlib import asynccontextmanager

import anthropic
import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import health, news, triage
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = redis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
    )
    app.state.anthropic = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    yield
    await app.state.redis.aclose()
    await app.state.anthropic.close()


app = FastAPI(
    title="SanityShield API",
    description=(
        "Cognitive immune system for information overload. "
        "Filters, triages, and neutralizes news to protect mental bandwidth."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1", tags=["health"])
app.include_router(news.router, prefix="/api/v1", tags=["news"])
app.include_router(triage.router, prefix="/api/v1", tags=["triage"])
