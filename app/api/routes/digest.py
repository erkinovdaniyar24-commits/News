import json
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Request, HTTPException

from app.schemas.news import UserProfile
from app.schemas.triage import TriageTier, TriageResult
from app.schemas.agent import HuntResult
from app.services.news_hunter import hunt_news
from app.services.triage_engine import triage_news_batch
from app.services.entity_filter import apply_entity_filter
from app.core.config import settings

router = APIRouter()


async def _load_profile(user_id: str, redis) -> UserProfile:
    raw = await redis.get(f"profile:{user_id}")
    if not raw:
        raise HTTPException(
            status_code=404,
            detail=f"Profile '{user_id}' not found. Register via POST /api/v1/profile/register first.",
        )
    return UserProfile(**json.loads(raw))


@router.post("/digest/run/{user_id}", response_model=HuntResult)
async def run_digest(user_id: str, request: Request):
    """
    Full pipeline for a saved profile:
      1. Load UserProfile from Redis
      2. Agent 1 (NewsHunter) — Claude searches internet sources using tool_use
      3. Entity filter — entity_whitelist items go directly to Basket 1
      4. Agent 2 (TriageEngine) — Claude classifies and summarizes
      5. Stores structured digest in Redis under digest:{user_id}
    """
    start = time.monotonic()
    redis = request.app.state.redis
    anthropic_client = request.app.state.anthropic

    profile = await _load_profile(user_id, redis)

    # Agent 1: hunt articles from internet
    from app.schemas.news import NewsItem
    fetched_articles = await hunt_news(profile, anthropic_client)

    if not fetched_articles:
        return HuntResult(
            profile_id=user_id, fetched_count=0,
            core_count=0, shell_count=0, noise_count=0,
            duration_ms=round((time.monotonic() - start) * 1000, 2),
        )

    # Convert to NewsItem
    items = [
        NewsItem(
            title=a.title, content=a.content,
            source=a.source, url=a.url,
            published_at=a.fetched_at,
        )
        for a in fetched_articles
    ]

    # Entity filter (deterministic, no AI)
    protected_items, regular_items = apply_entity_filter(items, profile)

    protected_results = [
        TriageResult(
            original_title=item.title,
            neutralized_title=item.title,
            summary="Monitored entity detected — auto-promoted to Basket 1.",
            tier=TriageTier.CORE,
            relevance_score=1.0,
            reasoning="Entity whitelist match",
            is_entity_protected=True,
            source=item.source,
            url=item.url,
            published_at=item.published_at,
        )
        for item in protected_items
    ]

    # Agent 2: triage + summarize in batches of 25 to stay within rate limits
    triage_results = []
    batch_size = 25
    for i in range(0, len(regular_items), batch_size):
        batch = regular_items[i : i + batch_size]
        triage_results.extend(await triage_news_batch(batch, profile, anthropic_client))
    all_results = protected_results + triage_results

    # Assemble digest by basket
    def _fmt(r: TriageResult) -> dict:
        return {
            "title": r.neutralized_title,
            "summary": r.summary,
            "source": r.source,
            "url": r.url,
            "published_at": r.published_at.isoformat() if r.published_at else None,
            "relevance_score": r.relevance_score,
            "is_serendipity": r.is_serendipity,
            "reasoning": r.reasoning,
        }

    basket1 = [_fmt(r) for r in all_results if r.tier == TriageTier.CORE]
    basket2 = [_fmt(r) for r in all_results if r.tier == TriageTier.SHELL]
    serendipity = [_fmt(r) for r in all_results if r.is_serendipity]
    noise_count = sum(1 for r in all_results if r.tier == TriageTier.NOISE)

    digest = {
        "user_id": user_id,
        "name": profile.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fetched_count": len(fetched_articles),
        "basket1": basket1,
        "basket2": basket2,
        "serendipity": serendipity,
        "filtered_count": noise_count,
    }

    await redis.setex(f"digest:{user_id}", settings.HUNT_CACHE_TTL, json.dumps(digest, default=str))

    duration = round((time.monotonic() - start) * 1000, 2)
    return HuntResult(
        profile_id=user_id,
        fetched_count=len(fetched_articles),
        core_count=len(basket1),
        shell_count=len(basket2),
        noise_count=noise_count,
        duration_ms=duration,
    )


@router.get("/digest/{user_id}")
async def get_digest(user_id: str, request: Request):
    """Return the latest processed digest for this profile."""
    raw = await request.app.state.redis.get(f"digest:{user_id}")
    if not raw:
        raise HTTPException(
            status_code=404,
            detail=f"No digest for '{user_id}'. Run POST /api/v1/digest/run/{user_id} first.",
        )
    return json.loads(raw)


@router.delete("/digest/{user_id}", status_code=204)
async def clear_digest(user_id: str, request: Request):
    """Clear cached digest to force a fresh hunt."""
    await request.app.state.redis.delete(f"digest:{user_id}")
