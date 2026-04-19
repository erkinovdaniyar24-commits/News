import time
import json
import hashlib

from fastapi import APIRouter, Request, HTTPException

from app.schemas.news import NewsProcessRequest, NewsProcessResponse
from app.schemas.triage import TriageResult, TriageTier
from app.services.triage_engine import triage_news_batch
from app.services.entity_filter import apply_entity_filter
from app.core.config import settings

router = APIRouter()


def _cache_key(request_body: NewsProcessRequest) -> str:
    payload = json.dumps(
        {
            "items": [i.model_dump(mode="json") for i in request_body.items],
            "profile": request_body.profile.model_dump(),
        },
        sort_keys=True,
        default=str,
    ).encode()
    return f"triage:{hashlib.sha256(payload).hexdigest()}"


@router.post("/news/process", response_model=NewsProcessResponse)
async def process_news(body: NewsProcessRequest, request: Request):
    if not body.items:
        raise HTTPException(status_code=400, detail="No news items provided")

    if len(body.items) > settings.MAX_NEWS_BATCH:
        raise HTTPException(
            status_code=400,
            detail=f"Batch size exceeds maximum of {settings.MAX_NEWS_BATCH}",
        )

    start = time.monotonic()
    redis = request.app.state.redis

    cache_key = _cache_key(body)
    cached = await redis.get(cache_key)
    if cached:
        data = json.loads(cached)
        data["processing_time_ms"] = round((time.monotonic() - start) * 1000, 2)
        return NewsProcessResponse(**data)

    # Entity filter runs first — these items bypass noise filtering
    protected, regular = apply_entity_filter(body.items, body.profile)

    # Triage the regular items with Claude
    client = request.app.state.anthropic
    triage_results = await triage_news_batch(regular, body.profile, client)

    # Prepend entity-protected items as guaranteed CORE
    protected_results = [
        TriageResult(
            original_title=item.title,
            neutralized_title=item.title,
            tier=TriageTier.CORE,
            relevance_score=1.0,
            reasoning="Entity-protected: monitored entity detected in content",
            is_entity_protected=True,
            source=item.source,
            url=item.url,
        )
        for item in protected
    ]
    all_results = protected_results + triage_results

    core = [r.model_dump(mode="json") for r in all_results if r.tier == TriageTier.CORE]
    shell = [r.model_dump(mode="json") for r in all_results if r.tier == TriageTier.SHELL]
    serendipity = [r.model_dump(mode="json") for r in all_results if r.is_serendipity]
    filtered_count = sum(1 for r in all_results if r.tier == TriageTier.NOISE)

    payload = {
        "core": core,
        "shell": shell,
        "serendipity": serendipity,
        "filtered_count": filtered_count,
    }

    await redis.setex(cache_key, settings.CACHE_TTL, json.dumps(payload, default=str))

    elapsed = round((time.monotonic() - start) * 1000, 2)
    return NewsProcessResponse(**payload, processing_time_ms=elapsed)
