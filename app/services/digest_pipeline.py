"""
DigestPipeline: orchestrates Agent 1 (NewsHunter) → Agent 2 (triage_engine).

Flow:
  1. NewsHunter collects raw articles from internet sources (tool_use loop)
  2. Articles are converted to NewsItem format
  3. entity_filter runs first (deterministic, no AI)
  4. triage_engine classifies remaining items with Claude
  5. Result is stored in Redis under digest:{profile_id}
"""
import json
import time
from datetime import datetime, timezone

import anthropic
import redis.asyncio as redis

from app.schemas.news import NewsItem, UserProfile
from app.schemas.triage import TriageTier, TriageResult
from app.schemas.agent import FetchedArticle, HuntResult
from app.services.news_hunter import hunt_news
from app.services.triage_engine import triage_news_batch
from app.services.entity_filter import apply_entity_filter


def _article_to_news_item(article: FetchedArticle) -> NewsItem:
    return NewsItem(
        title=article.title,
        content=article.content,
        source=article.source,
        url=article.url,
    )


async def run_digest_pipeline(
    profile_id: str,
    profile: UserProfile,
    anthropic_client: anthropic.AsyncAnthropic,
    redis_client: redis.Redis,
    cache_ttl: int = 3600,
) -> HuntResult:
    """
    Full pipeline: hunt → filter → triage → store digest in Redis.
    Returns a HuntResult summary.
    """
    start = time.monotonic()

    # ── Agent 1: NewsHunter ───────────────────────────────────────────────────
    fetched: list[FetchedArticle] = await hunt_news(profile, anthropic_client)

    if not fetched:
        return HuntResult(
            profile_id=profile_id,
            fetched_count=0,
            core_count=0,
            shell_count=0,
            noise_count=0,
            duration_ms=round((time.monotonic() - start) * 1000, 2),
        )

    # Convert to NewsItem
    items: list[NewsItem] = [_article_to_news_item(a) for a in fetched]

    # ── Entity filter (deterministic, no AI) ─────────────────────────────────
    protected_items, regular_items = apply_entity_filter(items, profile)

    protected_results = [
        TriageResult(
            original_title=item.title,
            neutralized_title=item.title,
            tier=TriageTier.CORE,
            relevance_score=1.0,
            reasoning="Entity-protected: monitored entity detected",
            is_entity_protected=True,
            source=item.source,
            url=item.url,
        )
        for item in protected_items
    ]

    # ── Agent 2: triage_engine ────────────────────────────────────────────────
    triage_results: list[TriageResult] = await triage_news_batch(
        regular_items, profile, anthropic_client
    )

    all_results = protected_results + triage_results

    # ── Assemble digest ───────────────────────────────────────────────────────
    core = [r.model_dump(mode="json") for r in all_results if r.tier == TriageTier.CORE]
    shell = [r.model_dump(mode="json") for r in all_results if r.tier == TriageTier.SHELL]
    serendipity = [r.model_dump(mode="json") for r in all_results if r.is_serendipity]
    noise_count = sum(1 for r in all_results if r.tier == TriageTier.NOISE)

    digest_payload = {
        "profile_id": profile_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fetched_count": len(fetched),
        "core": core,
        "shell": shell,
        "serendipity": serendipity,
        "filtered_count": noise_count,
    }

    # ── Store in Redis ────────────────────────────────────────────────────────
    digest_key = f"digest:{profile_id}"
    await redis_client.setex(digest_key, cache_ttl, json.dumps(digest_payload, default=str))

    duration = round((time.monotonic() - start) * 1000, 2)

    return HuntResult(
        profile_id=profile_id,
        fetched_count=len(fetched),
        core_count=len(core),
        shell_count=len(shell),
        noise_count=noise_count,
        duration_ms=duration,
    )
